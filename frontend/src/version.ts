export const APP_VERSION = '1.6.5';

// Keep this list in descending version order so the in-app release notes
// always present the newest release first.
export const RELEASE_NOTES = [
  { version: '1.6.5', title: 'Dashboard category chart and mobile layout', changes: [
    "Updated the dashboard spending pie chart to combine subcategory expenses under their main parent categories before ranking the top eight categories.",
    "Improved the category legend for narrow portrait mobile screens with a responsive two-column layout and wrapping labels that stay within the chart panel."
  ]},
  { version: '1.6.4', title: 'LKR equivalents and typography preferences', changes: [
    "Added supplementary LKR equivalents beside foreign-currency amounts in read-only views, including accounts, transactions, pending records, selection summaries and chart values.",
    "Kept all editable amount fields in their original account or transaction currency.",
    "Added daily LKR-based exchange rates with local caching, offline fallback and provider attribution. Converted values are indicative and use the latest available daily rates.",
    "Replaced local font discovery with a curated set of free monospaced fonts: JetBrains Mono, Fira Code, Source Code Pro, IBM Plex Mono, Roboto Mono and Ubuntu Mono.",
    "Corrected font scaling so inherited text is scaled consistently while preserving the selected size across dynamically rendered elements.",
    "Persisted font family and font size preferences with validated defaults."
  ]},
  { version: '1.6.3', title: 'Chart category grouping and typography refinements', changes: [
    "Updated font-size scaling so existing and dynamically rendered interface text elements respond to the selected size instead of relying only on inherited body text.",
    "Changed the Expenses by category pie chart to aggregate subcategory transactions into their main parent categories.",
    "Moved the expense chart category index into a dedicated wrapping legend below the pie chart, keeping labels inside the chart card boundaries.",
    "Removed the unreliable canvas-width test that incorrectly excluded some installed monospaced font families from the local font selector.",
    "The installed-font selector now lists all font families returned by the browser's local font permission, including monospaced choices."
  ]},

  { version: '1.6.2', title: 'Sidebar branding and typography controls', changes: [
    "Moved the current application version beneath the My Finance name in the sidebar and removed the duplicate version display from the bottom of the sidebar.",
    "Removed the Release notes button from the top-right of the Settings heading; release history remains accessible through the Application settings card.",
    "Replaced the fixed list of hosted monospaced fonts with discovery of font families installed locally on the user's PC, subject to browser permission and support.",
    "Added a font-size slider with a displayed pixel value and a practical 12–20px range.",
    "Persisted the selected installed font and font-size preference locally on the device."
  ]},

  { version: '1.6.1', title: 'Settings layout and typography improvements', changes: [
    "Added a searchable Settings interface so preferences can be found by name or related keywords.",
    "Reorganized Settings into a responsive three-column grid of separate preference cards, with fewer columns on smaller screens.",
    "Replaced the previous proportional and serif font choices with popular monospaced typefaces: JetBrains Mono, Fira Code, Source Code Pro, IBM Plex Mono, Roboto Mono and Ubuntu Mono, while retaining the system default.",
    "Added hosted font resources with local monospace fallbacks so selected typefaces can render even when a font is not installed on the device.",
    "Corrected transaction-table category and subcategory label contrast in dark mode independently of category colours configured for light mode."
  ]},

  { version: '1.6.0', title: 'Preferences, versioning and accessibility refinements', changes: [
    "Introduced semantic application versioning using the MAJOR.MINOR.PATCH format and synchronized the frontend package version.",
    "Added a Release notes action in Settings that opens a scrollable, version-grouped history, ordered from newest to oldest.",
    "Added a current-version indicator at the bottom of the sidebar so the running application version is easy to identify.",
    "Added a device-local font preference with System default, Segoe UI, Arial, Verdana, Trebuchet MS and Georgia choices; the selected typeface is applied across the application.",
    "Improved category and subcategory label contrast in dark mode, and unified search-bar surfaces so the input area no longer appears as a darker inset rectangle."
  ]},
  { version: '1.5.0', title: 'Installable app and appearance', changes: [
    "Introduced an installable Progressive Web App configuration with a web app manifest, application name, wallet branding and standalone display mode for desktop installation.",
    "Added a persistent light/dark theme switch in the application header, with the selection retained between sessions.",
    "Expanded dark-theme styling across the navigation, application surfaces, cards, typography, buttons, icon controls, forms, dropdowns and modal dialogs.",
    "Updated table headers, row separators, hover states, notifications, category/tag management components and chart labels/tooltips for dark-mode readability.",
    "Added production service-worker registration and conservative caching for the application shell and static frontend assets; financial API responses and cross-origin requests are excluded."
  ]},
  { version: '1.4.0', title: 'Record selection and account visibility', changes: [
    "Added multi-record selection to Transactions and Pending Transactions, including a select-all control for the currently loaded records.",
    "Added selected-record counts and signed totals grouped by currency, with income shown as positive and expenses as negative values.",
    "Added a Show only selected records filter and a Clear Selection action while keeping selections across search and filter changes.",
    "Added per-account balance visibility controls and persisted each account's visibility preference locally; hidden accounts are excluded from the relevant dashboard balance presentation.",
    "Refined transaction table columns and record presentation, and moved CSV export alongside the transaction creation action."
  ]},
  { version: '1.3.0', title: 'Transaction and pending-payment workflows', changes: [
    "Expanded transaction management to support income, expenses and account-to-account transfers as distinct record types.",
    "Added transaction date and time, description, location, payment type, account, category and tag details to the transaction workflow.",
    "Added Pending Transactions for expected income and expenses, with completion and undo actions to reconcile pending items with actual transactions.",
    "Improved transaction and pending-record search, filtering, sorting, grouped presentation and editing workflows.",
    "Refined account balance calculations so income, expenses and transfers are reflected in the appropriate account and currency."
  ]},
  { version: '1.2.0', title: 'Categories, subcategories and tags', changes: [
    "Introduced hierarchical categories with parent categories and subcategories, including category type selection for income, expenses or both.",
    "Added configurable category text colours and carried category names and colour metadata into transaction records.",
    "Added tag management with customizable background colours and reusable tags across transactions and transfers.",
    "Improved category and tag editors with search, sorting, record counts and clearer create/edit interactions.",
    "Refined category selection in transaction forms, including parent/subcategory presentation and more predictable clearing and selection behaviour."
  ]},
  { version: '1.1.0', title: 'Accounts and multi-currency foundations', changes: [
    "Expanded account management to support multiple financial accounts, each with its own currency and account type.",
    "Added opening balances and calculated account balances from the opening balance, recorded income, expenses and transfers.",
    "Added multi-currency transaction handling, with amounts validated against the currency configured for the selected account.",
    "Added account ordering and account-aware selection in transaction workflows, while keeping investment accounts out of ordinary income/expense account choices.",
    "Improved account editing and deletion safeguards to protect accounts that are still referenced by financial records."
  ]},
  { version: '1.0.0', title: 'Initial release', changes: [
    "Established the My Finance application as a personal finance tracker focused on an individual's own financial records.",
    "Added authenticated sign-in using Supabase Auth and session restoration when the application is reopened.",
    "Introduced the core account, category and transaction data model with persistent PostgreSQL storage through the backend API.",
    "Added the foundational income and expense recording workflow, including dates, amounts, currencies, accounts and descriptions.",
    "Introduced the initial dashboard and account-balance presentation to provide a consolidated view of recorded finances."
  ]}
] as const;
