# Spec: Edit Expense

## Overview
Let a signed-in user correct an expense they have already recorded. Since Step 7
users can add expenses, but a wrong amount, category, date or description stays
wrong. This step replaces the `/expenses/<id>/edit` placeholder with a form
filled with the expense's current values, saves the changes and returns to the
profile page, where the totals reflect them. Each row in the profile's
transactions table gets an "Edit" link. Deleting expenses is Step 9.

## Depends on
- Step 1: Database setup (`expenses` table, `CATEGORIES`)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend routes for profile page (`get_recent_expenses`, the profile
  figures)
- Step 6: Date filter for profile page
- Step 7: Add expense (`_expense_from_form`, `add_expense.html`)

## Routes
No new paths. The existing placeholder is implemented and gains `POST`:

- `GET /expenses/<int:id>/edit` — show the form filled with the expense's current
  values — logged-in (signed-out visitors are redirected to `/login`)
- `POST /expenses/<int:id>/edit` — validate and save the changes, then redirect to
  `/profile?updated=1` — logged-in (signed-out visitors are redirected to
  `/login`)

For both methods, an expense that does not exist or belongs to another user
returns 404.

## Database changes
No database changes. The `expenses` table already has every column needed.

Two new helpers in `database/db.py`, which close their connections:

- `get_expense(expense_id, user_id)` — return the row's `id`, `amount`,
  `category`, `date` and `description`, or `None` if this user has no expense with
  that id
- `update_expense(expense_id, user_id, amount, category, expense_date,
  description=None)` — update one row, matching on both `id` and `user_id`, and
  return the number of rows changed

## Templates
- **Create:** `templates/edit_expense.html` — extends `add_expense.html` (and so
  `base.html`), overriding the page title, heading, subtitle and form action. The
  submit button reads "Save changes"
- **Modify:**
  - `templates/add_expense.html` — put the title, heading, subtitle, form action
    and button label in blocks so the edit page can override them. The add page
    looks and behaves as before
  - `templates/profile.html` — add an "Edit" link to each transaction row, and
    show "Expense updated." when the URL has `updated=1`

## Files to change
- `app.py` — replace the `edit_expense()` placeholder, import `get_expense` and
  `update_expense`, include each expense's `id` in `_transaction_history()`, and
  pass `updated` to the profile template
- `database/db.py` — add `get_expense()` and `update_expense()`
- `templates/add_expense.html`
- `templates/profile.html`
- `static/css/profile.css` — style the "Edit" link

## Files to create
- `templates/edit_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Keep SQL in `database/db.py`, not in `app.py`
- Take the user's ID only from `session["user_id"]`, never from the URL or form.
  The expense's ID comes from the URL, so every query for it must also match
  `user_id`
- Return the same 404 for a missing expense and another user's expense
- If the session's user no longer exists, call `session.clear()` and redirect to
  `url_for('login')`
- Validate with the existing `_expense_from_form()`, so adding and editing follow
  the same rules
- On invalid input, return status 400, show one error message, keep the entered
  values and change nothing
- Fill the form with the amount to two decimals, and with an empty string (not
  `None`) when there is no description
- After a successful save, redirect
- Do not change the expense's `id`, `user_id` or `created_at`
- The form works without JavaScript
- Reuse `static/css/add_expense.css` and the existing form and button classes
- Do not add deleting; that is Step 9

## Definition of done
- [ ] Visiting `/expenses/<id>/edit` while signed out redirects to `/login`
- [ ] Submitting the form while signed out redirects to `/login` and changes
      nothing
- [ ] Each transaction row on the profile page has an "Edit" link that opens the
      form for that expense
- [ ] The form shows the expense's current amount, category, date and description
- [ ] An expense without a description shows an empty description field
- [ ] Saving valid changes returns to the profile page and shows "Expense
      updated."
- [ ] The table, total spent, top category and category breakdown reflect the new
      values, and the transaction count stays the same
- [ ] Clearing the description shows `—` in the table
- [ ] An invalid amount, category, date or description shows an error, keeps the
      entered values and changes nothing
- [ ] "Cancel" returns to `/profile` without saving
- [ ] An id that does not exist returns 404
- [ ] Opening or submitting another user's expense returns 404 and changes nothing
- [ ] The add expense page still works as before
- [ ] The profile table and the edit form are usable at a narrow (mobile) width
