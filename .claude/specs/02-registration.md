# Spec: Registration

## Overview
Make the existing sign-up form work. `/register` currently only renders
`register.html`, so submitting the form fails with "405 Method Not Allowed".
This step validates the submitted details, stores a new user with a hashed
password and sends them to the sign-in page. It builds on the data layer from
Step 1 and creates the accounts that login (a later step) will authenticate.

## Depends on
- Step 1: Database setup (`users` table, `get_db()`, `init_db()`)

## Routes
No new paths. One existing route gains a method:

- `GET /register` — show the registration form — public
- `POST /register` — validate the form and create the account — public

## Database changes
No database changes. The `users` table in `database/db.py` already has `name`,
`email` (unique), `password_hash` and `created_at`.

One new helper in `database/db.py`:

- `create_user(name, email, password)` — hashes the password, inserts the row,
  returns the new user id and closes the connection. A duplicate email raises
  `sqlite3.IntegrityError`.

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html` — keep the typed name and email after an error;
    add `minlength="8"` to the password field; add a "Confirm password" field
    (`confirm_password`); use `url_for('register')` as the form action
  - `templates/login.html` — show "Account created. Please sign in." when the
    URL has `?registered=1`

## Files to change
- `app.py`
- `database/db.py`
- `templates/register.html`
- `templates/login.html`
- `static/css/style.css` — add an `.auth-success` style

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
- Validate on the server, not only in the browser:
  - Name, email, password and confirm password are all required
  - Confirm password must match password exactly
  - Strip surrounding spaces from name and email; store email in lowercase
  - Email must contain `@`
  - Password must be at least 8 characters
- On a validation error, re-render `register.html` with an `error` message and
  status 400. Never put the password back into the form.
- On a duplicate email, catch `sqlite3.IntegrityError` and show "An account
  with that email already exists." (status 400)
- On success, redirect to `url_for('login', registered=1)`
- Do not log the user in or add sessions; login and logout are out of scope
- Keep SQL in `database/db.py`, not in `app.py`

## Definition of done
- [ ] `GET /register` shows the form
- [ ] Submitting valid details redirects to `/login` with the success message
- [ ] The new row is in `users`, with a hash instead of the plain password
- [ ] Registering the same email again (in any letter case) shows the duplicate
      error and adds no row
- [ ] A password under 8 characters is rejected, even with browser validation
      bypassed
- [ ] A name made only of spaces is rejected
- [ ] A confirm password that differs from the password is rejected
- [ ] After an error, name and email are still filled in and both password
      fields are empty
- [ ] The app starts without errors and the demo user is not duplicated
