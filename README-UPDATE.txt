My Finance update

Changes in this version:
- Replaced the category/tag color picker with one custom popup containing a preset color palette, hex input, and R/G/B inputs. It does not invoke the operating system color dialog or open a nested popup.
- Updated category/tag section overflow and stacking so the picker popup is not clipped by the section panels or their borders.
- Replaced the Accounts tile/grid layout with a vertical list.
- Accounts can be reordered by dragging and dropping rows. The order is persisted in the database and controls the default order in account dropdowns throughout the app.
- New transaction and pending transaction forms default to the top eligible account in the saved order. Investment accounts remain excluded from income/expense and pending transaction account choices.

Verification:
- Backend tests: 28 passed.
- TypeScript/JSX transpilation: 0 diagnostics.
- Full frontend production build and Windows executable build were not run.
