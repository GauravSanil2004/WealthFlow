"""WealthFlow — personal finance manager built with Flask and SQLite."""
from __future__ import annotations

import csv
import hmac
import io
import os
import secrets
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import (
    Flask, abort, flash, make_response, redirect, render_template,
    request, session, url_for,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "expenses.db")))
CURRENCY = os.getenv("CURRENCY", "INR")
CURRENCY_SYMBOL = os.getenv("CURRENCY_SYMBOL", "₹")
MAX_AMOUNT = Decimal("1000000000")
CATEGORIES = [
    "Food & Dining", "Groceries", "Transportation", "Housing & Utilities",
    "Entertainment", "Healthcare", "Shopping", "Education", "Personal Care",
    "Travel", "Salary", "Freelance", "Investment", "Other",
]
EXPENSE_CATEGORIES = [c for c in CATEGORIES if c not in ("Salary", "Freelance", "Investment")]
INCOME_CATEGORIES = ["Salary", "Freelance", "Investment", "Business", "Gift", "Other"]
PAYMENT_METHODS = ["UPI", "Cash", "Credit Card", "Debit Card", "Bank Transfer", "Other"]

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_urlsafe(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)
CSRFProtect(app)


def connect_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def db_query(sql, params=(), one=False, commit=False):
    conn = connect_db()
    try:
        cur = conn.execute(sql, params)
        result = cur.fetchone() if one else cur.fetchall()
        if commit:
            conn.commit()
        return result
    finally:
        conn.close()


def db_write(sql, params=()):
    conn = connect_db()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid, cur.rowcount
    finally:
        conn.close()


def init_db():
    conn = connect_db()
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK(kind IN ('income','expense')),
            amount REAL NOT NULL CHECK(amount > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'UPI',
            transaction_date TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_transactions_user_date ON transactions(user_id, transaction_date);
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            category TEXT NOT NULL,
            month TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            UNIQUE(user_id, category, month)
        );
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            target_amount REAL NOT NULL CHECK(target_amount > 0),
            saved_amount REAL NOT NULL DEFAULT 0 CHECK(saved_amount >= 0),
            target_date TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS recurring (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK(kind IN ('income','expense')),
            title TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            category TEXT NOT NULL,
            frequency TEXT NOT NULL CHECK(frequency IN ('Weekly','Monthly','Yearly')),
            next_date TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1
        );
        """)
        # Migrate the original project's expense table without deleting its data.
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "expenses" in tables:
            old_cols = {r["name"] for r in conn.execute("PRAGMA table_info(expenses)")}
            if {"amount", "category", "description", "date"}.issubset(old_cols):
                conn.execute("""
                    INSERT INTO transactions (user_id, kind, amount, category, description, payment_method, transaction_date)
                    SELECT NULL, 'expense', amount, category, description, 'UPI', date
                    FROM expenses
                    WHERE NOT EXISTS (
                        SELECT 1 FROM transactions t
                        WHERE t.user_id IS NULL AND t.kind='expense'
                          AND t.amount=expenses.amount AND t.category=expenses.category
                          AND t.description=expenses.description AND t.transaction_date=expenses.date
                    )
                """)
        conn.commit()
    finally:
        conn.close()


init_db()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in to access your finance dashboard.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def current_user():
    if not session.get("user_id"):
        return None
    return db_query("SELECT id, name, email FROM users WHERE id=?", (session["user_id"],), one=True)


def money(value):
    try:
        return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0.0


@app.context_processor
def inject_globals():
    return {
        "current_user": current_user(),
        "currency_symbol": CURRENCY_SYMBOL,
        "today": date.today().isoformat(),
        "this_month": date.today().strftime("%Y-%m"),
    }


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.route("/")
def home():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(name) < 2 or len(name) > 80:
            flash("Name must be between 2 and 80 characters.", "error")
        elif "@" not in email or len(email) > 160:
            flash("Enter a valid email address.", "error")
        elif len(password) < 8:
            flash("Use a password with at least 8 characters.", "error")
        else:
            try:
                user_id, _ = db_write(
                    "INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                    (name, email, generate_password_hash(password)),
                )
                # Attach imported legacy records to the first account created.
                db_write("UPDATE transactions SET user_id=? WHERE user_id IS NULL", (user_id,))
                session.clear()
                session["user_id"] = user_id
                session.permanent = True
                flash("Your account is ready. Welcome to WealthFlow!", "success")
                return redirect(url_for("dashboard"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "error")
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db_query("SELECT * FROM users WHERE email=?", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("auth.html", mode="login")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


def month_bounds(month_text):
    try:
        datetime.strptime(month_text, "%Y-%m")
        return month_text
    except (TypeError, ValueError):
        return date.today().strftime("%Y-%m")


@app.route("/dashboard")
@login_required
def dashboard():
    user_id = session["user_id"]
    selected_month = month_bounds(request.args.get("month", date.today().strftime("%Y-%m")))
    month_row = db_query("""
        SELECT
          COALESCE(SUM(CASE WHEN kind='income' THEN amount ELSE 0 END),0) income,
          COALESCE(SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END),0) expenses
        FROM transactions WHERE user_id=? AND substr(transaction_date,1,7)=?
    """, (user_id, selected_month), one=True)
    all_row = db_query("""
        SELECT
          COALESCE(SUM(CASE WHEN kind='income' THEN amount ELSE -amount END),0) balance,
          COALESCE(SUM(CASE WHEN kind='income' THEN amount ELSE 0 END),0) income,
          COALESCE(SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END),0) expenses
        FROM transactions WHERE user_id=?
    """, (user_id,), one=True)
    recent = db_query("SELECT * FROM transactions WHERE user_id=? ORDER BY transaction_date DESC,id DESC LIMIT 7", (user_id,))
    category_rows = db_query("""
        SELECT category, SUM(amount) total FROM transactions
        WHERE user_id=? AND kind='expense' AND substr(transaction_date,1,7)=?
        GROUP BY category ORDER BY total DESC
    """, (user_id, selected_month))
    trend_rows = db_query("""
        SELECT substr(transaction_date,1,7) month,
          SUM(CASE WHEN kind='income' THEN amount ELSE 0 END) income,
          SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END) expenses
        FROM transactions WHERE user_id=? AND transaction_date>=date('now','start of month','-5 months')
        GROUP BY substr(transaction_date,1,7) ORDER BY month
    """, (user_id,))
    budget_rows = db_query("""
        SELECT b.category,b.amount,COALESCE(SUM(t.amount),0) spent
        FROM budgets b LEFT JOIN transactions t
          ON t.user_id=b.user_id AND t.kind='expense' AND t.category=b.category
          AND substr(t.transaction_date,1,7)=b.month
        WHERE b.user_id=? AND b.month=? GROUP BY b.id ORDER BY b.category
    """, (user_id, selected_month))
    total_income = float(month_row["income"])
    total_expenses = float(month_row["expenses"])
    savings = total_income - total_expenses
    savings_rate = round((savings / total_income) * 100, 1) if total_income else 0
    return render_template(
        "dashboard.html", active="dashboard", selected_month=selected_month,
        month_income=total_income, month_expenses=total_expenses, savings=savings,
        savings_rate=savings_rate, balance=float(all_row["balance"]),
        all_income=float(all_row["income"]), all_expenses=float(all_row["expenses"]),
        recent=recent, category_rows=category_rows,
        trend_labels=[r["month"] for r in trend_rows],
        trend_income=[round(r["income"],2) for r in trend_rows],
        trend_expenses=[round(r["expenses"],2) for r in trend_rows],
        budget_rows=budget_rows,
    )


@app.route("/search")
@login_required
def global_search():
    """Search the signed-in user's transactions, budgets and savings goals."""
    query = request.args.get("q", "").strip()[:80]
    if not query:
        return redirect(url_for("dashboard"))

    user_id = session["user_id"]
    pattern = f"%{query}%"
    transaction_rows = db_query(
        """SELECT id, kind, amount, category, description, transaction_date
           FROM transactions
           WHERE user_id=? AND (description LIKE ? OR category LIKE ? OR payment_method LIKE ?)
           ORDER BY transaction_date DESC, id DESC LIMIT 20""",
        (user_id, pattern, pattern, pattern),
    )
    goal_rows = db_query(
        """SELECT id, title, target_amount, saved_amount, target_date
           FROM goals WHERE user_id=? AND title LIKE ?
           ORDER BY created_at DESC LIMIT 10""",
        (user_id, pattern),
    )
    budget_rows = db_query(
        """SELECT id, category, month, amount FROM budgets
           WHERE user_id=? AND (category LIKE ? OR month LIKE ?)
           ORDER BY month DESC, category LIMIT 10""",
        (user_id, pattern, pattern),
    )
    return render_template(
        "search.html", active="", query=query, transactions=transaction_rows,
        goals=goal_rows, budgets=budget_rows,
        result_count=len(transaction_rows) + len(goal_rows) + len(budget_rows),
    )


@app.route("/transactions")
@login_required
def transactions():
    user_id = session["user_id"]
    query = request.args.get("q", "").strip()[:80]
    kind = request.args.get("kind", "")
    category = request.args.get("category", "")
    month = request.args.get("month", "")
    sql = "SELECT * FROM transactions WHERE user_id=?"
    params = [user_id]
    if kind in ("income", "expense"):
        sql += " AND kind=?"; params.append(kind)
    if category in CATEGORIES:
        sql += " AND category=?"; params.append(category)
    if month:
        sql += " AND substr(transaction_date,1,7)=?"; params.append(month[:7])
    if query:
        sql += " AND (description LIKE ? OR category LIKE ?)"; params.extend([f"%{query}%", f"%{query}%"])
    sql += " ORDER BY transaction_date DESC,id DESC"
    rows = db_query(sql, params)
    return render_template("transactions.html", active="transactions", rows=rows, categories=CATEGORIES,
                           filters={"q":query,"kind":kind,"category":category,"month":month})


@app.route("/transactions/add", methods=["POST"])
@login_required
def add_transaction():
    kind = request.form.get("kind", "expense")
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    payment = request.form.get("payment_method", "UPI")
    raw_amount = request.form.get("amount", "")
    trans_date = request.form.get("transaction_date", date.today().isoformat())
    allowed_categories = INCOME_CATEGORIES if kind == "income" else EXPENSE_CATEGORIES
    try:
        amount = Decimal(raw_amount)
        datetime.strptime(trans_date, "%Y-%m-%d")
    except (InvalidOperation, ValueError, TypeError):
        flash("Enter a valid amount and transaction date.", "error")
        return redirect(request.referrer or url_for("dashboard"))
    if kind not in ("income", "expense") or category not in allowed_categories:
        flash("Choose a valid transaction type and category.", "error")
    elif not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        flash("Amount must be greater than zero and within the supported limit.", "error")
    elif not description or len(description) > 160 or payment not in PAYMENT_METHODS:
        flash("Add a description (up to 160 characters) and valid payment method.", "error")
    else:
        db_write("""INSERT INTO transactions(user_id,kind,amount,category,description,payment_method,transaction_date)
                    VALUES(?,?,?,?,?,?,?)""",
                 (session["user_id"], kind, money(amount), category, description, payment, trans_date))
        flash(f"{kind.title()} of {CURRENCY_SYMBOL}{money(amount):,.2f} saved.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/transactions/<int:transaction_id>/edit", methods=["GET", "POST"])
@login_required
def edit_transaction(transaction_id):
    row = db_query("SELECT * FROM transactions WHERE id=? AND user_id=?", (transaction_id, session["user_id"]), one=True)
    if not row:
        abort(404)
    if request.method == "POST":
        kind = request.form.get("kind", "")
        category = request.form.get("category", "")
        description = request.form.get("description", "").strip()
        payment = request.form.get("payment_method", "")
        try:
            amount = Decimal(request.form.get("amount", ""))
            trans_date = request.form.get("transaction_date", "")
            datetime.strptime(trans_date, "%Y-%m-%d")
        except (InvalidOperation, ValueError):
            flash("Enter a valid amount and date.", "error")
            return redirect(url_for("edit_transaction", transaction_id=transaction_id))
        allowed = INCOME_CATEGORIES if kind == "income" else EXPENSE_CATEGORIES
        if kind not in ("income","expense") or category not in allowed or payment not in PAYMENT_METHODS or not description or len(description)>160 or not amount.is_finite() or amount<=0 or amount>MAX_AMOUNT:
            flash("Please check all transaction fields.", "error")
        else:
            db_write("""UPDATE transactions SET kind=?,amount=?,category=?,description=?,payment_method=?,transaction_date=?
                        WHERE id=? AND user_id=?""",
                     (kind,money(amount),category,description,payment,trans_date,transaction_id,session["user_id"]))
            flash("Transaction updated.", "success")
            return redirect(url_for("transactions"))
    return render_template("edit_transaction.html", active="transactions", row=row,
                           income_categories=INCOME_CATEGORIES, expense_categories=EXPENSE_CATEGORIES,
                           payment_methods=PAYMENT_METHODS)


@app.post("/transactions/<int:transaction_id>/delete")
@login_required
def delete_transaction(transaction_id):
    _, count = db_write("DELETE FROM transactions WHERE id=? AND user_id=?", (transaction_id, session["user_id"]))
    flash("Transaction deleted." if count else "Transaction not found.", "success" if count else "error")
    return redirect(request.referrer or url_for("transactions"))


@app.route("/budgets", methods=["GET", "POST"])
@login_required
def budgets():
    user_id = session["user_id"]
    selected_month = month_bounds(request.values.get("month", date.today().strftime("%Y-%m")))
    if request.method == "POST":
        category = request.form.get("category", "")
        try:
            amount = Decimal(request.form.get("amount", ""))
        except InvalidOperation:
            amount = Decimal("0")
        if category not in EXPENSE_CATEGORIES or not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
            flash("Choose a category and enter a valid budget amount.", "error")
        else:
            db_write("""INSERT INTO budgets(user_id,category,month,amount) VALUES(?,?,?,?)
                        ON CONFLICT(user_id,category,month) DO UPDATE SET amount=excluded.amount""",
                     (user_id, category, selected_month, money(amount)))
            flash("Budget saved.", "success")
        return redirect(url_for("budgets", month=selected_month))
    rows = db_query("""
        SELECT b.id,b.category,b.amount,COALESCE(SUM(t.amount),0) spent
        FROM budgets b LEFT JOIN transactions t
          ON t.user_id=b.user_id AND t.kind='expense' AND t.category=b.category
          AND substr(t.transaction_date,1,7)=b.month
        WHERE b.user_id=? AND b.month=? GROUP BY b.id ORDER BY b.category
    """, (user_id, selected_month))
    return render_template("budgets.html", active="budgets", rows=rows, categories=EXPENSE_CATEGORIES, selected_month=selected_month)


@app.post("/budgets/<int:budget_id>/delete")
@login_required
def delete_budget(budget_id):
    db_write("DELETE FROM budgets WHERE id=? AND user_id=?", (budget_id, session["user_id"]))
    flash("Budget removed.", "success")
    return redirect(url_for("budgets"))


@app.route("/goals", methods=["GET", "POST"])
@login_required
def goals():
    user_id = session["user_id"]
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "contribute":
            goal_id = request.form.get("goal_id", type=int)
            try:
                contribution = Decimal(request.form.get("contribution", ""))
            except InvalidOperation:
                contribution = Decimal("0")
            goal = db_query("SELECT * FROM goals WHERE id=? AND user_id=?", (goal_id,user_id), one=True)
            if goal and contribution.is_finite() and contribution > 0:
                db_write("UPDATE goals SET saved_amount=MIN(target_amount,saved_amount+?) WHERE id=? AND user_id=?",
                         (money(contribution),goal_id,user_id))
                flash("Goal contribution added.", "success")
            else:
                flash("Enter a valid contribution.", "error")
        else:
            title = request.form.get("title", "").strip()
            try:
                target = Decimal(request.form.get("target_amount", ""))
                saved = Decimal(request.form.get("saved_amount", "0") or "0")
            except InvalidOperation:
                target, saved = Decimal("0"), Decimal("0")
            target_date = request.form.get("target_date", "").strip() or None
            if not title or len(title)>80 or not target.is_finite() or target<=0 or not saved.is_finite() or saved<0 or saved>target:
                flash("Check the goal name and amounts.", "error")
            else:
                db_write("INSERT INTO goals(user_id,title,target_amount,saved_amount,target_date) VALUES(?,?,?,?,?)",
                         (user_id,title,money(target),money(saved),target_date))
                flash("Savings goal created.", "success")
        return redirect(url_for("goals"))
    rows = db_query("SELECT * FROM goals WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    return render_template("goals.html", active="goals", rows=rows)


@app.post("/goals/<int:goal_id>/delete")
@login_required
def delete_goal(goal_id):
    db_write("DELETE FROM goals WHERE id=? AND user_id=?", (goal_id,session["user_id"]))
    flash("Savings goal removed.", "success")
    return redirect(url_for("goals"))


@app.route("/reports")
@login_required
def reports():
    user_id = session["user_id"]
    month = month_bounds(request.args.get("month", date.today().strftime("%Y-%m")))
    rows = db_query("""
      SELECT kind,category,SUM(amount) total,COUNT(*) count
      FROM transactions WHERE user_id=? AND substr(transaction_date,1,7)=?
      GROUP BY kind,category ORDER BY kind,total DESC
    """, (user_id,month))
    totals = db_query("""
      SELECT COALESCE(SUM(CASE WHEN kind='income' THEN amount ELSE 0 END),0) income,
             COALESCE(SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END),0) expenses
      FROM transactions WHERE user_id=? AND substr(transaction_date,1,7)=?
    """, (user_id,month), one=True)
    return render_template("reports.html", active="reports", rows=rows, month=month, totals=totals)


@app.route("/export.csv")
@login_required
def export_csv():
    rows = db_query("""SELECT transaction_date,kind,category,description,payment_method,amount
                        FROM transactions WHERE user_id=? ORDER BY transaction_date DESC,id DESC""",
                     (session["user_id"],))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date","Type","Category","Description","Payment method",f"Amount ({CURRENCY})"])
    for row in rows:
        writer.writerow([row["transaction_date"],row["kind"],row["category"],row["description"],row["payment_method"],row["amount"]])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=wealthflow-transactions.csv"
    return response


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    user = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if len(name) < 2 or len(name) > 80:
            flash("Name must be between 2 and 80 characters.", "error")
        else:
            db_write("UPDATE users SET name=? WHERE id=?", (name,session["user_id"]))
            flash("Profile updated.", "success")
            return redirect(url_for("settings"))
    return render_template("settings.html", active="settings", user=user)


@app.errorhandler(400)
def bad_request(error):
    return render_template("error.html", code=400, message="Your request could not be verified. Refresh the page and try again."), 400


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="The page or record you requested was not found."), 404


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")),
            debug=os.getenv("FLASK_DEBUG", "0") == "1")
