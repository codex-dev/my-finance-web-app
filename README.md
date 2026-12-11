# My Finance

A personal finance tracker built to manage accounts, income, expenses, transfers and expected payments in one place. My Finance is designed around an individual user's workflow, with a React web interface, a FastAPI backend and a PostgreSQL database hosted through Supabase.

The project can be run locally in a browser, deployed as a web application, or packaged as a Windows desktop executable.

> **Current application version:** 1.19.5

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
- Reconstruct Total Wealth over time from financial event dates, applying both debit and credit legs of account transfers.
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
- Production Vite builds explicitly disable source-map generation, so original TypeScript source files and `.map` files are not emitted into the public frontend build. If source-level production debugging is needed later, introduce a private source-map storage/upload workflow before enabling source maps.
- The frontend should use only the Supabase publishable/anon key.
- The PWA service worker is intended to cache the application shell and static frontend assets only. It must not cache authenticated API responses or private financial records.
- An installed PWA still requires network connectivity to retrieve and update cloud financial data; static asset caching is not a full offline finance-data mode.

## Versioning and release notes

My Finance follows semantic versioning:

- **MAJOR**: incompatible changes to the application or its data/API contract.
- **MINOR**: backward-compatible features and meaningful product improvements.
- **PATCH**: backward-compatible bug fixes and small refinements.

The current application version is maintained in both:

- `frontend/package.json` and `frontend/package-lock.json` — synchronized package/build version metadata.
- `frontend/src/version.ts` — version shown in the UI and the release history displayed in Settings.

When preparing a release, update both version values and add the release notes to the top of `RELEASE_NOTES` in descending version order. Keep the release notes specific and user-facing.

### Recent release history

**1.19.5 — Add keyboard Backspace support for Accounts PIN (PR #91)**
- Allow the physical keyboard's Backspace key to remove the last entered PIN digit, matching the on-screen backspace key and its feedback.
- Synchronize the version displayed in the application with the current package and release version.

**1.19.4 — Support physical keyboard numpad for Accounts PIN (PR #90)**
- Allow digits typed on a PC keyboard's numeric keypad to enter the locked Accounts PIN, matching the on-screen number pad and retaining the four-digit limit.

**1.19.3 — Disable production source-map generation (PR #89)**
- Explicitly disabled Vite production source-map generation so original TypeScript sources and source maps are not emitted into the public frontend build.

**1.19.2 — Remove dashboard illustration and move income/expense totals to the top (PR #88)**
- Removed the dashboard illustration and all associated animation effects.
- Moved the Income recorded and Expenses recorded tiles to the top of the Dashboard.


**1.19.1 — Restore the original text-free dashboard illustration (PR #87)**
- Removed the finance wireframe-ledger animation and restored the original finance-flow illustration from before the globe redesign.
- Removed the illustration caption so the dashboard graphic appears without text.
- Retained the compact, equal-width Income recorded and Expenses recorded tiles.


**1.19.0 — Finance-focused wireframe dashboard animation (PR #86)**
- Replaced the generic rotating globe with a finance-focused wireframe ledger connected to account nodes, with animated incoming and outgoing money flows.
- Kept the animation transparent, theme-aware and responsive, with high-resolution rendering, viewport-aware pausing and reduced-motion support.
- Made the Income recorded and Expenses recorded tiles equal-width and compact, keeping them left-aligned instead of stretching across the dashboard.


**1.18.9 — Fix release notes TypeScript syntax (PR #85)**
- Added the missing comma between dashboard release-note entries so the frontend TypeScript build can parse the release history.


**1.18.8 — Restore original dashboard metric tile layout (PR #84)**
- Moved the Income recorded and Expenses recorded tiles back into a horizontal row beneath the centered dashboard globe, matching the pre-animation dashboard arrangement.
- Restored the original two-column metric card presentation while retaining the existing narrow-screen single-column behavior.
- Applied one consistent blue hue throughout the globe animation, including its wireframes, coastlines, orbital rings, markers and glow; visual hierarchy uses opacity rather than additional blue shades.


**1.18.7 — Restore original globe styling and improve rendering resolution (PR #83)**
- Restored the original blue palette and fine wireframe stroke weights; no artificial thickening or light-blue colour shift.
- Raised the canvas backing resolution to at least 720 × 720 pixels at the existing 350px display size and increased geographic path sampling for smoother coastlines and graticule curves.


**1.18.6 — Dashboard globe border, sharpness and contrast fix (PR #82)**
- Removed the remaining rectangular frame around the dashboard animation.
- Increased coastline, graticule, orbital and marker stroke weights and canvas pixel density to make the wireframes visibly sharper.
- Strengthened the blue palette for light mode and brightened the palette for dark mode.

**1.18.5 — Dashboard globe sizing, theme and responsive layout (PR #81)**
- Increased the transparent dashboard globe to 350px square and removed its circular circumference outline.
- Tuned coastline, graticule, orbital and marker colours for clear visibility in both light and dark themes.
- Placed the income and expense metric cards in a left-aligned vertical column beside the globe on desktop and mobile landscape; centred the globe above the metric cards on mobile portrait.

**1.18.4 — Reference-style transparent dashboard globe (PR #80)**
- Recreated the supplied Canvas animation with fine front/back coastline and graticule strokes, a subtle globe outline, dotted and segmented orbital rings, perimeter ticks and a pulsing home point, using the bundled Natural Earth geography.
- Removed the filled ocean/land treatment and network routes/nodes, changed the animation to blue, fixed its size at 260px square in portrait and landscape, and increased rotation speed by 25% while removing the artificial frame-rate cap.

**1.18.3 — Dashboard globe GeoJSON TypeScript fix (PR #79)**
- Replaced the unsupported D3 named type import with the standard GeoJSON `FeatureCollection` type for the bundled land data; the globe's rendering and animation are unchanged.

**1.18.2 — Reference-matched dashboard globe rotation (PR #78)**
- Matched the supplied globe reference's elapsed-time rotation speed, giving the globe one complete revolution in approximately 79 seconds instead of using frame-dependent increments.
- Paused canvas and orbital animation while the globe is outside the viewport, resumed at the correct orientation, and retained resize handling and reduced-motion support.

**1.18.1 — True 3D geographic dashboard globe (PRs #76, #77)** 
- Rebuilt the dashboard visual with a genuine orthographic spherical projection and bundled Natural Earth 1:50m land polygons, producing recognisable continent and island coastlines surrounded by a dark ocean. The bundled public-domain land dataset is from Natural Earth.
- Projected the animated network routes and pulsing nodes onto the rotating globe so far-side details are naturally hidden; retained responsive sizing and reduced-motion support.

**1.18.0 — Blue global network dashboard animation (PR #75)**
- Replaced the previous dashboard illustration with a blue wireframe globe featuring a slow continuous rotation, rotating orbital details, multiple pulsing network points and animated dashed communication paths.
- Kept the dashboard hero text-free; the decorative SVG/CSS animation does not request location access or make network calls and respects reduced-motion preferences.

**1.17.3 — Color picker coordination and dashboard cleanup (PR #74)**
- Coordinated the Categories and Tags color pickers so only one can be open at a time, and close any open picker when switching tabs.
- Removed the dashboard hero heading and supporting copy while retaining and centring the illustration.

**1.17.2 — Fix TypeScript template literal syntax in color picker (PR #73)**
- Corrected escaped template literal delimiters and interpolation markers in the Categories color picker so the frontend TypeScript/JSX source parses correctly.

**1.17.1 — Color picker placement and viewport sizing fix (PR #72)**
- Updated color picker placement to prefer left/right positioning when the full popup fits, including mobile landscape and portrait edge placements.
- Use above/below placement only when the full popup fits; otherwise centre it in the visible viewport and constrain scrolling to the available viewport height.

**1.17.0 — Responsive color picker and animated dashboard overview (PR #71)**
- Reworked Categories color picker placement to keep the popup within the visible viewport and usable across portrait, landscape and desktop layouts.
- Added viewport, orientation, scrolling and element-size repositioning so the popup adapts when available screen space changes.
- Introduced the original animated financial-flow visual in the Dashboard hero, with a reduced-motion accessibility fallback.

**1.16.0 — Record selection, Accounts lock reliability and UI refinements (PRs #66, #67)**
- Preserved multi-record selections across searches, filters, sorting and pagination, allowing a selection checklist to be built incrementally.
- Added a selected-records-only view that shows the entire selection together without pagination, supports individual deselection and exits cleanly through Clear Selection.
- Clarified that the select-all checkbox applies to currently visible records.
- Fixed the Accounts auto-lock countdown to recalculate from its absolute expiry time when the app resumes from the background or regains focus.
- Kept the Tags color picker within the mobile viewport and ensured confirmation dialogs remain above it.
- Placed transaction locations below descriptions in Dashboard Recent Transactions, matching the Transactions list.

**1.15.1 — TWOT transfer accuracy and notification refinements (PRs #62, #63)**
- Fixed Total Wealth over time history reconstruction so transfers debit the source account and credit the destination account using the financial event date and time. Transfer records are no longer excluded because they lack `created_at`.
- Improved chart balance replay with integer currency minor units and support for backend event-time values in `HH:mm`, `HH:mm:ss` and fractional-second formats.
- Standardized Accounts PIN and auto-lock success/error feedback as accessible top-of-screen toast notifications with automatic dismissal.

**1.15.0 — Multi-device security and performance improvements (PRs #58–#61)**
- Added Supabase Realtime security notifications for prompt cross-session invalidation after password changes, PIN resets and PIN lockouts; successful PIN updates preserve the current session while invalidating other sessions.
- Added session verification on app resume and network reconnection, with a five-minute fallback check while the app is visible.
- Added a random browser-installation identifier to authenticated API requests; it identifies a browser installation and is not a hardware fingerprint.
- Improved transaction and transfer cache updates after create, edit, duplicate and delete actions, reducing unnecessary dataset reloads.
- Improved PIN recovery request handling and session-verification error feedback.

**1.14.0 — Wealth history, settings refinements and local timezone**
- Made the Total Wealth over time chart respect the selected date range, carrying opening and earlier balances forward to the range start and plotting financial events that occurred within the selected range.
- Refined Settings search and PIN/password controls, dialog sizing and hidden-balance presentation in transaction history.
- Standardized displayed timestamps and date-time defaults to Sri Lanka time (`Asia/Colombo`); timestamp storage remains UTC.

**1.13.0 — Shared PIN security and multi-device session protection**
- Moved the Accounts PIN to the authenticated backend, storing salted scrypt hashes and sharing failed-attempt enforcement across devices.
- Added account-wide session revocation after repeated incorrect PIN attempts, PIN resets and PIN changes, with mandatory PIN recovery where required.

**1.12.0 — Account privacy and PIN protection**
- Added the four-digit Accounts PIN lock, configurable auto-lock duration, countdown and manual lock controls.
- Added account-balance visibility controls and excluded hidden account balances from relevant chart and transaction presentations.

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
