# My Finance

A personal finance tracker built to manage accounts, income, expenses, transfers and expected payments in one place. My Finance is designed around an individual user's workflow, with a React web interface, a FastAPI backend and a PostgreSQL database hosted through Supabase.

The project can be run locally in a browser, deployed as a web application, or packaged as a Windows desktop executable.

> **Current application version:** 1.15.0

## Contents

- [Features](#features)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Environment configuration](#environment-configuration)
- [Running locally](#running-locally)
- [Production deployment](#production-deployment)
- [Windows desktop build](#windows-desktop-build)
- [Testing and validation](#testing-and-validation)
- [Security and data handling](#security-and-data-handling)
- [Versioning and release notes](#versioning-and-release-notes)

## Features

- Date-time displays and date-time defaults use the `Asia/Colombo` timezone; stored event timestamps remain UTC.

### Accounts and balances
- Manage multiple accounts, each with its own name, account type and ISO currency.
- Set opening balances and arrange accounts in a preferred order.
- Calculate balances from opening balances, income, expenses and transfers.
- Hide or reveal individual account balances in the interface.
- Show an indicative LKR equivalent alongside foreign-currency balances and other read-only amounts.
- Keep investment accounts separate from the regular income/expense account selectors.

### Transactions and transfers
- Record and edit income and expense transactions.
- Transfer funds between accounts, including accounts using different currencies.
- Store transaction date and time, description, location, payment type, category and tags.
- Search, filter, sort and review transaction history.
- Export transaction records as CSV.

### Pending transactions
- Track expected income and upcoming expenses before they are recorded as completed transactions.
- Complete a pending item to create its corresponding transaction.
- Undo completion when a pending item was reconciled incorrectly.
- Edit, search and manage pending records.

### Categories and tags
- Organize categories using parent categories and subcategories.
- Configure category type and text colour.
- Create reusable tags and customize their colours.
- Search and sort categories and tags, with record counts to help manage them.

### Dashboard and reports
- Review account balances and financial activity.
- View income and expense summaries and charts, including a dashboard spending pie chart that groups subcategory expenses under their main categories.
- Use the responsive category legend, which wraps long labels to fit narrow mobile screens.
- Filter chart data by the available reporting controls, including date range, currency and account where applicable.
- Show indicative LKR equivalents in chart totals and tooltips when the selected reporting currency is foreign.

### Personalization and installation
- Switch between light and dark themes; the selection is saved on the device.
- Choose a preferred application font from a curated set of free monospaced typefaces, with font family and size preferences saved on the device.
- View the current application version and detailed release notes in the app.
- Editable amount fields retain their original currency; LKR equivalents are only shown in read-only displays.
- Install the web app as a standalone Progressive Web App (PWA) in supported browsers.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| UI and charts | Lucide React, Recharts |
| Authentication | Supabase Auth |
| Backend API | Python, FastAPI, Pydantic |
| Database access | SQLAlchemy |
| Database | PostgreSQL (Supabase-hosted in the deployed setup) |
| Desktop packaging | pywebview, PyInstaller |
| Hosting | Render (frontend and backend services) |

## Architecture

```text
Browser / Installed PWA
        |
        | React application
        | Supabase Auth session
        v
FastAPI backend (/api)
        |
        | Validates Supabase access token
        | Restricts access to the configured user ID
        v
PostgreSQL database (Supabase)
```

The frontend and backend are separate applications:

- The frontend is a Vite application in `frontend/`.
- The backend is a FastAPI application in `backend/app.py`.
- The frontend authenticates users with Supabase Auth and sends the access token to the backend.
- The backend validates the token and checks it against the configured allowed user ID before serving protected API routes.
- The backend connects to PostgreSQL. The deployed application does not silently fall back to an in-memory or local SQLite database.

## Repository structure

```text
.
├── backend/
│   ├── app.py                 # FastAPI application and API routes
│   ├── requirements.txt       # Backend dependencies
│   └── test_app.py            # Backend API tests
├── frontend/
│   ├── public/                # Static assets, PWA manifest and service worker
│   ├── src/
│   │   ├── App.tsx            # Main application and UI workflows
│   │   ├── main.tsx           # React entry point and service-worker registration
│   │   ├── style.css          # Application and theme styles
│   │   ├── supabase.ts        # Supabase Auth client
│   │   └── version.ts         # Application version and in-app release notes
│   ├── package.json
│   └── vite.config.ts
├── assets/                    # Windows application icon
├── desktop.py                 # pywebview desktop entry point
├── start-windows.bat          # Local Windows development launcher
├── build-windows.bat          # Windows executable build script
└── requirements-desktop.txt   # Desktop packaging dependencies
```

## Getting started

### Prerequisites

Install the following tools:

- Python 3.11 or newer.
- Node.js LTS with npm.
- Access to a PostgreSQL database.
- A Supabase project for authentication and the deployed database setup.

### 1. Clone the repository

```bash
git clone https://github.com/codex-dev/my-finance-web-app.git
cd my-finance-web-app
```

Select the branch you intend to work with. The active development branch for the current feature work is `cloud_migration` or its associated feature branch.

### 2. Configure the backend

Create `backend/.env`:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE
SUPABASE_URL=https://YOUR_PROJECT.supabase.co
ALLOWED_USER_ID=YOUR_SUPABASE_AUTH_USER_UUID
CORS_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
# Optional: set only when your Supabase JWTs use the HS256 signing secret.
SUPABASE_JWT_SECRET=
```

Use the PostgreSQL connection string supplied by your database provider. The backend normalizes the standard `postgresql://` URL to the psycopg SQLAlchemy driver and requires SSL for its database connection.

The database schema must be provisioned before the application is used. The backend intentionally does not create or modify the production database schema automatically at startup.

### 3. Configure the frontend

Create `frontend/.env.local`:

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_SUPABASE_PUBLISHABLE_OR_ANON_KEY
VITE_API_URL=http://127.0.0.1:8000
```

Use the Supabase publishable (or legacy anon) key intended for client-side use. Never put a Supabase service-role key or database password in frontend environment variables.

When `VITE_API_URL` is set, the frontend appends `/api` to that base URL. If it is omitted during Vite development, the frontend defaults to `http://127.0.0.1:8000/api`.

### 4. Install dependencies

Backend:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

Frontend:

```bash
cd frontend
npm install
cd ..
```

## Running locally

Start the backend from the repository root:

```bash
# Windows
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000

# macOS / Linux (with the virtual environment activated)
uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second terminal, start the frontend:

```bash
cd frontend
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173).

The backend health endpoint is available at [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health). It checks both API availability and database connectivity.

On Windows, `start-windows.bat` can install missing local dependencies, start the backend and frontend development servers, wait for the health checks and open the app in the browser.

## Production deployment

The deployed setup uses separate Render services:

1. **Backend web service**
   - Root directory: repository root.
   - Runtime: Python.
   - Install dependencies from `backend/requirements.txt`.
   - Start the FastAPI application from the `backend` directory, for example: `uvicorn app:app --host 0.0.0.0 --port $PORT`.
   - Configure the backend environment variables listed below.

2. **Frontend static site**
   - Root directory: `frontend`.
   - Build command: `npm install && npm run build`.
   - Publish directory: `dist`.
   - Configure the frontend environment variables listed below.

Backend environment variables:

- `DATABASE_URL`: PostgreSQL connection URL.
- `SUPABASE_URL`: Supabase project URL.
- `ALLOWED_USER_ID`: Supabase Auth UUID allowed to use this personal finance API.
- `CORS_ORIGINS`: comma-separated list of allowed frontend origins, including the deployed Render frontend URL.
- `SUPABASE_JWT_SECRET`: optional HS256 signing secret when applicable; otherwise the backend uses Supabase's JWKS endpoint to validate supported asymmetric signing keys.

Frontend environment variables:

- `VITE_SUPABASE_URL`: Supabase project URL.
- `VITE_SUPABASE_PUBLISHABLE_KEY`: client-side Supabase publishable/anon key.
- `VITE_API_URL`: backend base URL, without the trailing `/api` path. The frontend adds `/api` automatically.

After changing frontend environment variables on Render, trigger a new frontend build so Vite can embed the values into the generated assets.

## Windows desktop build

The repository includes a pywebview-based desktop wrapper and a PyInstaller build script.

Prerequisites:

- Windows.
- Python 3.11 or newer.
- Node.js LTS and npm.
- Microsoft Edge WebView2 Runtime.
- The application icon at `assets/my-finance.ico`.

Run:

```bat
build-windows.bat
```

The script installs desktop build dependencies, installs frontend packages, runs the frontend production build and packages the application. The executable is created at:

```text
dist\My Finance.exe
```

The desktop wrapper starts the FastAPI service locally and displays the compiled React frontend in a native application window. The backend still needs valid database and Supabase configuration at runtime; the desktop wrapper does not turn the app into an offline-only local database application.

## Testing and validation

Backend tests use an isolated in-memory SQLite database through SQLAlchemy test fixtures; this is for automated tests only and is not the application's deployed database.

Run the backend tests:

```bash
cd backend
python -m pip install -r requirements.txt
pytest -q
```

Build and type-check the frontend:

```bash
cd frontend
npm install
npm run build
```

Before deploying, verify at least:

- Sign-in, session restoration and sign-out.
- Account creation, editing, ordering and balance calculations.
- Income, expense and transfer creation/edit/delete.
- Pending item completion and undo.
- Category/subcategory and tag management.
- CSV export and dashboard/report views.
- Light/dark themes, font preference and release notes.
- PWA installation and standalone launch in a supported browser.

## Security and data handling

- Protected backend API routes require a valid Supabase access token.
- The backend checks the token's subject against `ALLOWED_USER_ID`, restricting access to the configured user.
- Keep database credentials, JWT secrets and any privileged Supabase keys out of source control and frontend build variables.
- The frontend should use only the Supabase publishable/anon key.
- The PWA service worker is intended to cache the application shell and static frontend assets only. It must not cache authenticated API responses or private financial records.
- An installed PWA still requires network connectivity to retrieve and update cloud financial data; static asset caching is not a full offline finance-data mode.

## Versioning and release notes

My Finance follows semantic versioning:

- **MAJOR**: incompatible changes to the application or its data/API contract.
- **MINOR**: backward-compatible features and meaningful product improvements.
- **PATCH**: backward-compatible bug fixes and small refinements.

The current application version is maintained in both:

- `frontend/package.json` — package/build version.
- `frontend/src/version.ts` — version shown in the UI and the release history displayed in Settings.

When preparing a release, update both version values and add the release notes to the top of `RELEASE_NOTES` in descending version order. Keep the release notes specific and user-facing.

### Recent release history

**1.15.0 — Multi-device security and performance improvements (PRs #58, #59)**
- Added Supabase Realtime security notifications for prompt cross-session invalidation after password changes, PIN resets and PIN lockouts; successful PIN updates preserve the current session while invalidating other sessions.
- Added session verification when the app resumes or connectivity returns, with a five-minute fallback check while the app is visible.
- Added a random browser-installation identifier to authenticated API requests. It identifies a browser installation and is not a hardware fingerprint.
- Reduced unnecessary data reloads by updating transaction and chart caches directly after supported record mutations.
- Fixed Total Wealth over time transfer history so saved transfers are included in the source and destination account balance calculations.

**1.14.0 — Wealth history, settings refinements and local timezone**
- TWOT now follows the selected date range, carrying earlier balances forward to the start date and plotting subsequent saved records within that range.
- Refined Settings search and PIN/password controls, dialog sizing and hidden-balance presentation in transaction history.
- Standardized displayed timestamps and date-time defaults to Sri Lanka time (`Asia/Colombo`); timestamp storage remains UTC.


**1.11.1 — Transaction form fixes and mobile layout refinements (PRs #40–#47)**
- Added insufficient-balance feedback for expense amounts and transfer debits, including edit-aware validation.
- Limited amount entry to two decimal places and corrected dark-mode currency symbol surfaces.
- Refined mobile date/time controls in transaction and pending transaction forms, preserving equal widths, visible borders, centered values and spacing.
- Standardized affected form labels and removed the pending-tags helper text.

**1.11.0 — Dashboard Total Wealth and transaction workflow improvements (PRs #38, #39)**
- Added a Total Wealth dashboard tile showing all account balances in LKR, rounded to two decimal places, with visibility controlled from Accounts.
- Hid account balances in transfer selectors and improved mobile transaction/pending form layouts and amount formatting.

**1.10.1 — Dashboard category chart refinements (PRs #36, #37)**
- Aggregated subcategory expenses under parent categories in the dashboard spending chart.
- Improved the responsive category legend for narrow portrait screens.

**1.10.0 — LKR equivalents and exchange rates (PR #7)**
- Added indicative LKR equivalents to read-only foreign-currency amounts and daily exchange rates with local caching and offline fallback.
- Kept editable amount fields in their original currency.

**1.9.0 — Chart category grouping and typography refinements (PR #6)**
- Grouped subcategory expenses under parent categories in the Expenses by category chart and moved its index to a wrapping legend.
- Improved font scaling and installed-font discovery.

**1.8.0 — Sidebar branding and typography controls (PR #5)**
- Refined sidebar version/release-note placement and added installed-font selection, font-size controls and persistent typography preferences.

**1.7.0 — Settings search, layout and typography (PRs #3, #4)**
- Added searchable Settings, responsive preference cards and curated monospaced font options.
- Corrected transaction-table category label contrast in dark mode.

**1.6.5 — Dashboard category chart and mobile layout**
- The dashboard spending pie chart now combines subcategory expenses under their main parent categories before displaying the top eight categories.
- The category legend uses a responsive two-column layout and wraps long labels to stay within the chart panel on narrow portrait screens.


---

My Finance is a personal project. Configuration, deployment and feature choices are intentionally kept straightforward for a single-user workflow.
