# Spec: Add Expense

## Overview
Let a signed-in user record a new expense. Until now the only expenses in the
database are the demo seed data, so a newly registered user has an empty profile
page and no way to fill it. This step replaces the `/expenses/add` placeholder
with a form for the amount, category, date and an optional description, saves it
for the signed-in user, and returns to the profile page where the new expense
shows in the totals. Editing and deleting expenses are Steps 8 and 9.

## Depends on
- Step 1: Database setup (`expenses` table, `CATEGORIES`)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend routes for profile page (`get_user_by_id`, the profile figures)
- Step 6: Date filter for profile page

## Routes
No new paths. The existing placeholder is implemented and gains `POST`:

- `GET /expenses/add` — show the empty form, with the date set to today —
  logged-in (signed-out visitors are redirected to `/login`)
- `POST /expenses/add` — validate and save the expense, then redirect to
  `/profile?added=1` — logged-in (signed-out visitors are redirected to `/login`)

## Database changes
No database changes. The `expenses` table already has `user_id`, `amount`,
`category`, `date` and `description`.

One new helper in `database/db.py`, which closes its connection:

- `create_expense(user_id, amount, category, expense_date, description=None)` —
  inserts one row and returns the new id

## Templates
- **Create:** `templates/add_expense.html`
  - A `POST` form with: amount (number input, `step="0.01"`, `min="0.01"`),
    category (select built from `CATEGORIES`, with an empty first option), date
    (date input) and description (optional text input, `maxlength="200"`)
  - A "Save expense" button and a "Cancel" link to `/profile`
  - An error message above the form when the input is invalid, with the entered
    values kept
- **Modify:**
  - `templates/profile.html` — add an "Add expense" link to `/expenses/add`, and
    show "Expense added." when the URL has `added=1`

## Files to change
- `app.py` — replace the `add_expense()` placeholder, and import
  `create_expense`
- `database/db.py` — add `create_expense()`
- `templates/profile.html`
- `static/css/profile.css` — style the "Add expense" link and success message

## Files to create
- `templates/add_expense.html`
- `static/css/add_expense.css` — styles for the form, loaded through the `head`
  block

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Keep SQL in `database/db.py`, not in `app.py`
- Take the user's ID only from `session["user_id"]`, never from the URL or form
- If the session's user no longer exists, call `session.clear()` and redirect to
  `url_for('login')`
- Validate on the server; the HTML input attributes are only a convenience
- Amount is required and must be a number that is finite and, after rounding to
  two decimals, greater than zero (reject `nan` and `inf`, which `float()`
  accepts). Store the rounded value
- Category is required and must be one of `CATEGORIES`
- Date is required; validate it with `date.fromisoformat` and store the result's
  `isoformat()`. Past and future dates are allowed
- Description is trimmed, at most 200 characters, and stored as `NULL` when empty
- On invalid input, return status 400, show one error message and save nothing
- After a successful save, redirect, so that reloading the page does not add the
  expense twice
- The form works without JavaScript
- Reuse the existing form and button classes in `static/css/style.css`
- Do not add editing or deleting; those are later steps

## Definition of done
- [ ] Visiting `/expenses/add` while signed out redirects to `/login`
- [ ] Submitting the form while signed out redirects to `/login` and saves nothing
- [ ] The signed-in form shows all 7 categories and today's date
- [ ] The profile page has an "Add expense" link that opens the form
- [ ] Saving a valid expense returns to the profile page, shows "Expense added."
      and raises the total by that amount and the transaction count by 1
- [ ] The new expense appears in the transactions table and its category's total,
      as long as its date is among the newest 10
- [ ] Saving without a description shows `—` in the table
- [ ] Reloading the profile page after saving does not add a second expense
- [ ] An empty, zero, negative or non-numeric amount shows an error and saves
      nothing
- [ ] A missing or unknown category shows an error and saves nothing
- [ ] A missing or unreadable date shows an error and saves nothing
- [ ] A description longer than 200 characters shows an error and saves nothing
- [ ] After an error, the entered values are still in the form
- [ ] "Cancel" returns to `/profile` without saving
- [ ] Another user does not see the new expense
- [ ] The form fits at a narrow (mobile) width without sideways scrolling
