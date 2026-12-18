
import os
import sqlite3

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "food-ordering-demo-secret")

DATABASE = "food_ordering.db"


# Connect to database
def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


# Create database tables and sample data
def init_db():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS restaurants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT NOT NULL
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            restaurant_id INTEGER,
            name TEXT NOT NULL,
            description TEXT,
            price REAL NOT NULL,
            FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            total REAL NOT NULL,
            status TEXT DEFAULT 'Order Placed',
            payment_status TEXT DEFAULT 'Demo Payment Pending',
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            item_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        )
    """)

    # Add sample restaurants if the table is empty
    count = db.execute(
        "SELECT COUNT(*) FROM restaurants"
    ).fetchone()[0]

    if count == 0:
        db.execute(
            "INSERT INTO restaurants (name, location) VALUES (?, ?)",
            ("Karunya Food Court", "Karunya Campus")
        )

        db.execute(
            "INSERT INTO restaurants (name, location) VALUES (?, ?)",
            ("Spice Garden", "Coimbatore")
        )

        db.execute(
            "INSERT INTO restaurants (name, location) VALUES (?, ?)",
            ("Fresh Bites", "Karunya Campus")
        )

        restaurants = db.execute(
            "SELECT id FROM restaurants"
        ).fetchall()

        menu = [
            (restaurants[0]["id"], "Veg Burger", "Fresh vegetable burger", 80),
            (restaurants[0]["id"], "Sandwich", "Cheese vegetable sandwich", 60),
            (restaurants[0]["id"], "Fresh Juice", "Seasonal fruit juice", 50),
            (restaurants[1]["id"], "Veg Fried Rice", "Vegetable fried rice", 100),
            (restaurants[1]["id"], "Paneer Curry", "Paneer masala curry", 120),
            (restaurants[1]["id"], "Chapati", "Two soft chapatis", 40),
            (restaurants[2]["id"], "Veg Pizza", "Vegetable cheese pizza", 150),
            (restaurants[2]["id"], "Pasta", "Creamy white sauce pasta", 110),
        ]

        db.executemany("""
            INSERT INTO menu_items
            (restaurant_id, name, description, price)
            VALUES (?, ?, ?, ?)
        """, menu)

    # Update the existing restaurant name in the database
    db.execute(
        "UPDATE restaurants SET name = ? WHERE name = ?",
        ("Karunya Food Court", "Campus Cafe")
    )

    db.commit()
    db.close()


# Home page
@app.route("/")
def home():
    db = get_db()

    restaurants = db.execute(
        "SELECT * FROM restaurants"
    ).fetchall()

    db.close()

    return render_template(
        "home.html",
        restaurants=restaurants
    )


# User registration
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email or not password:
            flash("Please fill all the fields.")
            return redirect(url_for("register"))

        db = get_db()

        try:
            cursor = db.execute("""
                INSERT INTO users (name, email, password)
                VALUES (?, ?, ?)
            """, (
                name,
                email,
                generate_password_hash(password)
            ))

            db.commit()
            session["user_id"] = cursor.lastrowid
            session["user_name"] = name

            flash("Registration successful!")

        except sqlite3.IntegrityError:
            flash("Email already registered.")

        finally:
            db.close()

        if "user_id" in session:
            return redirect(url_for("home"))

    return render_template("register.html")


# Restaurant menu
@app.route("/menu/<int:restaurant_id>")
def menu(restaurant_id):
    db = get_db()

    restaurant = db.execute(
        "SELECT * FROM restaurants WHERE id = ?",
        (restaurant_id,)
    ).fetchone()

    items = db.execute(
        "SELECT * FROM menu_items WHERE restaurant_id = ?",
        (restaurant_id,)
    ).fetchall()

    db.close()

    if restaurant is None:
        flash("Restaurant not found.")
        return redirect(url_for("home"))

    return render_template(
        "menu.html",
        restaurant=restaurant,
        items=items
    )


# Add item to cart
@app.route("/add_to_cart/<int:item_id>")
def add_to_cart(item_id):
    db = get_db()

    item = db.execute(
        "SELECT * FROM menu_items WHERE id = ?",
        (item_id,)
    ).fetchone()

    db.close()

    if item is None:
        flash("Menu item not found.")
        return redirect(url_for("home"))

    cart = session.get("cart", {})
    item_key = str(item_id)

    cart[item_key] = cart.get(item_key, 0) + 1

    session["cart"] = cart
    flash("Item added to cart.")

    return redirect(request.referrer or url_for("home"))


# View cart
@app.route("/cart")
def cart():
    cart_items = []
    total = 0

    db = get_db()

    for item_id, quantity in session.get("cart", {}).items():
        item = db.execute(
            "SELECT * FROM menu_items WHERE id = ?",
            (int(item_id),)
        ).fetchone()

        if item:
            subtotal = item["price"] * quantity

            cart_items.append({
                "id": item["id"],
                "name": item["name"],
                "price": item["price"],
                "quantity": quantity,
                "subtotal": subtotal
            })

            total += subtotal

    db.close()

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )


# Place order
@app.route("/checkout", methods=["POST"])
def checkout():
    if "user_id" not in session:
        flash("Please register before placing an order.")
        return redirect(url_for("register"))

    cart_items = session.get("cart", {})

    if not cart_items:
        flash("Your cart is empty.")
        return redirect(url_for("cart"))

    db = get_db()

    total = 0
    valid_items = []

    for item_id, quantity in cart_items.items():
        item = db.execute(
            "SELECT * FROM menu_items WHERE id = ?",
            (int(item_id),)
        ).fetchone()

        if item and quantity > 0:
            subtotal = item["price"] * quantity
            total += subtotal
            valid_items.append((item, quantity))

    if not valid_items:
        db.close()
        session["cart"] = {}
        flash("Your cart is empty.")
        return redirect(url_for("cart"))

    cursor = db.execute("""
        INSERT INTO orders (user_id, total)
        VALUES (?, ?)
    """, (session["user_id"], total))

    order_id = cursor.lastrowid

    for item, quantity in valid_items:
        db.execute("""
            INSERT INTO order_items
            (order_id, item_name, quantity, price)
            VALUES (?, ?, ?, ?)
        """, (
            order_id,
            item["name"],
            quantity,
            item["price"]
        ))

    db.commit()
    db.close()

    session["cart"] = {}

    flash("Order placed successfully!")
    return redirect(url_for("order_detail", order_id=order_id))


# View all user orders
@app.route("/orders")
def orders():
    if "user_id" not in session:
        flash("Please register first.")
        return redirect(url_for("register"))

    db = get_db()

    user_orders = db.execute("""
        SELECT * FROM orders
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    db.close()

    return render_template(
        "orders.html",
        orders=user_orders
    )


# Order details and tracking
@app.route("/order/<int:order_id>")
def order_detail(order_id):
    if "user_id" not in session:
        flash("Please register first.")
        return redirect(url_for("register"))

    db = get_db()

    order = db.execute("""
        SELECT * FROM orders
        WHERE id = ? AND user_id = ?
    """, (
        order_id,
        session["user_id"]
    )).fetchone()

    if order is None:
        db.close()
        flash("Order not found.")
        return redirect(url_for("orders"))

    items = db.execute("""
        SELECT * FROM order_items
        WHERE order_id = ?
    """, (order_id,)).fetchall()

    db.close()

    return render_template(
        "order_detail.html",
        order=order,
        items=items
    )


# Demo payment
@app.route("/payment/<int:order_id>", methods=["POST"])
def payment(order_id):
    if "user_id" not in session:
        return redirect(url_for("register"))

    db = get_db()

    order = db.execute("""
        SELECT * FROM orders
        WHERE id = ? AND user_id = ?
    """, (
        order_id,
        session["user_id"]
    )).fetchone()

    if order:
        db.execute("""
            UPDATE orders
            SET payment_status = ?
            WHERE id = ?
        """, ("Demo Payment Successful", order_id))

        db.commit()
        flash("Demo payment successful!")

    db.close()

    return redirect(url_for("order_detail", order_id=order_id))


# Initialise database when application loads
init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", debug=False, port=port)
