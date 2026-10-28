# My Finance — Windows personal finance app

A local-first personal finance web application using React + TypeScript, FastAPI and SQLite. Financial records remain on the current PC and the database is encrypted at rest; no cloud database is used.

## Requirements

- Windows 10/11
- Python 3.11 or newer (`py -3 --version`)
- Node.js LTS with npm (`node --version`, `npm --version`)
- Internet is needed for the initial dependency installation. Normal data entry works locally after installation; the UI currently imports Google Fonts from the internet, but falls back to system fonts if offline.

## Quick start

1. Extract the `local-finance-app` folder to a normal writable location, e.g. `Documents\LocalFinance`.
2. Double-click `start-windows.bat`.
3. On first launch, it creates `.venv`, installs backend packages and installs frontend packages. Two terminal windows start.
4. The app opens at <http://127.0.0.1:5173>. The API and interactive API documentation are at <http://127.0.0.1:8000> and <http://127.0.0.1:8000/docs>.
5. Create accounts first, then add categories and transactions. Use the Transfers page to move funds between accounts.

The backend binds to `127.0.0.1` (loopback), not the LAN interface. Do not change this to `0.0.0.0` unless you intentionally want other devices to be able to connect.

## Where the data lives

Encrypted database: `%USERPROFILE%\.local-finance-app\finance.db`

Password metadata (salt and KDF settings only): `%USERPROFILE%\.local-finance-app\security.json`

Backups: `%USERPROFILE%\.local-finance-app\backups\`

The `GET /api/settings/storage` endpoint returns the exact paths. The encrypted database is outside the project directory, so reinstalling or replacing the project does not normally remove the records. To move the database, stop the backend and copy `finance.db` and `security.json` plus any desired encrypted backups to a safe location. You can override the data directory by setting `FINANCE_DATA_DIR` before starting the backend.

## Features in this version

- Multiple accounts with per-account currency and opening balance.
- Income and expense transactions with date, time, description, category/subcategory and comma-separated tags.
- Search across descriptions, account/category names and tags.
- Edit and delete transactions; account balances are calculated from opening balance + income - expenses - transfers out + transfers in.
- Transfers between accounts. For different currencies, enter both the amount debited and amount received. Transfers do not count as income/expenses.
- Reports group income and expense totals by currency, and expenses by category and currency. It intentionally does not add unlike currencies together.
- **Charts** sidebar page: income and expense category pie charts with hover name, percentage and amount; wealth history; and income-versus-expense trend lines. All charts share custom start/end dates and a currency selector. Currency totals remain separate, and the wealth line reconstructs balances from opening balances, transactions and transfers.
- CSV export from Transactions; database backup from the header.
- Optional demo data: `POST http://127.0.0.1:8000/api/dev/seed` (only seeds an empty database).

## Database schema

| Table | Purpose |
|---|---|
| `accounts` | Account name, ISO-style currency code, account type and opening balance in minor units |
| `categories` | Income/expense category, optionally linked to a parent category |
| `tags` | Reusable labels |
| `transactions` | Income/expense records with amount in minor units and account/category foreign keys |
| `transaction_tags` | Many-to-many relationship between transactions and tags |
| `transfers` | Source and destination account, both currencies and both amounts |
| `exchange_rates` | Manually recorded dated currency pairs; rates are stored as decimal strings |

Monetary amounts are stored as integer minor units (e.g. cents for USD, two decimals for LKR). Currency scale defaults to two decimal places, with a list of zero- and three-decimal currencies in `backend/app.py`. Extend `CURRENCY_SCALE` for any currency that needs a nonstandard scale.

## Run manually

Backend, from the project root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
cd backend
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

In a second PowerShell window, from the project root:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## Run tests

From the project root after installing backend requirements:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\test_app.py -q
```

Tests cover account balance calculations, editing a transaction, cross-currency transfer accounting, invalid transfers, currency mismatch validation and CSV export.

## API endpoints

- `GET/POST /api/accounts`
- `GET/POST /api/categories`
- `GET/POST /api/tags`
- `GET/POST /api/transactions`
- `PUT/DELETE /api/transactions/{id}`
- `GET/POST /api/transfers`
- `GET/POST /api/exchange-rates`
- `GET /api/reports/summary`
- `GET /api/export/transactions.csv`
- `POST /api/backup`
- `GET /api/settings/storage`

## Important limitations / next improvements

This is an initial working foundation, not a full accounting system. It does not yet support scheduled/recurring transactions, bank imports, automatic live exchange-rate fetching, or consolidated reporting in a chosen base currency. Current reports deliberately show totals separately by currency. Transfers store both amounts but do not save a derived exchange rate against the transfer. Password protection is intended for single-user local use, not for a hostile multi-user server.

The database uses SQLite and is treated as single-user/local use. Before relying on it as the only record of important finances, maintain independent encrypted backups and test restoration.


## Recent improvements

- Income and expense forms include a time field (24-hour `HH:MM`). Existing records are migrated with a default time of `12:00` when the backend starts.
- Transfers also record a time.
- The transaction tag field fetches saved tags and offers matching suggestions while typing. Choose a suggestion to add it to the comma-separated tag list; new tags are still created automatically when a transaction is saved.
- Transaction tables show the date and time, and CSV export includes a `time` column.

After updating an existing installation, close the app and start it again. The database migration adds the new time columns without deleting existing records.

## Transfers and account balance history

Transfers are created from the third tab in **Add transaction**. Each transfer records source and destination accounts, debit and credit amounts, date, time, reason, and tags. Transfers appear alongside income and expenses in the Transactions list, where they can be edited or deleted. Account balances are calculated from the opening balance plus transactions and transfers, so changes are reflected after the list reloads.

Use the information icon on a record to view each account's balance immediately after that record in chronological order. The balance history uses each account's own currency; it does not combine currencies into a misleading total. Existing databases are migrated automatically to add transfer tag storage.

## Latest interface improvements

- New records default to the PC's current local date and time; both fields remain editable.
- Transactions table displays a stable human-readable record ID (`INC-000001`, `EXP-000001`, `TRF-000001`). The type prefix keeps IDs unique across income, expense, and transfer records.
- Transactions can be sorted by date/time, record ID, type, description, account, or amount; ascending and descending order are supported.
- Transactions can be grouped by type, month, category, or account. Use **Reset sorting/grouping** to return to date/time descending with no grouping.
- Tag text automatically switches between black and white based on the selected background color's relative luminance.

## Latest UI improvements

- The Transactions page now keeps search, sort/group controls and column headings visible while the records themselves scroll in an internal panel.
- The Categories & tags page keeps its category/tag forms visible while each managed list scrolls independently.
- Category counts show transactions assigned to that category; main-category counts include its subcategories.
- Tag counts include transactions and transfers that use the tag.


## Recent improvements
- The browser tab and app branding display **My Finance**, with a custom favicon.
- A transaction with no description displays its type only (not the same type twice).
- Accounts can be renamed and edited; currency is protected when an account already has records. Deleting an account with transactions/transfers is blocked so existing records cannot be orphaned.
- Deleting a category clears that category from existing transactions without deleting the transactions. When deleting a main category, its subcategories are promoted to main categories.
- Deleting a tag removes the tag from transactions and transfers without deleting those records.
- Category and tag forms use a compact two-column layout to leave more space for their saved lists.

## Password protection and encryption

On first launch, My Finance asks you to create a password (at least 10 characters). The SQLite database is held in memory while unlocked and saved to disk as a Fernet authenticated-encryption payload. A key is derived from the password using PBKDF2-HMAC-SHA256 (600,000 iterations); the password itself is not stored. Use **Settings** to change the password and **Lock app** in the sidebar to lock it immediately. The app prompts for the password again on the next load.

Encrypted database and backup files are stored under `%USERPROFILE%\\.local-finance-app\\`. Backups are encrypted too. Keep the password safe: if it is lost, the database and its backups cannot be decrypted. Existing plaintext databases are imported and encrypted when the password is first configured.

## Backup DB and Import DB

Open **Settings** and select **Backup DB** to open the Windows Save As dialog and choose where to save an encrypted `.mfbak` backup. The backup contains its own salt and encrypted database payload, but never the password, so it can be restored on another installation using the password that encrypted that backup.

Select **Import DB** to choose a `.mfbak` file. If the backup can be decrypted with the currently configured password, it imports without prompting. Otherwise, enter the password used when that backup was created. An incorrect password is rejected without replacing the current database. A successful import replaces the current records and re-encrypts them with your existing My Finance password; the imported backup password does not replace your current password. Keep a separate backup of the current database before importing, because import replaces the current data.


## Startup reliability and Windows desktop executable

The development launcher now waits for the local API and Vite interface to respond before opening the UI. The frontend retries transient local-network failures during startup, and the production frontend uses a same-origin `/api` URL so the packaged desktop window does not depend on the development server's port.

### Build a single-file Windows desktop app

The project includes `desktop.py`, `requirements-desktop.txt`, and `build-windows.bat`. On a Windows 10/11 PC, install Python 3.11+ and Node.js LTS, then double-click `build-windows.bat`. It builds the React frontend and packages the backend, frontend assets, desktop WebView, and icon into `dist\My Finance.exe`. The build needs an internet connection for dependencies.

The packaged executable opens a dedicated My Finance desktop window using Microsoft Edge WebView2, rather than a normal browser tab. It has no normal browser address bar or tabs, and the executable/icon use the My Finance branding. Windows usually has the WebView2 Runtime installed; if the app reports that the webview runtime is unavailable, install the Microsoft Edge WebView2 Runtime.

Only `dist\My Finance.exe` needs to be copied to the target PC for the app itself. User records and encryption metadata remain outside the executable in `%USERPROFILE%\.local-finance-app\`, so replacing the executable does not replace the database. Keep independent encrypted `.mfbak` backups.

The single-file Windows executable is built on Windows; this source archive does not contain a precompiled `.exe`.

## Pending payments

The sidebar's **Pending** section lets you track planned expenses before they are paid. Add a pending payment with an amount, currency, expense category, due date/time, description, and tags. Choose an account and select **Done** to create a normal expense transaction; the account currency must match the pending payment currency. The row then shows the generated expense record ID and a **Undo** action. Undo removes the linked transaction and returns the item to pending status. Editing a completed pending payment updates its linked transaction, and deleting it also removes that linked transaction.
