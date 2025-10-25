import os
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin, LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import inspect
from sqlalchemy import func

# -----------------------
# Config
# -----------------------
APP_DB = "smartdine_data.db"
RESET_DB = True

app = Flask(__name__)
app.config['SECRET_KEY'] = 'please-change-this-secret'
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{APP_DB}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# -----------------------
# Models
# -----------------------
class User(db.Model, UserMixin):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False, unique=True)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='staff')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Supplier(db.Model):
    __tablename__ = 'supplier'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    contact = db.Column(db.String(100))
    email = db.Column(db.String(120))
    address = db.Column(db.String(200))
    items = db.relationship('Item', backref='supplier', lazy=True)
    stocks = db.relationship('Stock', backref='supplier', lazy=True)

    def __repr__(self):
        return f"<Supplier {self.name}>"


class Category(db.Model):
    __tablename__ = 'category'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    items = db.relationship('Item', backref='category', lazy=True)

    def __repr__(self):
        return f"<Category {self.name}>"


class Item(db.Model):
    __tablename__ = 'item'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    unit = db.Column(db.String(20))
    total_quantity = db.Column(db.Float, default=0)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'), nullable=False)
    stocks = db.relationship('Stock', backref='item', lazy=True)

    def __repr__(self):
        return f"<Item {self.name}>"


class Stock(db.Model):
    __tablename__ = 'stock'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(50), nullable=True)
    purchase_date = db.Column(db.Date, default=datetime.utcnow)
    availability = db.Column(db.Boolean, default=True)

    def __repr__(self):
        return f"<Stock {self.item.name} - {self.quantity}>"


# -----------------------
# Login manager
# -----------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# -----------------------
# Routes: Auth
# -----------------------
@app.route('/')
def home():
    return redirect(url_for('dashboard'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        if User.query.filter((User.email == email) | (User.username == username)).first():
            flash('Email or username already exists!', 'danger')
            return redirect(url_for('register'))

        new_user = User(username=username, email=email)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('pages/register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash(f'Welcome, {user.username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials!', 'danger')
            return redirect(url_for('login'))
    return render_template('pages/login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully!', 'info')
    return redirect(url_for('login'))


# -----------------------
# Dashboard
# -----------------------
@app.route('/dashboard')
@login_required
def dashboard():
    supplier_count = Supplier.query.count()
    item_count = Item.query.count()
    # stock_count = Stock.query.count()
    stock_count = Item.query.join(Stock).group_by(Item.id).count()
    return render_template(
        'pages/dashboard.html',
        title="Dashboard",
        user=current_user,
        supplier_count=supplier_count,
        item_count=item_count,
        stock_count=stock_count
    )


# -----------------------
# Supplier CRUD
# -----------------------
@app.route('/suppliers')
@login_required
def suppliers():
    all_suppliers = Supplier.query.all()
    return render_template('inventory/suppliers.html', suppliers=all_suppliers)


@app.route('/suppliers/add', methods=['GET', 'POST'])
@login_required
def add_supplier():
    if request.method == 'POST':
        name = request.form['name']
        contact = request.form['contact']
        email = request.form['email']
        address = request.form['address']

        new_supplier = Supplier(name=name, contact=contact, email=email, address=address)
        db.session.add(new_supplier)
        db.session.commit()
        flash('Supplier added successfully!', 'success')
        return redirect(url_for('suppliers'))

    return render_template('inventory/add_supplier.html')


@app.route('/suppliers/edit/<int:supplier_id>', methods=['GET', 'POST'])
@login_required
def edit_supplier(supplier_id):
    supplier = Supplier.query.get_or_404(supplier_id)
    if request.method == 'POST':
        supplier.name = request.form['name']
        supplier.contact = request.form['contact']
        supplier.email = request.form['email']
        supplier.address = request.form['address']
        db.session.commit()
        flash('Supplier updated successfully!', 'success')
        return redirect(url_for('suppliers'))
    return render_template('inventory/edit_supplier.html', supplier=supplier)


@app.route('/suppliers/delete/<int:supplier_id>', methods=['POST'])
@login_required
def delete_supplier(supplier_id):
    supplier = Supplier.query.get_or_404(supplier_id)
    db.session.delete(supplier)
    db.session.commit()
    flash('Supplier deleted successfully!', 'danger')
    return redirect(url_for('suppliers'))


# -----------------------
# Category CRUD
# -----------------------
@app.route('/categories')
@login_required
def categories():
    all_categories = Category.query.all()
    return render_template('inventory/categories.html', categories=all_categories)


@app.route('/categories/add', methods=['POST'])
@login_required
def add_category():
    name = request.form['name']
    if not Category.query.filter_by(name=name).first():
        db.session.add(Category(name=name))
        db.session.commit()
        flash('Category added successfully!', 'success')
    return redirect(request.referrer or url_for('categories'))


# -----------------------
# Item CRUD
# -----------------------
@app.route('/items')
@login_required
def items():
    all_items = Item.query.all()
    return render_template('inventory/items.html', items=all_items)


@app.route('/items/add', methods=['GET', 'POST'])
@login_required
def add_item():
    suppliers = Supplier.query.all()
    categories = Category.query.all()
    if request.method == 'POST':
        name = request.form['name']
        category_id = request.form.get('category_id')
        unit = request.form['unit']
        supplier_id = request.form['supplier_id']

        new_item = Item(name=name, category_id=category_id, unit=unit, supplier_id=supplier_id)
        db.session.add(new_item)
        db.session.commit()
        flash('Item added successfully!', 'success')
        return redirect(url_for('items'))

    return render_template('inventory/add_item.html', suppliers=suppliers, categories=categories)


@app.route('/items/edit/<int:item_id>', methods=['GET', 'POST'])
@login_required
def edit_item(item_id):
    item = Item.query.get_or_404(item_id)
    suppliers = Supplier.query.all()
    categories = Category.query.all()
    if request.method == 'POST':
        item.name = request.form['name']
        item.category_id = request.form.get('category_id')
        item.unit = request.form['unit']
        item.supplier_id = request.form['supplier_id']
        db.session.commit()
        flash('Item updated successfully!', 'success')
        return redirect(url_for('items'))
    return render_template('inventory/edit_item.html', item=item, suppliers=suppliers, categories=categories)


@app.route('/items/delete/<int:item_id>', methods=['POST'])
@login_required
def delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash('Item deleted successfully!', 'danger')
    return redirect(url_for('items'))


# -----------------------
# Stock CRUD
# -----------------------
# @app.route('/stocks')
# @login_required
# def stocks():
#     all_stocks = Stock.query.all()
#     items = Item.query.all()
#     suppliers = Supplier.query.all()
#     return render_template('inventory/stocks.html', stocks=all_stocks, items=items, suppliers=suppliers)

@app.route('/stocks')
@login_required
def stocks():
    aggregated = []
    items = Item.query.all()
    for item in items:
        total_qty = sum([s.quantity for s in item.stocks])
        last_update = max([s.purchase_date for s in item.stocks], default=None)
        availability = any([s.availability for s in item.stocks])  # ✅ Python instead of bool_or
        aggregated.append({
            'id': item.id,
            'name': item.name,
            'total_quantity': total_qty,
            'unit': item.unit,
            'last_updated': last_update,
            'availability': availability
        })
    return render_template('inventory/stocks.html', aggregated_stocks=aggregated)




@app.route('/add_stock', methods=['GET', 'POST'])
@login_required
def add_stock():
    items = Item.query.all()
    suppliers = Supplier.query.all()

    if request.method == 'POST':
        item_id = int(request.form['item_id'])
        supplier_id = int(request.form['supplier_id'])
        quantity = float(request.form['quantity'])
        unit = request.form.get('unit')
        purchase_date_str = request.form.get('purchase_date')

        # Convert string to date object
        try:
            purchase_date = datetime.strptime(purchase_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid purchase date format!', 'danger')
            return redirect(url_for('add_stock'))

        # Update total quantity for the item
        item = Item.query.get(item_id)
        if item:
            item.total_quantity = (item.total_quantity or 0) + quantity

        new_stock = Stock(
            item_id=item_id,
            supplier_id=supplier_id,
            quantity=quantity,
            unit=unit,
            purchase_date=purchase_date
        )

        db.session.add(new_stock)
        db.session.commit()
        flash('Stock added and total quantity updated!', 'success')
        return redirect(url_for('stocks'))

    return render_template('inventory/add_stock.html', items=items, suppliers=suppliers)


@app.route('/edit_stock/<int:stock_id>', methods=['GET', 'POST'])
@login_required
def edit_stock(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    items = Item.query.all()
    suppliers = Supplier.query.all()

    if request.method == 'POST':
        old_quantity = stock.quantity

        stock.item_id = int(request.form['item_id'])
        stock.supplier_id = int(request.form['supplier_id'])
        stock.quantity = float(request.form['quantity'])
        stock.unit = request.form['unit']

        # Convert purchase_date to Python date
        purchase_date_str = request.form.get('purchase_date')
        try:
            stock.purchase_date = datetime.strptime(purchase_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid purchase date format!', 'danger')
            return redirect(url_for('edit_stock', stock_id=stock.id))

        # Update total quantity for the item
        item = Item.query.get(stock.item_id)
        if item:
            item.total_quantity = (item.total_quantity or 0) - old_quantity + stock.quantity

        db.session.commit()
        flash('Stock updated successfully!', 'success')
        return redirect(url_for('stocks'))

    return render_template('inventory/edit_stock.html', stock=stock, items=items, suppliers=suppliers)



@app.route('/delete_stock/<int:stock_id>', methods=['POST'])
@login_required
def delete_stock(stock_id):
    stock = Stock.query.get_or_404(stock_id)
    item = Item.query.get(stock.item_id)
    if item:
        item.total_quantity = (item.total_quantity or 0) - stock.quantity

    db.session.delete(stock)
    db.session.commit()
    flash('Stock deleted successfully!', 'danger')
    return redirect(url_for('stocks'))


@app.route('/stocks_transactions')
@login_required
def stocks_transactions():
    all_stocks = Stock.query.all()
    return render_template('inventory/stocks_transaction.html', stocks=all_stocks)


@app.route('/stocks_item/<int:item_id>')
@login_required
def stocks_item(item_id):
    item = Item.query.get_or_404(item_id)
    stocks = Stock.query.filter_by(item_id=item_id).all()
    return render_template('inventory/stocks_item.html', item=item, stocks=stocks)


# ------------- ***** -------------

@app.route('/get_item_details/<int:item_id>')
@login_required
def get_item_details(item_id):
    item = Item.query.get(item_id)
    if not item:
        return jsonify({"error": "Item not found"}), 404

    return jsonify({
        "name": item.name,
        "category": item.category.name if item.category else "",
        "unit": item.unit or "",
        "total_quantity": item.total_quantity or 0
    })


# -----------------------
# Startup: create tables + default admin
# -----------------------
if __name__ == '__main__':
    with app.app_context():
        if RESET_DB and os.path.exists(APP_DB):
            os.remove(APP_DB)
            print(f"🗑️ Deleted existing DB: {os.path.abspath(APP_DB)}")

        db.create_all()
        inspector = inspect(db.engine)
        print("📋 Tables present:", inspector.get_table_names())

        # Create default admin if missing
        admin = User.query.filter_by(role='admin').first()
        if not admin:
            admin = User(username='admin', email='admin@smartdine.local', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("👑 Default admin created: email=admin@smartdine.local / password=admin123")
        else:
            print("👑 Admin user already exists.")

    print("▶️ Flask dev server running at http://127.0.0.1:5000")
    app.run(debug=True)
