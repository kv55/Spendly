# Spec: Date Filter for Profile Page

## Overview
Let a signed-in user narrow the profile page to a date range. Step 5 connected
the page to the database, but every figure covers all of the user's expenses, so
there is no way to see what was spent in a particular month or week. This step
adds a "From" and "To" filter that applies to the summary figures, the recent
transactions and the category breakdown together.

## Depends on
- Step 1: Database setup (`expenses.date` stored as `YYYY-MM-DD` text)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4: Profile page design (`profile.html`, `profile.css`)
- Step 5: Backend routes for profile page (database helpers and the three
  section functions in `app.py`)

## Routes
No new routes. One existing route changes:

- `GET /profile` — accepts two optional query parameters, `from` and `to`, each
  a `YYYY-MM-DD` date, and shows only the expenses in that range — logged-in
  (signed-out visitors are redirected to `/login`)

## Database changes
No database changes. `expenses.date` already holds ISO dates, which compare
correctly as text.

Two existing helpers in `database/db.py` gain optional arguments
`start_date=None` and `end_date=None`, both inclusive:

- `get_recent_expenses(user_id, limit=10, start_date=None, end_date=None)`
- `get_category_totals(user_id, start_date=None, end_date=None)`

With neither argument, both return the same rows as before.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter card below the account card: a `GET` form with "From" and "To"
    date inputs, an "Apply" button and a "Clear" link to `/profile`
  - Keep the applied dates filled in after the page reloads
  - Show an error message in the filter card when the input is invalid
  - When a filter is applied and matches nothing, show "No expenses in this date
    range." instead of the transactions table. Without a filter, keep "No
    expenses yet."

## Files to change
- `app.py` — read and validate `from` and `to` in `profile()`, and pass them
  through `_summary()`, `_transaction_history()` and `_category_breakdown()`
- `database/db.py` — add the date arguments to the two helpers
- `templates/profile.html`
- `static/css/profile.css` — style the filter form and error message

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Keep SQL in `database/db.py`, not in `app.py`
- Never put a date value into the SQL string; pass it as a parameter
- Take the user's ID only from `session["user_id"]`, and keep filtering every
  expense query by it
- Either date may be given alone: `from` only means on or after it, `to` only
  means on or before it
- Treat an empty parameter as not given
- Validate with `date.fromisoformat` and pass the result's `isoformat()` to the
  helpers, not the raw input
- For an unreadable date, or `from` later than `to`, return status 400, show the
  error and show the unfiltered figures
- The filter works without JavaScript
- Total spent, transaction count, top category and the breakdown cover every
  expense in the range; the table lists the newest 10 of them
- The account card is not affected by the filter
- No preset ranges, category filter or pagination

## Definition of done
In these checks, "the seed month" is the month the demo data was created in, and
the demo data is unchanged.

- [ ] Visiting `/profile?from=2026-01-01` while signed out redirects to `/login`
- [ ] `/profile` with no parameters shows the same figures as before this step
- [ ] For the demo user, filtering from the 1st to the 10th of the seed month
      shows ₹208.25, 4 transactions and Bills
- [ ] In that range, the table lists only those 4 transactions and the breakdown
      totals add up to ₹208.25
- [ ] An expense dated exactly on the "From" or "To" date is included
- [ ] Filtering with only "From", and with only "To", both work
- [ ] After applying a filter, both inputs still show the chosen dates
- [ ] "Clear" returns to `/profile` with empty inputs and all expenses
- [ ] A range with no expenses shows ₹0.00, 0 transactions, `—` as top
      category, "No expenses in this date range." and all 7 categories at ₹0.00
- [ ] Choosing a "From" date later than the "To" date shows an error and all
      expenses
- [ ] `/profile?from=abc` shows an error and all expenses, without crashing
- [ ] A range never shows another user's expenses
- [ ] The filter form fits at a narrow (mobile) width without sideways scrolling
