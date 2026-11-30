export const APP_VERSION = '1.6.0';

export const RELEASE_NOTES = [
  { version: '1.6.0', title: 'Preferences and release history', changes: [
    'Added application versioning and an in-app release notes viewer.',
    'Added a font-family preference that is saved on this device.',
    'Improved category and subcategory text contrast in dark mode.',
    'Unified search-bar backgrounds so the text-entry area no longer appears as a separate block.'
  ]},
  { version: '1.5.0', title: 'Installable app and appearance', changes: [
    'Added Progressive Web App support for installation as a standalone desktop window.',
    'Added persistent light and dark themes with coordinated styling across application components.',
    'Added conservative application-shell caching without caching financial API responses.'
  ]},
  { version: '1.4.0', title: 'Selection and account visibility', changes: [
    'Added multi-record selection and grouped totals for transactions and pending records.',
    'Added per-account balance visibility controls and persisted visibility preferences.',
    'Improved transaction table layout, filtering and CSV export access.'
  ]},
  { version: '1.3.0', title: 'Transaction workflow improvements', changes: [
    'Expanded transaction and pending-payment management workflows.',
    'Improved transfers, filtering, sorting and record presentation.',
    'Refined dashboard and chart interactions.'
  ]},
  { version: '1.2.0', title: 'Categories and tags', changes: [
    'Expanded category and subcategory management, including category colors.',
    'Improved tag management with color customization, search and sorting.',
    'Refined category counts and editor interactions.'
  ]},
  { version: '1.1.0', title: 'Accounts and finance foundations', changes: [
    'Expanded account and multi-currency finance tracking.',
    'Improved account balances and transaction organization.'
  ]},
  { version: '1.0.0', title: 'Initial release', changes: [
    'Introduced the personal finance tracker with authenticated access, account management and income/expense tracking.'
  ]}
] as const;
