# MyFi performance-optimized source — category picker update

This package is based on the previously supplied `myfi-performance-optimized.zip` and includes the requested strict category-selection behavior for transaction and pending-transaction forms.

## Category picker behavior

- Subcategory suggestions display as `Main category > Subcategory`.
- A selected category is read-only; it cannot be partially edited or extended.
- A clear (X) control appears inside the right edge of the field.
- Clearing removes the previous category assignment and opens the suggestion list for a new search.
- The user must select a suggestion before saving. `Uncategorized` is an explicit selectable suggestion when no category should be assigned.
- When editing an existing record, clearing its saved category and typing without selecting a suggestion does not restore the old category. Saving is blocked until a suggestion is selected.
- The behavior applies to both transaction and pending-transaction forms. The category-management parent-category picker is unchanged.

## Validation

- Frontend TSX syntax transpilation completed with zero diagnostics.
- A full `npm run build` was not run in this environment because the frontend dependencies are not installed here. Run `npm install` and `npm run build` locally before deploying.

## Applying

Replace your existing `frontend` folder with the `frontend` folder in this archive. Keep your existing `.env` values; the archive's `.env.example` is only a template. Backend code, Supabase configuration, Render configuration, and database schema are unchanged from the previous performance-optimized package.
