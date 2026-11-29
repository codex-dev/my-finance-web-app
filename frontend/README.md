# My Finance frontend — Recharts 3 upgrade

## Changes
- Updated `recharts` from `^2.15.0` to `^3.11.2`.
- Added `react-is` (`^19.2.0`), matching the React 19 dependency family as recommended by Recharts.
- Preserved the existing chart implementations in `src/App.tsx`.

## Recharts migration review
The supplied `App.tsx` uses ResponsiveContainer, PieChart/Pie/Cell, LineChart/Line,
CartesianGrid, XAxis/YAxis, Tooltip and Legend. It does not use the removed
CategoricalChartState, Customized state props, activeIndex, deprecated Reference
props, or Pie blendStroke. Therefore, no chart JSX/API rewrite was required for
the Recharts 3 migration based on the supplied source.

## Important: this is a source package, not a complete project checkout
The uploaded archive contained only `src/` files. It did not contain the original
Vite/TypeScript configuration, `index.html`, or package lockfile. The `package.json`
here is reconstructed from the package.json text previously provided in chat,
with only the Recharts-related dependency changes. Restore any project-specific
configuration files from your repository before building.

## Install
From the `frontend` directory:
```bash
npm install
npm run build
```

If your project uses a committed `package-lock.json`, regenerate it after replacing
the package.json:
```bash
npm install
```
Then commit both `package.json` and `package-lock.json`.

Do not replace your deployment files until the build succeeds.
