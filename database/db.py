import sqlite3
from datetime import date
from pathlib import Path

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)

# Inclusive date bounds; a bound that is None is ignored.
_DATE_FILTER = (
    "AND (:start_date IS NULL OR date >= :start_date) "
    "AND (:end_date IS NULL OR date <= :end_date) "
)


def get_db():
    """Open a connection to the database. The caller must close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the tables if they do not exist."""
    conn = get_db()
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    name          TEXT NOT NULL,
                    email         TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at    TEXT DEFAULT (datetime('now'))
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS expenses (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id     INTEGER NOT NULL REFERENCES users(id),
                    amount      REAL NOT NULL,
                    category    TEXT NOT NULL,
                    date        TEXT NOT NULL,
                    description TEXT,
                    created_at  TEXT DEFAULT (datetime('now'))
                )
                """
            )
    finally:
        conn.close()


def create_user(name, email, password):
    """Insert a user and return the new id.

    Raises sqlite3.IntegrityError if the email is already registered.
    """
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            ).lastrowid
    finally:
        conn.close()


def get_user_by_email(email):
    """Return the user row for this email, or None if there is no such user."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    finally:
        conn.close()


def get_user_by_id(user_id):
    """Return the user's id, name, email and created_at, or None."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()


def create_expense(user_id, amount, category, expense_date, description=None):
    """Insert an expense and return the new id.

    expense_date is a YYYY-MM-DD string.
    """
    conn = get_db()
    try:
        with conn:
            return conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, expense_date, description),
            ).lastrowid
    finally:
        conn.close()


def get_recent_expenses(user_id, limit=10, start_date=None, end_date=None):
    """Return the user's expenses, newest first.

    start_date and end_date are optional inclusive YYYY-MM-DD bounds.
    """
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE user_id = :user_id " + _DATE_FILTER +
            "ORDER BY date DESC, id DESC LIMIT :limit",
            {
                "user_id": user_id,
                "start_date": start_date,
                "end_date": end_date,
                "limit": limit,
            },
        ).fetchall()
    finally:
        conn.close()


def get_category_totals(user_id, start_date=None, end_date=None):
    """Return category, total and count for each category the user has used.

    start_date and end_date are optional inclusive YYYY-MM-DD bounds.
    """
    conn = get_db()
    try:
        return conn.execute(
            "SELECT category, SUM(amount) AS total, COUNT(*) AS count "
            "FROM expenses WHERE user_id = :user_id " + _DATE_FILTER +
            "GROUP BY category",
            {"user_id": user_id, "start_date": start_date, "end_date": end_date},
        ).fetchall()
    finally:
        conn.close()


def seed_db():
    """Insert a demo user and sample expenses, only if there are no users."""
    conn = get_db()
    try:
        with conn:
            if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                return

            user_id = conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
            ).lastrowid

            # (day of month, amount, category, description)
            samples = (
                (1, 12.50, "Food", "Lunch"),
                (4, 45.00, "Transport", "Fuel"),
                (7, 120.75, "Bills", "Electricity bill"),
                (10, 30.00, "Health", "Pharmacy"),
                (14, 18.99, "Entertainment", "Movie ticket"),
                (18, 64.40, "Shopping", "T-shirt"),
                (22, 10.00, "Other", "Miscellaneous"),
                (26, 52.30, "Food", "Groceries"),
            )
            today = date.today()
            conn.executemany(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    (user_id, amount, category, today.replace(day=day).isoformat(), description)
                    for day, amount, category, description in samples
                ],
            )
    finally:
        conn.close()
