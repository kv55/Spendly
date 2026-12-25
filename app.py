import math
import os
import sqlite3
from datetime import date, datetime

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    get_category_totals,
    get_recent_expenses,
    get_user_by_email,
    get_user_by_id,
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


# --- Date filter ---

def _parse_date(value):
    """Return value as YYYY-MM-DD, or None if it is empty or unreadable."""
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _date_range(args):
    """Read the optional "from" and "to" dates.

    Returns (start_date, end_date, error). A date that is empty or unreadable
    is None.
    """
    raw_start, raw_end = args.get("from", ""), args.get("to", "")
    start_date, end_date = _parse_date(raw_start), _parse_date(raw_end)

    error = None
    if (raw_start and not start_date) or (raw_end and not end_date):
        error = "Enter dates as YYYY-MM-DD."
    elif start_date and end_date and start_date > end_date:
        error = '"From" date must not be after "To" date.'
    return start_date, end_date, error


# --- End date filter ---


# --- Transaction history ---

def _transaction_history(user_id, start_date=None, end_date=None):
    return [
        {
            "date": date.fromisoformat(expense["date"]).strftime("%d %b %Y"),
            "description": expense["description"] or "—",
            "category": expense["category"],
            "amount": expense["amount"],
        }
        for expense in get_recent_expenses(
            user_id, start_date=start_date, end_date=end_date
        )
    ]


# --- End transaction history ---


# --- Summary ---

def _summary(rows):
    totals = {row["category"]: row["total"] for row in rows}
    # max() keeps the first of equal values, so ties follow CATEGORIES order.
    used = [name for name in CATEGORIES if name in totals]
    return {
        "total": sum(totals.values()),
        "count": sum(row["count"] for row in rows),
        "top_category": max(used, key=totals.get) if used else "—",
    }


# --- End summary ---


# --- Category breakdown ---

def _category_breakdown(rows):
    totals = dict.fromkeys(CATEGORIES, 0)
    for row in rows:
        if row["category"] in totals:
            totals[row["category"]] = row["total"]
    # The sort is stable, so ties stay in CATEGORIES order.
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    largest = ranked[0][1]
    return [
        {
            "name": name,
            "total": total,
            "width": round(total / largest * 100) if largest else 0,
        }
        for name, total in ranked
    ]


# --- End category breakdown ---


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    account = get_user_by_id(user_id)
    if account is None:
        session.clear()
        return redirect(url_for("login"))

    joined = datetime.fromisoformat(account["created_at"])
    user = {
        "name": account["name"],
        "email": account["email"],
        "member_since": f"{joined.day} {joined:%B %Y}",
    }
    start_date, end_date, error = _date_range(request.args)
    # An invalid range filters nothing; the inputs keep the readable dates.
    applied = (None, None) if error else (start_date, end_date)
    category_totals = get_category_totals(user_id, *applied)
    page = render_template(
        "profile.html",
        user=user,
        stats=_summary(category_totals),
        transactions=_transaction_history(user_id, *applied),
        categories=_category_breakdown(category_totals),
        start_date=start_date,
        end_date=end_date,
        filtered=any(applied),
        added=request.args.get("added") == "1",
        error=error,
    )
    return page, 400 if error else 200


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# --- Add expense ---

MAX_DESCRIPTION_LENGTH = 200


def _parse_amount(value):
    """Return value rounded to 2 decimals, or None if it is not above zero."""
    try:
        amount = float(value)
    except ValueError:
        return None
    if not math.isfinite(amount):
        return None
    amount = round(amount, 2)
    return amount if amount > 0 else None


def _expense_from_form(form):
    """Validate the add-expense form.

    Returns (expense, error). expense holds the arguments for create_expense()
    and is None when there is an error.
    """
    amount = _parse_amount(form.get("amount", ""))
    category = form.get("category", "")
    expense_date = _parse_date(form.get("date", ""))
    description = form.get("description", "").strip()

    if amount is None:
        return None, "Enter an amount greater than zero."
    if category not in CATEGORIES:
        return None, "Choose a category."
    if expense_date is None:
        return None, "Enter a date as YYYY-MM-DD."
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return None, "Description must be 200 characters or fewer."

    return {
        "amount": amount,
        "category": category,
        "expense_date": expense_date,
        "description": description or None,
    }, None


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    if get_user_by_id(user_id) is None:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "GET":
        values = {"date": date.today().isoformat()}
        error = None
    else:
        values = request.form
        expense, error = _expense_from_form(values)
        if expense:
            create_expense(user_id, **expense)
            return redirect(url_for("profile", added=1))

    page = render_template(
        "add_expense.html",
        categories=CATEGORIES,
        values=values,
        error=error,
    )
    return page, 400 if error else 200


# --- End add expense ---


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
