# Spec: Backend Routes for Profile Page

## Overview
Connect the profile page to the database. Step 4 built the layout with sample
data written into `profile()`, so every user sees the demo email, a fixed
"member since" date and the same eight transactions. This step reads the
signed-in user's account and expenses from SQLite, so that each person sees only
their own figures. It also handles accounts with no expenses, which every newly
registered user has.

## Depends on
- Step 1: Database setup (`users` and `expenses` tables, `CATEGORIES`)
- Step 2: Registration (accounts to sign in with)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4: Profile page design (`profile.html`, `profile.css`)

## Routes
No new routes. One existing route changes:

- `GET /profile` — show the signed-in user's account and spending from the
  database — logged-in (signed-out visitors are redirected to `/login`)

## Database changes
No database changes. The `users` and `expenses` tables in `database/db.py`
already hold everything the page shows.

New helpers in `database/db.py`, each of which closes its connection:

- `get_user_by_id(user_id)` — returns `id`, `name`, `email` and `created_at`, or
  `None` if there is no such user
- `get_recent_expenses(user_id, limit=10)` — returns that user's expenses,
  newest first (`date DESC, id DESC`)
- `get_category_totals(user_id)` — returns each category's total and number of
  expenses for that user (`GROUP BY category`)

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - When the user has no expenses, show "No expenses yet." instead of the
    transactions table
  - Show `—` for a missing description

## Files to change
- `app.py` — replace the sample data in `profile()` with the database helpers
- `database/db.py` — add the three helpers
- `templates/profile.html`
- `static/css/profile.css` — style the empty state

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
- Take the user's ID only from `session["user_id"]`, never from the URL or form
- Every expense query filters by `user_id`
- Never select or pass `password_hash` to the profile page
- If the session's user no longer exists, call `session.clear()` and redirect to
  `url_for('login')`
- Total spent, transaction count, top category and the breakdown cover all of
  the user's expenses, not only the 10 listed
- List every category in `CATEGORIES`, largest total first, showing ₹0.00 for
  unused ones
- With no expenses: total is ₹0.00, count is 0, top category is `—` and every
  bar has zero width, with no division by zero
- Format `created_at` like `1 November 2026` and expense dates like
  `01 Nov 2026`
- Show amounts in rupees (`₹`) with two decimals
- Remove the sample data and any import that is no longer used
- Do not add editing, date filtering or expense actions; those are later steps

## Definition of done
- [ ] Visiting `/profile` while signed out redirects to `/login`
- [ ] Signing in as `demo@spendly.com` / `demo123` with the unchanged seed data
      shows ₹353.94, 8 transactions and Bills
- [ ] The demo user's eight transactions match the rows in `expenses`, newest
      first
- [ ] A newly registered user sees their own name, email and today's "member
      since" date (UTC)
- [ ] A newly registered user sees ₹0.00, 0 transactions, `—` as top category,
      "No expenses yet." and all 7 categories at ₹0.00
- [ ] A newly registered user sees none of the demo user's expenses
- [ ] An expense inserted directly into the database for a user appears on
      reload and changes the totals
- [ ] With more than 10 expenses, the table shows the newest 10 while the stats
      count all of them
- [ ] An expense with no description shows `—`
- [ ] A session for a deleted user redirects to `/login` without an error
- [ ] The page still works at a narrow (mobile) width
