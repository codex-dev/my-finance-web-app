export const APP_VERSION = '1.19.5';

// Keep this list in descending version order so the in-app release notes
// always present the newest release first.
export const RELEASE_NOTES = [
  { version: '1.19.5', title: 'Add keyboard Backspace support for Accounts PIN (PR #91)', changes: [
    "Allow the physical keyboard's Backspace key to remove the last entered PIN digit, matching the on-screen backspace key and its feedback.",
    "Synchronize the version displayed in the application with the current package and release version."
  ]},

  { version: '1.19.4', title: 'Support physical keyboard numpad for Accounts PIN (PR #90)', changes: [
    "Allow digits typed on a PC keyboard's numeric keypad to enter the locked Accounts PIN, matching the on-screen number pad and retaining the four-digit limit."
  ]},

  { version: '1.19.3', title: 'Disable production source-map generation (PR #89)', changes: [
    "Explicitly disabled Vite production source-map generation so original TypeScript sources and source maps are not emitted into the public frontend build."
  ]},

  { version: '1.19.2', title: 'Remove dashboard illustration and move income/expense totals to the top (PR #88)', changes: [
    "Removed the dashboard illustration and all associated animation effects.",
    "Moved the Income recorded and Expenses recorded tiles to the top of the Dashboard."
  ]},

  { version: '1.19.1', title: 'Restore the original text-free dashboard illustration (PR #87)', changes: [
    "Removed the finance wireframe-ledger animation and restored the original finance-flow illustration from before the globe redesign.",
    "Removed the illustration caption so the dashboard graphic appears without text.",
    "Retained the compact, equal-width Income recorded and Expenses recorded tiles."
  ]},

  { version: '1.19.0', title: 'Finance-focused wireframe dashboard animation (PR #86)', changes: [
    "Replaced the generic rotating globe with a finance-focused wireframe ledger connected to account nodes, with animated incoming and outgoing money flows.",
    "Kept the animation transparent, theme-aware and responsive, with high-resolution rendering, viewport-aware pausing and reduced-motion support.",
    "Made the Income recorded and Expenses recorded tiles equal-width and compact, keeping them left-aligned instead of stretching across the dashboard."
  ]},

  { version: '1.18.9', title: 'Fix release notes TypeScript syntax (PR #85)', changes: [
    "Added the missing comma between dashboard release-note entries so the frontend TypeScript build can parse the release history."
  ]},

  { version: '1.18.8', title: 'Restore original dashboard metric tile layout (PR #84)', changes: [
    "Moved the Income recorded and Expenses recorded tiles back into a horizontal row beneath the centered dashboard globe, matching the pre-animation dashboard arrangement.",
    "Restored the original two-column metric card presentation while retaining the existing narrow-screen single-column behavior.",
    "Unified the entire globe animation under one blue hue per theme, including wireframes, coastlines, orbital rings, perimeter markers and the pulsing point; depth and hierarchy now come only from opacity."
  ]},

  { version: '1.18.7', title: 'Restore original globe styling and improve rendering resolution (PR #83)', changes: [
    "Restored the original blue palette and fine wireframe stroke weights; no artificial thickening or light-blue colour shift.",
    "Raised the canvas backing resolution to at least 720 × 720 pixels at the existing 350px display size, and increased geographic path sampling for smoother coastlines and graticule curves."
  ]},

  { version: '1.18.6', title: 'Dashboard globe border, sharpness and contrast fix (PR #82)', changes: [
    "Removed the remaining rectangular frame around the dashboard animation and strengthened the globe wireframes, coastline strokes and orbital details for a crisper appearance.",
    "Improved light-mode blue contrast and increased canvas pixel density on high-resolution displays while retaining a bright, distinct dark-mode palette."
  ]},

  { version: '1.18.5', title: 'Dashboard globe sizing, theme and responsive layout (PR #81)', changes: [
    "Increased the transparent dashboard globe to 350px square, removed its circular circumference outline, and tuned coastline, graticule, orbital and marker colours for contrast in both light and dark themes.",
    "Placed the income and expense metric cards in a left-aligned vertical column beside the globe on desktop and mobile landscape; centred the globe above the metric cards on mobile portrait."
  ]},

  { version: '1.18.4', title: 'Match the supplied transparent dashboard globe animation (PR #80)', changes: [
    "Recreated the uploaded Canvas animation: fine front/back coastline and graticule strokes, a subtle globe outline, dotted and segmented orbital rings, perimeter ticks and a pulsing home point, using the existing bundled Natural Earth geography.",
    "Removed the filled ocean/land treatment and network routes/nodes, changed the animation to a blue palette, reduced it to a fixed 260px square in portrait and landscape, and increased rotation speed by 25% while rendering on every animation frame."
  ]},

  { version: '1.18.3', title: 'Fix dashboard globe GeoJSON TypeScript typing (PR #79)', changes: [
    "Use the standard GeoJSON FeatureCollection type for the bundled land dataset, avoiding an unavailable named type export from d3-geo without changing globe rendering."
  ]},

  { version: '1.18.2', title: 'Reference-matched dashboard globe rotation (PR #78)', changes: [
    "Matched the supplied globe reference's elapsed-time rotation speed (approximately one full revolution every 79 seconds), replacing frame-dependent rotation increments.",
    "Paused canvas and orbital animations while the globe is outside the viewport, resumed at the correct orientation, and retained resize handling and reduced-motion support."
  ]},

  { version: '1.18.1', title: 'Rebuild dashboard globe with true spherical geography (PRs #76, #77)', changes: [
    "Rebuilt the dashboard visual as a true orthographic globe using Natural Earth 1:50m land polygons, with detailed continent and major-island silhouettes, visible ocean and glowing coastlines.",
    "Projected animated network routes and pulsing nodes onto the sphere so far-side geography and connections are naturally clipped; retained responsive sizing and reduced-motion support."
  ]},

  { version: '1.18.0', title: 'Blue global network dashboard animation (PR #75)', changes: [
    "Replaced the previous dashboard illustration with a blue wireframe globe, rotating orbital details, pulsing network points and animated dashed communication paths.",
    "Kept the dashboard hero text-free and made the animation responsive with a reduced-motion fallback."
  ]},

  { version: '1.17.3', title: 'Color picker coordination and dashboard cleanup (PR #74)', changes: [
    "Ensure only one Categories & Tags color picker can be open at a time, and close it when switching between the tabs.",
    "Remove the dashboard hero heading and supporting copy while keeping the illustration centred."
  ]},

  { version: '1.17.2', title: 'Fix TypeScript template literal syntax in color picker (PR #73)', changes: [
    "Corrected escaped template literal delimiters and interpolation markers in the Categories color picker so the frontend TypeScript/JSX source parses correctly."
  ]},

  { version: '1.17.1', title: 'Color picker placement and viewport sizing fix (PR #72)', changes: [
    "Fixed color picker placement to prefer left/right positioning when the full popup fits, including mobile landscape and portrait edge placements.",
    "Use above/below placement only when the full popup fits; otherwise centre it in the visible viewport and constrain scrolling to the actual viewport height instead of compressing it to the small space beside the trigger."
  ]},

  { version: '1.17.0', title: 'Responsive color picker and animated dashboard overview (PR #71)', changes: [
    "Reworked the Categories color picker placement to keep the popup within the visible viewport, separated from its trigger, and usable across portrait, landscape and desktop layouts.",
    "Added viewport, orientation, scrolling and element-size repositioning so the color picker adapts when available screen space changes; constrained popup content scrolls internally.",
    "Introduced a responsive animated financial-flow visual in the Dashboard hero, with a reduced-motion accessibility fallback."
  ]},

  { version: '1.16.0', title: 'Record selection, Accounts lock reliability and UI refinements (PRs #66, #67)', changes: [
    "Preserved multi-record selections across searches, filters, sorting and pagination so a checklist can be built without losing previously selected records.",
    "Added a selected-records-only view that displays the complete selection together without pagination, with individual deselection and a Clear Selection action.",
    "Clarified that the select-all checkbox applies to the currently visible records.",
    "Fixed the Accounts auto-lock countdown so it uses an absolute expiry time and recalculates correctly when the app returns from the background or regains focus.",
    "Kept the Tags color picker within the mobile viewport and ensured confirmation dialogs remain above it.",
    "Placed transaction locations below descriptions in Dashboard Recent Transactions, matching the Transactions list."
  ]},

  { version: '1.15.1', title: 'TWOT transfer accuracy and notification refinements (PRs #62, #63)', changes: [
    "Fixed Total Wealth over time history reconstruction so transfers debit the source account and credit the destination account using the financial event date and time; transfer records are no longer discarded because they lack created_at.",
    "Improved chart balance replay with integer currency minor units and support for backend event-time values in HH:mm, HH:mm:ss and fractional-second formats.",
    "Standardized Accounts PIN and auto-lock success and error feedback as accessible top-of-screen toast notifications, with automatic dismissal.",
    "Retained quiet session validation on app resume and network reconnection, and clarified PIN recovery and password-update feedback."
  ]},
  { version: '1.15.0', title: 'Multi-device security and performance improvements (PRs #58, #59)', changes: [
    "Added Supabase Realtime security notifications so sessions are promptly signed out when account-wide security actions revoke them; PIN updates preserve the current session while invalidating other sessions.",
    "Added session validation on app resume and network reconnection, with a five-minute visible-app fallback check and protection against overlapping validation requests.",
    "Added a random browser-installation identifier to authenticated requests so active sessions can be associated with a browser installation without hardware fingerprinting.",
    "Improved transaction and transfer cache updates after create, edit, duplicate and delete actions to reduce unnecessary dataset reloads.",
  ]},
  { version: '1.14.0', title: 'Wealth history, settings refinements and local timezone', changes: [
    "Made the Total Wealth over time chart respect the selected date range, carrying opening and earlier balances forward to the range start and plotting only records saved within the range.",
    "Refined Settings search placement, password actions and the three Accounts PIN & Auto-Lock controls.",
    "Improved password and PIN dialogs, reduced input heights and clarified hidden account balances in transaction history.",
    "Standardized displayed timestamps and date-time defaults to Sri Lanka time (Asia/Colombo) while retaining UTC timestamp storage."
  ]},
  { version: '1.13.0', title: 'Shared PIN security and multi-device session protection', changes: [
    "Moved the Accounts PIN from browser storage to the authenticated MyFi backend, using salted scrypt hashes that are never returned to the frontend.",
    "Added one account-wide failed PIN attempt counter shared across devices; successful PIN unlocks and ordinary logins do not reset it.",
    "Three incorrect PIN attempts revoke all registered sessions. A subsequent successful login resets the counter and requires a new PIN before any app feature can be used.",
    "New accounts start with the default PIN 0000. Settings changes require the current PIN; Reset PIN signs out all sessions and starts mandatory PIN recovery on the next sign-in.",
    "PIN changes preserve the current session, invalidate other sessions, and lock Accounts on the device that made the change.",
    "Added periodic session validation so devices discover revocation and return to sign-in on their next security check."
  ]},

  { version: '1.12.0', title: 'Account privacy and PIN protection', changes: [
    "Added a four-digit on-screen PIN lock for the Accounts section, with a number pad, digit indicators, backspace, three-attempt sign-out and automatic relocking.",
    "Added configurable account auto-lock duration, a visible countdown, Reset and Lock Now controls, and PIN setup/update in Settings.",
    "Added show/hide controls to password fields and clear sign-in credentials after sign-out.",
    "Excluded hidden account balances from after-record balance details and the Total Wealth over time chart, with a Data Unavailable empty state when no eligible data remains."
  ]},
  { version: '1.11.1', title: 'Transaction form fixes and mobile layout refinements (PRs #40–#47)', changes: [
    "Added insufficient-balance feedback for expense amounts and transfer debits, preventing submission when the source account cannot cover the requested amount.",
    "Made balance validation edit-aware so an existing transaction's original amount is accounted for while editing.",
    "Limited amount entry to two decimal places and corrected dark-mode currency symbol surfaces.",
    "Refined date and time controls in Add Transaction and Add Pending Transaction for mobile portrait and landscape, preserving equal widths, visible borders, centered values and consistent spacing.",
    "Standardized affected form label sizes, removed the pending-tags helper text and applied the proven flex-based sizing approach to modal date/time controls."
  ]},
  { version: '1.11.0', title: 'Dashboard Total Wealth and transaction workflow improvements (PRs #38, #39)', changes: [
    "Added a Total Wealth dashboard tile after Total Expenses, combining account balances in LKR and rounding the result to two decimal places.",
    "Moved Total Wealth visibility to a persistent Show Total Wealth checkbox in Accounts, before Add Account.",
    "Removed account balances from the transfer account selectors.",
    "Improved mobile transaction and pending forms with paired account/amount fields, paired transfer account and debit/credit fields, and centered date/time values.",
    "Added live currency symbols and thousands separators to amount entry while retaining numeric values for transaction processing."
  ]},
  { version: '1.10.1', title: 'Dashboard category chart refinements (PRs #36, #37)', changes: [
    "Updated the dashboard spending pie chart to aggregate subcategory expenses under their main parent categories before ranking the top eight categories.",
    "Improved the category legend for narrow portrait mobile screens with a responsive two-column layout and wrapping labels that stay within the chart panel."
  ]},
  { version: '1.10.0', title: 'LKR equivalents and exchange rates (PR #7)', changes: [
    "Added supplementary LKR equivalents beside foreign-currency amounts in read-only views, including accounts, transactions, pending records, selection summaries and chart values.",
    "Kept editable amount fields in their original account or transaction currency.",
    "Added daily LKR-based exchange rates with local caching, offline fallback and provider attribution. Converted values are indicative and use the latest available daily rates."
  ]},
  { version: '1.9.0', title: 'Chart category grouping and typography refinements (PR #6)', changes: [
    "Updated font-size scaling so existing and dynamically rendered interface text respond consistently to the selected size.",
    "Changed the Expenses by category pie chart to aggregate subcategory transactions into their main parent categories.",
    "Moved the expense chart category index into a dedicated wrapping legend below the pie chart.",
    "Improved installed-font discovery so available monospaced font families are not incorrectly excluded."
  ]},
  { version: '1.8.0', title: 'Sidebar branding and typography controls (PR #5)', changes: [
    "Moved the current application version beneath the My Finance name in the sidebar and removed the duplicate version display.",
    "Moved access to release notes into the Application settings card.",
    "Added installed-font selection, a font-size slider and persistent local typography preferences."
  ]},
  { version: '1.7.0', title: 'Settings search, layout and typography (PRs #3, #4)', changes: [
    "Added searchable Settings and reorganized preferences into a responsive grid of separate cards.",
    "Introduced curated monospaced font choices with hosted font resources and local fallbacks.",
    "Corrected transaction-table category and subcategory label contrast in dark mode."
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
