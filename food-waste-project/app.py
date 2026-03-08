import os
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

basedir = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__, template_folder=basedir, static_folder=os.path.join(basedir, 'static'))
app.config['SECRET_KEY'] = 'hackathon-secret-key'  # Change for production
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'database.db')
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static', 'uploads')

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- Database Models ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    role = db.Column(db.String(50), nullable=False)  # 'restaurant' or 'ngo'
    location = db.Column(db.String(200), nullable=True)
    contact_details = db.Column(db.String(100), nullable=True)

class FoodItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.String(50), nullable=False)
    expiry_time = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    image_filename = db.Column(db.String(100), nullable=True)
    status = db.Column(db.String(20), default='Available')  # Available, Claimed
    restaurant_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    restaurant = db.relationship('User', backref='food_items')

class FoodRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    food_id = db.Column(db.Integer, db.ForeignKey('food_item.id'), nullable=False)
    ngo_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='Pending')  # Pending, Accepted, Rejected
    food = db.relationship('FoodItem', backref='requests')
    ngo = db.relationship('User', backref='my_requests')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Routes ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role')
        location = request.form.get('location')
        contact = request.form.get('contact')

        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))

        hashed_pw = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(username=username, password=hashed_pw, role=role, location=location, contact_details=contact)
        db.session.add(new_user)
        db.session.commit()
        flash('Account created! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Login failed. Check details.', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role in ['restaurant', 'Donor']:
        # Show food items added by this restaurant
        my_food = FoodItem.query.filter_by(restaurant_id=current_user.id).all()
        # Show requests for my food
        incoming_requests = FoodRequest.query.join(FoodItem).filter(FoodItem.restaurant_id == current_user.id).all()
        return render_template('dashboard.html', my_food=my_food, requests=incoming_requests)
    else:
        # NGO Dashboard: Show my requests
        my_requests = FoodRequest.query.filter_by(ngo_id=current_user.id).all()
        return render_template('dashboard.html', my_requests=my_requests)

@app.route('/add_food', methods=['POST'])
@login_required
def add_food():
    if current_user.role not in ['restaurant', 'Donor']:
        return redirect(url_for('index'))
    
    name = request.form.get('name')
    quantity = request.form.get('quantity')
    expiry = request.form.get('expiry')
    location = request.form.get('location') or current_user.location
    
    image = request.files['image']
    filename = None
    if image and image.filename:
        filename = secure_filename(image.filename)
        image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

    new_food = FoodItem(name=name, quantity=quantity, expiry_time=expiry, 
                        location=location, image_filename=filename, restaurant_id=current_user.id)
    db.session.add(new_food)
    db.session.commit()
    flash('Food added successfully!', 'success')
    return redirect(url_for('dashboard'))

@app.route('/food_list')
def food_list():
    # Show only available food
    items = FoodItem.query.filter_by(status='Available').all()
    return render_template('food_list.html', items=items)

@app.route('/request_food/<int:food_id>')
@login_required
def request_food(food_id):
    if current_user.role in ['restaurant', 'Donor']:
        flash('Restaurants and Donors cannot request food.', 'warning')
        return redirect(url_for('food_list'))
    
    existing_req = FoodRequest.query.filter_by(food_id=food_id, ngo_id=current_user.id).first()
    if existing_req:
        flash('You already requested this.', 'info')
        return redirect(url_for('food_list'))

    new_req = FoodRequest(food_id=food_id, ngo_id=current_user.id)
    db.session.add(new_req)
    db.session.commit()
    flash('Request sent to restaurant!', 'success')
    return redirect(url_for('dashboard'))

@app.route('/handle_request/<int:req_id>/<action>')
@login_required
def handle_request(req_id, action):
    req = FoodRequest.query.get_or_404(req_id)
    # Ensure only the owner of the food can accept/reject
    if req.food.restaurant_id != current_user.id:
        return "Unauthorized", 403

    if action == 'accept':
        req.status = 'Accepted'
        req.food.status = 'Claimed'  # Mark food as taken
    elif action == 'reject':
        req.status = 'Rejected'
    
    db.session.commit()
    flash(f'Request {action}ed.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/edit_profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        current_user.username = request.form.get('username')
        current_user.location = request.form.get('location')
        current_user.contact_details = request.form.get('contact')
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('edit_profile.html')

@app.route('/edit_food/<int:food_id>', methods=['GET', 'POST'])
@login_required
def edit_food(food_id):
    food = FoodItem.query.get_or_404(food_id)
    
    if food.restaurant_id != current_user.id:
        flash('You do not have permission to edit this item.', 'danger')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        food.name = request.form.get('name')
        food.quantity = request.form.get('quantity')
        food.expiry_time = request.form.get('expiry')
        food.location = request.form.get('location')
        
        # Handle image update if provided
        image = request.files.get('image')
        if image and image.filename != '':
            filename = secure_filename(image.filename)
            image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            food.image_filename = filename
            
        db.session.commit()
        flash('Food details updated successfully!', 'success')
        return redirect(url_for('dashboard'))
        
    return render_template('edit_food.html', food=food)

@app.route('/delete_food/<int:food_id>')
@login_required
def delete_food(food_id):
    if current_user.role not in ['restaurant', 'Donor']:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('index'))
    
    food = FoodItem.query.get_or_404(food_id)
    
    if food.restaurant_id != current_user.id:
        flash('You do not have permission to delete this item.', 'danger')
        return redirect(url_for('dashboard'))

    # Delete associated requests first to prevent database errors
    FoodRequest.query.filter_by(food_id=food_id).delete()
    
    db.session.delete(food)
    db.session.commit()
    flash('Food listing deleted successfully.', 'success')
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()  # Creates database.db automatically
    app.run(debug=True)
