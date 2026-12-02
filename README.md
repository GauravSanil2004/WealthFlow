# WealthFlow — Personal Finance Management

WealthFlow is a responsive personal finance dashboard built with **Python, Flask, SQLite, HTML, CSS and JavaScript**. Its visual direction is inspired by the dark fintech dashboard reference supplied for this project.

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
- Existing legacy `expenses` table is migrated into the new transaction ledger on startup. On the first account registration, imported legacy records are assigned to that account.

## Requirements
- Python 3.10+
- Internet access for Google Fonts and Chart.js CDN (the application itself runs locally).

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
Set a long random `SECRET_KEY` in `.env` before deploying. Keep `.env` private. `DATABASE_PATH` can point to a different SQLite file. `CURRENCY` and `CURRENCY_SYMBOL` control the currency label (defaults to INR / ₹).

## Database and privacy
- Local records are stored in `expenses.db`.
- The included database file carries forward the uploaded project's existing expense records. The first account you create will own those imported records.
- `.gitignore` excludes `expenses.db`, WAL/SHM files, `.env`, virtual environments and Python caches. **Do not commit a database containing personal financial information.**
- Keep a private backup before replacing or deleting the database.

## GitHub
```bash
git init
git add .
git status
git commit -m "Build WealthFlow personal finance dashboard"
```
Before committing, verify `.env`, `expenses.db`, `.venv/`, and `__pycache__/` are not staged.

## Important notes
- The dashboard total balance is calculated as all-time income minus all-time expenses entered in WealthFlow. It is not connected to a bank and does not represent a verified bank balance.
- Budget usage is calculated from expense transactions in the selected month.
- Savings-goal contributions update the goal tracker; they do not create a bank transfer or transaction.
- Recurring payments, bank sync, email/SMS reminders and AI financial advice are not implemented in this version.
- Chart.js and Google Fonts load from CDNs. For offline use, vendor these assets locally.
