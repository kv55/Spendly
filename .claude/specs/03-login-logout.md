# Spec: Login and Logout

## Overview
Let registered users sign in and out. `/login` currently only renders the form,
so submitting it fails with "405 Method Not Allowed", and `/logout` is a
placeholder. This step checks the submitted email and password against the
`users` table, remembers the user in Flask's signed session cookie, and shows
signed-in state in the navbar. Later steps (profile and expenses) rely on this
session to know whose data to show.

## Depends on
- Step 1: Database setup (`users` table, `get_db()`, `seed_db()`)
- Step 2: Registration (`create_user()`, lowercase emails, `.auth-success`)

## Routes
No new paths. Two existing routes change:

- `GET /login` — show the sign-in form; redirect to `/` if signed in — public
- `POST /login` — check the credentials and start a session — public
- `GET /logout` — clear the session and redirect to `/` — public (safe to visit
  when signed out)

`GET` and `POST /register` also redirect to `/` when already signed in.

## Database changes
No database changes. The `users` table in `database/db.py` already has `email`
(unique) and `password_hash`.

One new helper in `database/db.py`:

- `get_user_by_email(email)` — returns the user row, or `None` if there is no
  such user, and closes the connection.

## Templates
- **Create:** none
- **Modify:**
  - `templates/base.html` — when signed in, replace "Sign in" and "Get started"
    with the user's name and a "Sign out" link
  - `templates/login.html` — use `url_for('login')` as the form action; keep the
    typed email after an error; do not show the "Account created" message
    alongside an error

## Files to change
- `app.py`
- `database/db.py`
- `templates/base.html`
- `templates/login.html`
- `static/css/style.css` — style the signed-in navbar, and keep "Sign out"
  visible on small screens

## Files to create
None.

## New dependencies
No new dependencies. `session` comes with Flask and `check_password_hash` with
werkzeug.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Keep SQL in `database/db.py`, not in `app.py`
- Set `app.secret_key` from the `SECRET_KEY` environment variable, with a
  development-only fallback so `python app.py` still runs without setup
- Verify passwords with `werkzeug.security.check_password_hash`
- Strip surrounding spaces from the email and lowercase it before the lookup
- Do not apply the 8-character password rule at login (the demo password,
  `demo123`, has 7 characters)
- Show the same message, "Invalid email or password.", for an unknown email and
  a wrong password, with status 401
- If email or password is empty, show "All fields are required." with status 400
- Never put the password back into the form
- On success, call `session.clear()`, store `user_id` and `user_name` in the
  session, and redirect to `url_for('landing')`
- On logout, call `session.clear()`
- Do not build the profile page or protect other routes; those are later steps
- Note: the `.nav-links a:not(.nav-cta)` rule in `style.css` hides links on
  small screens and would hide "Sign out"

## Definition of done
- [ ] `GET /login` shows the form
- [ ] Signing in with `demo@spendly.com` / `demo123` redirects to `/`, and the
      navbar shows the user's name and "Sign out"
- [ ] An account created through `/register` can sign in
- [ ] The email works in any letter case and with surrounding spaces
- [ ] A wrong password and an unknown email both show "Invalid email or
      password." and leave the user signed out
- [ ] Empty fields are rejected, even with browser validation bypassed
- [ ] After a failed attempt the email is still filled in and the password field
      is empty
- [ ] The session survives moving between pages and reloading
- [ ] While signed in, `/login` and `/register` redirect to `/`
- [ ] "Sign out" redirects to `/` and the navbar shows "Sign in" again
- [ ] Visiting `/logout` while signed out redirects to `/` without an error
- [ ] "Sign out" is visible at a narrow (mobile) window width
