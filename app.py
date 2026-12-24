import os
import sqlite3
from datetime import date

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_user,
    get_db,
    get_user_by_email,
    init_db,
    seed_db,
)

app = Flask(__name__)
# The fallback is for local development only; set SECRET_KEY anywhere else.
app.secret_key = os.environ.get("SECRET_KEY") or "dev-only-secret-key"

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("landing"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    error = None
    if not name or not email or not password or not confirm_password:
        error = "All fields are required."
    elif "@" not in email:
        error = "Enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif password != confirm_password:
        error = "Passwords do not match."
    else:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = "An account with that email already exists."

    if error:
        return render_template("register.html", error=error, name=name, email=email), 400

    return redirect(url_for("login", registered=1))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("landing"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        error = "All fields are required."
        return render_template("login.html", error=error, email=email), 400

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        error = "Invalid email or password."
        return render_template("login.html", error=error, email=email), 401

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("landing"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    # Sample data for the page design; a later step reads this from the database.
    user = {
        "name": session["user_name"],
        "email": "demo@spendly.com",
        "member_since": "1 November 2026",
    }
    # (date, description, category, amount), newest first
    samples = (
        ("2026-11-26", "Groceries", "Food", 52.30),
        ("2026-11-22", "Miscellaneous", "Other", 10.00),
        ("2026-11-18", "T-shirt", "Shopping", 64.40),
        ("2026-11-14", "Movie ticket", "Entertainment", 18.99),
        ("2026-11-10", "Pharmacy", "Health", 30.00),
        ("2026-11-07", "Electricity bill", "Bills", 120.75),
        ("2026-11-04", "Fuel", "Transport", 45.00),
        ("2026-11-01", "Lunch", "Food", 12.50),
    )
    transactions = [
        {
            "date": date.fromisoformat(day).strftime("%d %b %Y"),
            "description": description,
            "category": category,
            "amount": amount,
        }
        for day, description, category, amount in samples
    ]

    totals = dict.fromkeys(CATEGORIES, 0)
    for transaction in transactions:
        totals[transaction["category"]] += transaction["amount"]
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    largest = ranked[0][1]
    categories = [
        {"name": name, "total": total, "width": round(total / largest * 100)}
        for name, total in ranked
    ]

    stats = {
        "total": sum(totals.values()),
        "count": len(transactions),
        "top_category": ranked[0][0],
    }
    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
    )


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
