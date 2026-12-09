import os
import sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-this-to-a-long-random-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0") == "1"
csrf = CSRFProtect(app)
DB_PATH = os.path.join(BASE_DIR, "users.db")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'customer'
        );
        CREATE TABLE IF NOT EXISTS restaurants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            restaurant_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            price REAL NOT NULL CHECK(price >= 0),
            available INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS cart (
            user_id INTEGER NOT NULL,
            food_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            PRIMARY KEY(user_id, food_id),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(food_id) REFERENCES foods(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            delivery_address TEXT NOT NULL,
            phone TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            payment_method TEXT NOT NULL DEFAULT 'COD',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            food_id INTEGER,
            food_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY(food_id) REFERENCES foods(id) ON DELETE SET NULL
        );
        """)
        # Sample content makes a fresh installation immediately usable.
        if con.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 0:
            r1 = con.execute("INSERT INTO restaurants(name,description,image_url) VALUES(?,?,?)",
                ("Spice Garden", "Popular Indian meals and biryani.", "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?w=800")).lastrowid
            r2 = con.execute("INSERT INTO restaurants(name,description,image_url) VALUES(?,?,?)",
                ("Pizza Corner", "Freshly baked pizzas and sides.", "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=800")).lastrowid
            con.executemany("""INSERT INTO foods(restaurant_id,name,description,image_url,price)
                VALUES(?,?,?,?,?)""", [
                (r1,"Chicken Biryani","Aromatic biryani with spices.","https://images.unsplash.com/photo-1563379091339-03246963d96c?w=800",180),
                (r1,"Paneer Butter Masala","Paneer in a creamy tomato gravy.","https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=800",160),
                (r2,"Margherita Pizza","Classic cheese and tomato pizza.","https://images.unsplash.com/photo-1579751626657-72bc17010498?w=800",220),
                (r2,"Veg Supreme Pizza","Loaded vegetable pizza.","https://images.unsplash.com/photo-1513104890138-7c749659a591?w=800",280)
            ])
        # Optional first admin account. Set ADMIN_EMAIL and ADMIN_PASSWORD before starting.
        admin_email = os.environ.get("ADMIN_EMAIL")
        admin_password = os.environ.get("ADMIN_PASSWORD")
        if admin_email and admin_password:
            existing = con.execute("SELECT id FROM users WHERE email=? COLLATE NOCASE", (admin_email,)).fetchone()
            if not existing:
                con.execute("INSERT INTO users(username,email,password_hash,role) VALUES(?,?,?,?)",
                    ("Administrator", admin_email, generate_password_hash(admin_password), "admin"))

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        with db() as con:
            user = con.execute("SELECT role FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if not user or user["role"] != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    with db() as con:
        restaurants = con.execute("SELECT * FROM restaurants WHERE is_active=1 ORDER BY name").fetchall()
    return render_template("home.html", restaurants=restaurants)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not username or not email or not password:
            flash("All fields are required.", "error")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            try:
                with db() as con:
                    con.execute("INSERT INTO users(username,email,password_hash) VALUES(?,?,?)",
                        (username, email, generate_password_hash(password)))
                flash("Registration successful. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That email address is already registered.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            flash("Welcome back!", "success")
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "home"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))

@app.route("/restaurant/<int:restaurant_id>")
def restaurant(restaurant_id):
    search = request.args.get("q", "").strip()
    with db() as con:
        place = con.execute("SELECT * FROM restaurants WHERE id=? AND is_active=1", (restaurant_id,)).fetchone()
        if not place:
            abort(404)
        foods = con.execute("""SELECT * FROM foods WHERE restaurant_id=? AND available=1
            AND (name LIKE ? OR description LIKE ?) ORDER BY name""",
            (restaurant_id, f"%{search}%", f"%{search}%")).fetchall()
    return render_template("restaurant.html", restaurant=place, foods=foods, search=search)

@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    with db() as con:
        restaurants = con.execute("SELECT * FROM restaurants WHERE is_active=1 AND name LIKE ?",
                                  (f"%{q}%",)).fetchall()
        foods = con.execute("""SELECT foods.*, restaurants.name AS restaurant_name
            FROM foods JOIN restaurants ON restaurants.id=foods.restaurant_id
            WHERE foods.available=1 AND restaurants.is_active=1
            AND (foods.name LIKE ? OR foods.description LIKE ?)""",
            (f"%{q}%", f"%{q}%")).fetchall()
    return render_template("search.html", q=q, restaurants=restaurants, foods=foods)

@app.post("/cart/add/<int:food_id>")
@login_required
def add_to_cart(food_id):
    qty = request.form.get("quantity", "1")
    if not qty.isdigit() or not 1 <= int(qty) <= 99:
        flash("Choose a valid quantity.", "error")
        return redirect(request.referrer or url_for("home"))
    with db() as con:
        food = con.execute("SELECT id FROM foods WHERE id=? AND available=1", (food_id,)).fetchone()
        if not food:
            flash("This item is currently unavailable.", "error")
        else:
            con.execute("""INSERT INTO cart(user_id,food_id,quantity) VALUES(?,?,?)
                ON CONFLICT(user_id,food_id) DO UPDATE SET quantity=MIN(quantity+excluded.quantity,99)""",
                (session["user_id"], food_id, int(qty)))
            flash("Item added to cart.", "success")
    return redirect(request.referrer or url_for("home"))

@app.route("/cart")
@login_required
def view_cart():
    with db() as con:
        items = con.execute("""SELECT cart.food_id,cart.quantity,foods.name,foods.price,foods.image_url,
            restaurants.name AS restaurant_name,foods.available
            FROM cart JOIN foods ON foods.id=cart.food_id
            JOIN restaurants ON restaurants.id=foods.restaurant_id
            WHERE cart.user_id=?""", (session["user_id"],)).fetchall()
    total = sum(row["price"] * row["quantity"] for row in items if row["available"])
    return render_template("cart.html", items=items, total=total)

@app.post("/cart/update/<int:food_id>")
@login_required
def update_cart(food_id):
    qty = request.form.get("quantity", "")
    with db() as con:
        if qty.isdigit() and 1 <= int(qty) <= 99:
            con.execute("UPDATE cart SET quantity=? WHERE user_id=? AND food_id=?",
                        (int(qty), session["user_id"], food_id))
        else:
            con.execute("DELETE FROM cart WHERE user_id=? AND food_id=?", (session["user_id"], food_id))
            flash("Item removed from cart.", "success")
    return redirect(url_for("view_cart"))

@app.post("/cart/remove/<int:food_id>")
@login_required
def remove_cart(food_id):
    with db() as con:
        con.execute("DELETE FROM cart WHERE user_id=? AND food_id=?", (session["user_id"], food_id))
    flash("Item removed.", "success")
    return redirect(url_for("view_cart"))

@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    with db() as con:
        items = con.execute("""SELECT foods.id,foods.name,foods.price,foods.available,cart.quantity
            FROM cart JOIN foods ON foods.id=cart.food_id WHERE cart.user_id=?""",
            (session["user_id"],)).fetchall()
    if not items:
        flash("Your cart is empty.", "error")
        return redirect(url_for("view_cart"))
    if request.method == "POST":
        address = request.form.get("address", "").strip()
        phone = request.form.get("phone", "").strip()
        if len(address) < 8 or not phone.isdigit() or not 10 <= len(phone) <= 15:
            flash("Enter a valid delivery address and phone number.", "error")
        elif any(not item["available"] for item in items):
            flash("One or more items are unavailable. Update your cart.", "error")
        else:
            # Re-read current prices from the database and calculate the total on the server.
            with db() as con:
                fresh = con.execute("""SELECT foods.id,foods.name,foods.price,foods.available,cart.quantity
                    FROM cart JOIN foods ON foods.id=cart.food_id
                    WHERE cart.user_id=?""", (session["user_id"],)).fetchall()
                if not fresh or any(not x["available"] for x in fresh):
                    flash("Your cart changed. Please review it.", "error")
                    return redirect(url_for("view_cart"))
                total = sum(x["price"] * x["quantity"] for x in fresh)
                order_id = con.execute("""INSERT INTO orders(user_id,delivery_address,phone,total,status,payment_method)
                    VALUES(?,?,?,?,?,?)""", (session["user_id"], address, phone, total, "Pending", "COD")).lastrowid
                con.executemany("""INSERT INTO order_items(order_id,food_id,food_name,price,quantity)
                    VALUES(?,?,?,?,?)""", [(order_id,x["id"],x["name"],x["price"],x["quantity"]) for x in fresh])
                con.execute("DELETE FROM cart WHERE user_id=?", (session["user_id"],))
            flash(f"Order #{order_id} placed successfully (Cash on Delivery).", "success")
            return redirect(url_for("orders"))
    total = sum(x["price"] * x["quantity"] for x in items)
    return render_template("checkout.html", items=items, total=total)

@app.route("/orders")
@login_required
def orders():
    with db() as con:
        orders = con.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created_at DESC",
                             (session["user_id"],)).fetchall()
        details = {}
        for order in orders:
            details[order["id"]] = con.execute("SELECT * FROM order_items WHERE order_id=?",
                                               (order["id"],)).fetchall()
    return render_template("orders.html", orders=orders, details=details)

# Admin pages
@app.route("/admin")
@admin_required
def admin_dashboard():
    with db() as con:
        restaurants = con.execute("SELECT * FROM restaurants ORDER BY id DESC").fetchall()
        foods = con.execute("""SELECT foods.*,restaurants.name AS restaurant_name FROM foods
            JOIN restaurants ON restaurants.id=foods.restaurant_id ORDER BY foods.id DESC""").fetchall()
        orders = con.execute("""SELECT orders.*,users.username,users.email FROM orders
            JOIN users ON users.id=orders.user_id ORDER BY orders.created_at DESC""").fetchall()
    return render_template("admin.html", restaurants=restaurants, foods=foods, orders=orders,
                           statuses=["Pending","Confirmed","Preparing","Out for Delivery","Delivered","Cancelled"])

@app.post("/admin/restaurant/save")
@admin_required
def save_restaurant():
    rid = request.form.get("id", "").strip()
    name = request.form.get("name", "").strip()
    desc = request.form.get("description", "").strip()
    image = request.form.get("image_url", "").strip()
    if not name:
        flash("Restaurant name is required.", "error")
    else:
        with db() as con:
            if rid:
                con.execute("UPDATE restaurants SET name=?,description=?,image_url=? WHERE id=?",
                            (name,desc,image,rid))
            else:
                con.execute("INSERT INTO restaurants(name,description,image_url) VALUES(?,?,?)",
                            (name,desc,image))
        flash("Restaurant saved.", "success")
    return redirect(url_for("admin_dashboard"))

@app.post("/admin/restaurant/delete/<int:rid>")
@admin_required
def delete_restaurant(rid):
    with db() as con:
        con.execute("DELETE FROM restaurants WHERE id=?", (rid,))
    flash("Restaurant deleted.", "success")
    return redirect(url_for("admin_dashboard"))

@app.post("/admin/food/save")
@admin_required
def save_food():
    fid = request.form.get("id", "").strip()
    rid = request.form.get("restaurant_id", "").strip()
    name = request.form.get("name", "").strip()
    desc = request.form.get("description", "").strip()
    image = request.form.get("image_url", "").strip()
    price = request.form.get("price", "").strip()
    try:
        price_value = float(price)
        if price_value < 0 or not name:
            raise ValueError()
        with db() as con:
            if not con.execute("SELECT id FROM restaurants WHERE id=?", (rid,)).fetchone():
                raise ValueError()
            if fid:
                con.execute("""UPDATE foods SET restaurant_id=?,name=?,description=?,image_url=?,price=?
                    WHERE id=?""", (rid,name,desc,image,price_value,fid))
            else:
                con.execute("""INSERT INTO foods(restaurant_id,name,description,image_url,price)
                    VALUES(?,?,?,?,?)""", (rid,name,desc,image,price_value))
        flash("Food item saved.", "success")
    except (ValueError, sqlite3.IntegrityError):
        flash("Enter a valid restaurant, item name, and price.", "error")
    return redirect(url_for("admin_dashboard"))

@app.post("/admin/food/delete/<int:fid>")
@admin_required
def delete_food(fid):
    with db() as con:
        con.execute("DELETE FROM foods WHERE id=?", (fid,))
    flash("Food item deleted.", "success")
    return redirect(url_for("admin_dashboard"))

@app.post("/admin/food/availability/<int:fid>")
@admin_required
def toggle_food(fid):
    with db() as con:
        con.execute("UPDATE foods SET available=1-available WHERE id=?", (fid,))
    flash("Food availability updated.", "success")
    return redirect(url_for("admin_dashboard"))

@app.post("/admin/order/status/<int:oid>")
@admin_required
def update_order_status(oid):
    status = request.form.get("status", "")
    allowed = {"Pending","Confirmed","Preparing","Out for Delivery","Delivered","Cancelled"}
    if status not in allowed:
        flash("Invalid order status.", "error")
    else:
        with db() as con:
            con.execute("UPDATE orders SET status=? WHERE id=?", (status,oid))
        flash("Order status updated.", "success")
    return redirect(url_for("admin_dashboard"))

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="You do not have permission to view this page."), 403

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="The page you requested was not found."), 404

init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
