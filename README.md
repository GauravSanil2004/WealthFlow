# WealthFlow — Personal Finance Management

WealthFlow is a responsive personal finance dashboard built with **Python, Flask, PostgreSQL, Flask-SocketIO, HTML, CSS and JavaScript**. Its visual direction is inspired by the dark fintech dashboard reference supplied for this project.

## Features

- Global search across your transactions, savings goals, and budgets.

- Secure account registration and sign-in (Werkzeug password hashing, Flask-WTF CSRF protection).
- Private, per-user financial records.
- Income and expense transactions with category, date and payment method.
- Edit, delete, search and filter transaction history.
- Dashboard with balance, monthly income, expenses, savings rate and cash-flow charts.
- Category-wise expense analytics.
- Monthly category budgets with progress and overspend indicators.
- Savings goals with contributions.
- Monthly reports and CSV export.
- Responsive dark dashboard with mobile navigation.
- Password reset flow (database-backed, single-use, 1-hour tokens; no email provider is configured yet, so in `FLASK_DEBUG=1` the reset link is shown on screen).
- Password reset tokens and rate-limit counters are stored in the database.

## Requirements
- Python 3.10+
- PostgreSQL 13+ (set `DATABASE_URL` in `.env`)
- Internet access for Google Fonts, Chart.js and Socket.IO CDNs.

## Run on Windows (PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```
Open http://127.0.0.1:5000 and create your account.

If PowerShell blocks activation, use Command Prompt:
```bat
py -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
python app.py
```

## Run on macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

## Configuration
Set the following in `.env` (see `.env.example`):

- `SECRET_KEY` — long random secret; keep it private and stable so sessions stay valid across restarts.
- `DATABASE_URL` — PostgreSQL connection string, e.g. `postgresql://postgres:password@localhost:5432/wealthflow_db`.
- `CURRENCY` / `CURRENCY_SYMBOL` — currency label (defaults to INR / ₹).
- `FLASK_DEBUG` — `1` for local development, `0` in production.
- `COOKIE_SECURE` — set to `1` when served over HTTPS (e.g. on Render).
- `PORT` — port for `python app.py` (defaults to 5000) and for Gunicorn on hosts like Render.

## Production / Render
Start the app with Gunicorn. The included `gunicorn.conf.py` binds to `0.0.0.0:$PORT` and runs one threaded worker (`gthread`), which is required for Flask-SocketIO long-lived connections:

```bash
gunicorn app:app
```

On Render set `SECRET_KEY`, `DATABASE_URL`, `COOKIE_SECURE=1`, and `FLASK_DEBUG=0` in the service environment.

## Database and privacy
- Records are stored in the PostgreSQL database configured by `DATABASE_URL`; tables are created automatically on startup.
- Email delivery for password reset is not configured. In production the reset link is only logged, not shown or emailed.
- `.env`, virtual environments and Python caches are excluded from version control. **Do not commit real credentials or personal financial information.**

## GitHub
```bash
git init
git add .
git status
git commit -m "Build WealthFlow personal finance dashboard"
```
Before committing, verify `.env`, `.venv/`, and `__pycache__/` are not staged.

## Important notes
- The dashboard total balance is calculated as all-time income minus all-time expenses entered in WealthFlow. It is not connected to a bank and does not represent a verified bank balance.
- Budget usage is calculated from expense transactions in the selected month.
- Savings-goal contributions update the goal tracker; they do not create a bank transfer or transaction.
- Recurring payments, bank sync, email/SMS reminders and AI financial advice are not implemented in this version.
- Chart.js and Google Fonts load from CDNs. For offline use, vendor these assets locally.
