# Spec: Profile Page Design

## Overview
Replace the `/profile` placeholder with a designed page that shows who is signed
in and how they are spending: account details, summary figures, recent
transactions and a category breakdown. This step is about layout and styling
only. The figures are hardcoded sample data passed from the route to the
template, so that a later step can swap in database queries without redesigning
the page. It is the first page that only signed-in users can open.

## Depends on
- Step 1: Database setup (category list and sample data shape)
- Step 2: Registration (accounts to sign in with)
- Step 3: Login and Logout (`session["user_id"]`, `session["user_name"]`,
  signed-in navbar)

## Routes
No new paths. One existing placeholder is implemented:

- `GET /profile` — show the profile page — logged-in (signed-out visitors are
  redirected to `/login`)

## Database changes
No database changes. This step does not query the database.

## Templates
- **Create:** `templates/profile.html` with four sections:
  1. **Account card** — avatar circle with the user's initial, name, email and
     "member since" date
  2. **Summary stats** — total spent, number of transactions, top category
  3. **Recent transactions** — table of date, description, category badge and
     amount
  4. **Spending by category** — one row per category with its name, a bar and
     its total, largest first
- **Modify:** `templates/base.html` — make the signed-in user's name a link to
  `url_for('profile')`

## Files to change
- `app.py` — implement `profile()`
- `templates/base.html`
- `static/css/style.css` — any new colour variables in `:root`, and keep the
  name link visible on small screens

## Files to create
- `templates/profile.html`
- `static/css/profile.css` — styles for this page only, loaded through the
  `head` block

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Redirect to `url_for('login')` when `session.get("user_id")` is missing
- Take the displayed name from `session["user_name"]`; hardcode everything else
  in `profile()` and pass it to the template. Do not write sample values
  directly into the HTML
- Do not add database helpers or queries; real data is a later step
- Do not add editing, date filtering or expense actions
- Show amounts in rupees (`₹`) with two decimals
- Use only the categories in `CATEGORIES` in `database/db.py`
- Keep the sample figures consistent: use the eight seed expenses, which total
  ₹353.94 with Bills (₹120.75) as the top category
- Use `url_for` for links and static files
- No inline `<style>` tags. An inline `style` is allowed only for a bar's width
- The `.nav-links a:not(.nav-cta):not(.nav-logout)` rule in `style.css` hides
  other links on small screens and would hide the name link

## Definition of done
- [ ] Visiting `/profile` while signed out redirects to `/login`
- [ ] Signing in with `demo@spendly.com` / `demo123` and visiting `/profile`
      shows the page instead of the placeholder text
- [ ] The account card shows the signed-in user's name, an email and a "member
      since" date
- [ ] The stats show ₹353.94, 8 transactions and Bills
- [ ] The table lists 8 transactions, each with date, description, category
      badge and amount
- [ ] The breakdown lists all 7 categories, largest first, and their totals add
      up to ₹353.94
- [ ] Clicking the name in the navbar opens `/profile`
- [ ] At a narrow (mobile) width the sections stack, the page does not scroll
      sideways, and the name link and "Sign out" stay visible
- [ ] The landing, login and register pages look the same as before
