from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import StringIO
import csv
import sqlite3
from pathlib import Path
import os
import sys
import threading
import time
import webbrowser
import secrets

from flask import Flask, flash, redirect, render_template, request, Response, url_for

# Assets (templates/static) are bundled beside the executable by PyInstaller.
BASE_DIR = Path(__file__).resolve().parent

# Keep user data outside the installation folder so it survives app updates
# and works when the app is installed under Program Files or run from a USB drive.
APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "KharjYar"
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DATA_DIR / "database.db"
SECRET_PATH = APP_DATA_DIR / "secret.key"
if SECRET_PATH.exists():
    SECRET_KEY = SECRET_PATH.read_text(encoding="utf-8").strip()
else:
    SECRET_KEY = secrets.token_hex(32)
    SECRET_PATH.write_text(SECRET_KEY, encoding="utf-8")

app = Flask(__name__, template_folder=str(BASE_DIR / "templates"),
            static_folder=str(BASE_DIR / "static"))
app.config["SECRET_KEY"] = SECRET_KEY
app.config["DATABASE"] = str(DB_PATH)

INCOME_CATEGORIES = ["حقوق", "فروش", "هدیه", "سرمایه‌گذاری", "سایر درآمد"]
EXPENSE_CATEGORIES = ["خوراک", "حمل‌ونقل", "خرید", "قبوض", "آموزش", "سلامت", "تفریح", "خانه", "سایر هزینه"]


def get_db():
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                title TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount > 0),
                category TEXT NOT NULL,
                transaction_date TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL UNIQUE,
                amount INTEGER NOT NULL CHECK(amount > 0)
            );
        """)
        db.commit()


def parse_amount(value):
    try:
        cleaned = str(value).replace(",", "").replace("٬", "").strip()
        amount = Decimal(cleaned)
        if not amount.is_finite() or amount <= 0 or amount != amount.to_integral_value():
            return None
        return int(amount)
    except (InvalidOperation, ValueError):
        return None


def valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


def get_summary(db):
    income = db.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='income'").fetchone()[0]
    expense = db.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE kind='expense'").fetchone()[0]
    return {"income": income, "expense": expense, "balance": income - expense}


@app.template_filter("money")
def money(value):
    return f"{int(value or 0):,}"


@app.route("/")
def index():
    with get_db() as db:
        summary = get_summary(db)
        recent = db.execute(
            "SELECT * FROM transactions ORDER BY transaction_date DESC, id DESC LIMIT 7"
        ).fetchall()
        monthly = db.execute("""
            SELECT substr(transaction_date, 1, 7) AS month,
                   SUM(CASE WHEN kind='income' THEN amount ELSE 0 END) AS income,
                   SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END) AS expense
            FROM transactions
            WHERE transaction_date >= date('now', '-5 months', 'start of month')
            GROUP BY month ORDER BY month
        """).fetchall()
        categories = db.execute("""
            SELECT category, SUM(amount) AS total
            FROM transactions WHERE kind='expense'
            GROUP BY category ORDER BY total DESC LIMIT 7
        """).fetchall()
    return render_template("index.html", summary=summary, recent=recent,
                           monthly=[dict(r) for r in monthly],
                           categories=[dict(r) for r in categories])


@app.route("/transactions")
def transactions():
    kind = request.args.get("kind", "")
    search = request.args.get("q", "").strip()
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    query = "SELECT * FROM transactions WHERE 1=1"
    params = []
    if kind in ("income", "expense"):
        query += " AND kind=?"
        params.append(kind)
    if search:
        query += " AND (title LIKE ? OR category LIKE ? OR note LIKE ?)"
        params.extend([f"%{search}%"] * 3)
    if start and valid_date(start):
        query += " AND transaction_date>=?"
        params.append(start)
    if end and valid_date(end):
        query += " AND transaction_date<=?"
        params.append(end)
    query += " ORDER BY transaction_date DESC, id DESC"
    with get_db() as db:
        rows = db.execute(query, params).fetchall()
    return render_template("transactions.html", rows=rows, kind=kind, q=search, start=start, end=end)


@app.route("/transactions/new", methods=["GET", "POST"])
def add_transaction():
    if request.method == "POST":
        kind = request.form.get("kind", "")
        title = request.form.get("title", "").strip()
        amount = parse_amount(request.form.get("amount", ""))
        category = request.form.get("category", "").strip()
        tx_date = request.form.get("transaction_date", "")
        note = request.form.get("note", "").strip()

        allowed = INCOME_CATEGORIES if kind == "income" else EXPENSE_CATEGORIES if kind == "expense" else []
        if not title or len(title) > 80:
            flash("عنوان را وارد کنید (حداکثر ۸۰ نویسه).", "error")
        elif amount is None:
            flash("مبلغ باید یک عدد صحیح بزرگ‌تر از صفر باشد.", "error")
        elif category not in allowed:
            flash("دسته‌بندی انتخاب‌شده معتبر نیست.", "error")
        elif not valid_date(tx_date):
            flash("تاریخ معتبر نیست.", "error")
        else:
            with get_db() as db:
                db.execute("""INSERT INTO transactions
                    (kind, title, amount, category, transaction_date, note)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (kind, title, amount, category, tx_date, note[:500]))
                db.commit()
            flash("تراکنش با موفقیت ثبت شد.", "success")
            return redirect(url_for("transactions"))

    return render_template("transaction_form.html", mode="new", item=None,
                           income_categories=INCOME_CATEGORIES,
                           expense_categories=EXPENSE_CATEGORIES,
                           today=date.today().isoformat())


@app.route("/transactions/<int:transaction_id>/edit", methods=["GET", "POST"])
def edit_transaction(transaction_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM transactions WHERE id=?", (transaction_id,)).fetchone()
        if item is None:
            flash("تراکنش موردنظر پیدا نشد.", "error")
            return redirect(url_for("transactions"))

        if request.method == "POST":
            kind = request.form.get("kind", "")
            title = request.form.get("title", "").strip()
            amount = parse_amount(request.form.get("amount", ""))
            category = request.form.get("category", "").strip()
            tx_date = request.form.get("transaction_date", "")
            note = request.form.get("note", "").strip()
            allowed = INCOME_CATEGORIES if kind == "income" else EXPENSE_CATEGORIES if kind == "expense" else []

            if not title or len(title) > 80:
                flash("عنوان را وارد کنید (حداکثر ۸۰ نویسه).", "error")
            elif amount is None:
                flash("مبلغ باید یک عدد صحیح بزرگ‌تر از صفر باشد.", "error")
            elif category not in allowed:
                flash("دسته‌بندی انتخاب‌شده معتبر نیست.", "error")
            elif not valid_date(tx_date):
                flash("تاریخ معتبر نیست.", "error")
            else:
                db.execute("""UPDATE transactions SET kind=?, title=?, amount=?,
                    category=?, transaction_date=?, note=? WHERE id=?""",
                    (kind, title, amount, category, tx_date, note[:500], transaction_id))
                db.commit()
                flash("تراکنش ویرایش شد.", "success")
                return redirect(url_for("transactions"))

    return render_template("transaction_form.html", mode="edit", item=item,
                           income_categories=INCOME_CATEGORIES,
                           expense_categories=EXPENSE_CATEGORIES, today=date.today().isoformat())


@app.post("/transactions/<int:transaction_id>/delete")
def delete_transaction(transaction_id):
    with get_db() as db:
        db.execute("DELETE FROM transactions WHERE id=?", (transaction_id,))
        db.commit()
    flash("تراکنش حذف شد.", "success")
    return redirect(url_for("transactions"))


@app.route("/budgets", methods=["GET", "POST"])
def budgets():
    if request.method == "POST":
        category = request.form.get("category", "").strip()
        amount = parse_amount(request.form.get("amount", ""))
        if category not in EXPENSE_CATEGORIES:
            flash("دسته‌بندی معتبر نیست.", "error")
        elif amount is None:
            flash("مبلغ بودجه باید عدد صحیح بزرگ‌تر از صفر باشد.", "error")
        else:
            with get_db() as db:
                db.execute("""INSERT INTO budgets(category, amount) VALUES(?, ?)
                    ON CONFLICT(category) DO UPDATE SET amount=excluded.amount""", (category, amount))
                db.commit()
            flash("بودجه ذخیره شد.", "success")
            return redirect(url_for("budgets"))

    month = date.today().strftime("%Y-%m")
    with get_db() as db:
        rows = db.execute("""
            SELECT b.id, b.category, b.amount,
                   COALESCE(SUM(t.amount), 0) AS spent
            FROM budgets b
            LEFT JOIN transactions t ON t.category=b.category
                AND t.kind='expense' AND substr(t.transaction_date,1,7)=?
            GROUP BY b.id ORDER BY b.category
        """, (month,)).fetchall()
    return render_template("budgets.html", rows=rows, categories=EXPENSE_CATEGORIES, month=month)


@app.post("/budgets/<int:budget_id>/delete")
def delete_budget(budget_id):
    with get_db() as db:
        db.execute("DELETE FROM budgets WHERE id=?", (budget_id,))
        db.commit()
    flash("بودجه حذف شد.", "success")
    return redirect(url_for("budgets"))


@app.route("/reports")
def reports():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    if not (len(month) == 7 and month[4] == "-" and month[:4].isdigit() and month[5:].isdigit()
            and 1 <= int(month[5:]) <= 12):
        month = date.today().strftime("%Y-%m")
    with get_db() as db:
        totals = db.execute("""
            SELECT
              COALESCE(SUM(CASE WHEN kind='income' THEN amount END),0) income,
              COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) expense
            FROM transactions WHERE substr(transaction_date,1,7)=?
        """, (month,)).fetchone()
        by_category = db.execute("""
            SELECT category, SUM(amount) total FROM transactions
            WHERE kind='expense' AND substr(transaction_date,1,7)=?
            GROUP BY category ORDER BY total DESC
        """, (month,)).fetchall()
    return render_template("reports.html", month=month, totals=totals, by_category=by_category)


@app.route("/export.csv")
def export_csv():
    with get_db() as db:
        rows = db.execute("""
            SELECT transaction_date, kind, title, category, amount, note
            FROM transactions ORDER BY transaction_date DESC, id DESC
        """).fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["date", "type", "title", "category", "amount", "note"])
    for row in rows:
        writer.writerow([row["transaction_date"], row["kind"], row["title"],
                         row["category"], row["amount"], row["note"]])
    # UTF-8 BOM improves Persian text compatibility in spreadsheet programs.
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=kharjyar-transactions.csv"})


@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat()}


init_db()

def run_desktop_app():
    """Start a local-only server and open the default browser."""
    from waitress import serve

    host = "127.0.0.1"
    port = 5000
    url = f"http://{host}:{port}/"

    def open_browser():
        # Give the local server a moment to start before opening the browser.
        time.sleep(1.2)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    run_desktop_app()
