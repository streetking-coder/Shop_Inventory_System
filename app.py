import os
import csv
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from flask import Flask, render_template, request, redirect, url_for, session, Response
from flask_sqlalchemy import SQLAlchemy

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, 'templates'))
app.secret_key = os.environ.get('SECRET_KEY', 'stocksense_secure_secret_key')

# Configure Cloud Database (Neon PostgreSQL by default)
NEON_DATABASE_URL = "postgresql://neondb_owner:npg_KtdB5pygenz7@ep-shiny-tooth-b3pw20dw-pooler.c-4.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
raw_db_url = os.environ.get('DATABASE_URL', NEON_DATABASE_URL).strip().strip('"').strip("'")
if raw_db_url.startswith("postgres://"):
    raw_db_url = raw_db_url.replace("postgres://", "postgresql://", 1)

if "?" not in raw_db_url and "sqlite" not in raw_db_url:
    raw_db_url += "?sslmode=require"

app.config['SQLALCHEMY_DATABASE_URI'] = raw_db_url

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    "pool_pre_ping": True,
    "pool_recycle": 300,
}
db = SQLAlchemy(app)

# Admin Credentials configuration
ADMIN_USER = os.environ.get('ADMIN_USER', 'admin')
ADMIN_PASS = os.environ.get('ADMIN_PASS', 'admin123')

# --- DATABASE MODEL ---
class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

    def __repr__(self):
        return f'<Product {self.name}>'

INITIAL_PRODUCTS = [
    {"name": "Logitech Wireless Mouse", "category": "Electronics", "price": 899.0, "quantity": 14},
    {"name": "HP v236w 64GB Flash Drive", "category": "Electronics", "price": 480.0, "quantity": 22},
    {"name": "Boat Rockerz Headphones", "category": "Electronics", "price": 1499.0, "quantity": 8},
    {"name": "American Tourister Backpack", "category": "Accessories", "price": 2199.0, "quantity": 8},
    {"name": "Wildcraft Water Bottle 1L", "category": "Accessories", "price": 399.0, "quantity": 3},
    {"name": "Amul Dark Chocolate Bar", "category": "Packaged Food", "price": 110.0, "quantity": 7},
    {"name": "Ray-Ban Wayfarer Sunglasses", "category": "Accessories", "price": 3499.0, "quantity": 10},
    {"name": "Skybags Laptop Sleeve", "category": "Accessories", "price": 599.0, "quantity": 15},
    {"name": "Fastrack Casual Watch", "category": "Accessories", "price": 1299.0, "quantity": 8},
    {"name": "Type-C Fast Charging Cable", "category": "Electronics", "price": 299.0, "quantity": 20},
    {"name": "Mechanical Gaming Keyboard", "category": "Electronics", "price": 2499.0, "quantity": 6},
    {"name": "Mi 10000Mah Power Bank", "category": "Electronics", "price": 1299.0, "quantity": 26},
    {"name": "Jbl Go 4 Portable Bluetooth Speaker", "category": "Electronics", "price": 4999.0, "quantity": 5},
    {"name": "Oneplus Nord Buds", "category": "Electronics", "price": 2299.0, "quantity": 18},
    {"name": "Cadbury Dairy Milk Silk (150G)", "category": "Snacks & Sweets", "price": 175.0, "quantity": 34},
]

# Create database tables and auto-seed if empty
with app.app_context():
    try:
        db.create_all()
        if Product.query.count() == 0:
            for item in INITIAL_PRODUCTS:
                db.session.add(Product(**item))
            db.session.commit()
            print("Auto-seeded 15 initial inventory products into database.")
    except Exception as e:
        print(f"Database initialization note: {e}")


# --- HELPER FUNCTION: LOW-STOCK EMAIL ALERT ---
def send_low_stock_alert(product_name, current_quantity):
    sender_email = os.environ.get("SENDER_EMAIL", "your_email@gmail.com")
    sender_password = os.environ.get("SENDER_PASSWORD", "your_app_password")
    admin_email = os.environ.get("ADMIN_EMAIL", "admin_email@gmail.com")

    subject = f"🚨 URGENT: Low Stock Alert for {product_name}"
    body = f"The stock level for '{product_name}' has fallen to {current_quantity} units. Please reorder immediately."

    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = admin_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        # Connecting to Gmail SMTP server
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, admin_email, msg.as_string())
        server.quit()
        print("Low stock alert email sent successfully!")
    except Exception as e:
        print(f"Failed to send email: {e}")


# --- ROUTES ---

@app.route('/status')
def status_check():
    try:
        count = Product.query.count()
        products = [p.name for p in Product.query.limit(5).all()]
        return {
            "status": "healthy",
            "database_connected": True,
            "total_products": count,
            "sample_products": products
        }, 200
    except Exception as e:
        return {
            "status": "error",
            "database_connected": False,
            "error_details": str(e)
        }, 500

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == ADMIN_USER and password == ADMIN_PASS:
            session['logged_in'] = True
            return redirect(url_for('home'))
        else:
            error = 'Invalid credentials. Please try again.'
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/')
def home():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    products = Product.query.all()
    billing_cart = session.get('billing_cart', [])
    
    # Calculate financial totals
    subtotal = sum(item['total'] for item in billing_cart)
    gst = subtotal * 0.18  # 18% Combined GST (CGST + SGST)
    grand_total = subtotal + gst
    
    # Calculate dashboard metrics
    total_unique_items = len(products)
    total_stock_qty = sum(p.quantity for p in products)
    low_stock_count = sum(1 for p in products if p.quantity < 5)
    
    return render_template(
        'dashboard.html',
        products=products,
        billing_cart=billing_cart,
        subtotal=subtotal,
        gst=gst,
        grand_total=grand_total,
        total_unique_items=total_unique_items,
        total_stock_qty=total_stock_qty,
        low_stock_count=low_stock_count
    )


@app.route('/add', methods=['POST'])
def add_product():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    name = request.form.get('name').strip().title()
    category = request.form.get('category').strip().title()
    price = float(request.form.get('price'))
    quantity = int(request.form.get('quantity'))
    
    # Smart Check for Duplicates
    existing_product = Product.query.filter_by(name=name, category=category).first()
    
    if existing_product:
        existing_product.quantity += quantity
        existing_product.price = price  # Update with latest pricing if changed
        db.session.commit()
    else:
        new_product = Product(name=name, category=category, price=price, quantity=quantity)
        db.session.add(new_product)
        db.session.commit()
        
        # Check newly added items as well if they start below threshold
        if quantity < 5:
            send_low_stock_alert(name, quantity)
            
    return redirect(url_for('home'))


@app.route('/edit/<int:id>', methods=['POST'])
def edit_product(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    product = db.get_or_404(Product, id)
    product.name = request.form.get('name').strip().title()
    product.category = request.form.get('category').strip().title()
    product.price = float(request.form.get('price'))
    new_qty = int(request.form.get('quantity'))
    
    product.quantity = new_qty
    db.session.commit()
    
    # Check threshold after manual edit update
    if product.quantity < 5:
        send_low_stock_alert(product.name, product.quantity)
        
    return redirect(url_for('home'))


@app.route('/delete/<int:id>')
def delete_product(id):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    product = db.get_or_404(Product, id)
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for('home'))


@app.route('/add_to_bill', methods=['POST'])
def add_to_bill():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    product_id = request.form.get('product_id')
    buy_qty = request.form.get('buy_qty')
    
    if not product_id or not buy_qty:
        return redirect(url_for('home'))
        
    product_id = int(product_id)
    buy_qty = int(buy_qty)
    product = db.get_or_404(Product, product_id)
    
    if product.quantity >= buy_qty and buy_qty > 0:
        product.quantity -= buy_qty
        db.session.commit()
        
        # TRIGGER: Check if stock falls below threshold (< 5) after checkout deduction
        if product.quantity < 5:
            send_low_stock_alert(product.name, product.quantity)
            
        billing_cart = session.get('billing_cart', [])
        billing_cart.append({
            'id': product.id,
            'name': product.name,
            'price': product.price,
            'qty': buy_qty,
            'total': product.price * buy_qty
        })
        session['billing_cart'] = billing_cart
        session.modified = True
        
    return redirect(url_for('home'))


@app.route('/clear_bill')
def clear_bill():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    billing_cart = session.get('billing_cart', [])
    
    # Restore stock back to inventory database if billing cart is cleared/cancelled
    for item in billing_cart:
        product = db.get_or_404(Product, item['id'])
        product.quantity += item['qty']
    db.session.commit()
    
    session.pop('billing_cart', None)
    return redirect(url_for('home'))


@app.route('/print_bill')
def print_bill():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    billing_cart = session.get('billing_cart', [])
    subtotal = sum(item['total'] for item in billing_cart)
    gst = subtotal * 0.18
    grand_total = subtotal + gst
    
    return render_template(
        'bill_receipt.html',
        billing_cart=billing_cart,
        subtotal=subtotal,
        gst=gst,
        grand_total=grand_total
    )


# --- NEW ROUTE: EXPORT INVENTORY MASTER LEDGER AS CSV ---
@app.route('/export_csv')
def export_csv():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    products = Product.query.all()
    
    # Generate CSV data in memory using Python's built-in csv module
    def generate():
        data = []
        # Header Row
        data.append(['Product ID', 'Product Name', 'Category', 'Price (INR)', 'Quantity in Stock'])
        for p in products:
            data.append([p.id, p.name, p.category, p.price, p.quantity])
        
        for row in data:
            yield ','.join(map(str, row)) + '\n'

    return Response(
        generate(),
        mimetype='text/csv',
        headers={"Content-Disposition": "attachment;filename=stocksense_inventory_report.csv"}
    )


if __name__ == '__main__':
    app.run(debug=True)