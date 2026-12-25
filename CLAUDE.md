# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Setup (Windows, from the repo root; a `venv/` already exists locally but is gitignored):

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Run the dev server (Flask debug mode, port 5001):

```
python app.py
```

Tests: `pytest` and `pytest-flask` are in `requirements.txt`, but no test files or pytest config exist yet. When tests are added, run one file or test with `pytest path/to/test_file.py::test_name`.

No linter, formatter, or build step is configured.

After implementing or changing a feature, use the `spendly-test-writer` subagent (`.claude/agents/`) to write and run its tests, passing it the feature's spec file from `.claude/specs/`.

## Architecture

Spendly is a Flask app (single module `app.py`) that renders server-side Jinja templates. It is early-stage: most routes are placeholders.

- **Routing (`app.py`)**: Only `/`, `/register`, `/login`, `/terms`, and `/privacy` render real templates. `/logout`, `/profile`, `/expenses/add`, `/expenses/<id>/edit`, and `/expenses/<id>/delete` return plain-text "coming in Step N" strings. The file's comments show that the project is built step by step, so the placeholder routes mark the planned feature order.
- **Database (`database/db.py`)**: Only a comment header exists. It is meant to provide `get_db()`, `init_db()`, and `seed_db()` for SQLite (`expense_tracker.db`, which is gitignored). `database/__init__.py` is empty. Nothing imports the database layer yet.
- **Templates**: `base.html` holds the shared navbar, footer, and font/CSS links. Each page extends it and overrides `title`, `head` (for page-specific CSS such as `landing.css`), `content`, or `scripts` blocks. The footer's Terms and Privacy links point to `/terms` and `/privacy`.
- **Forms**: `login.html` and `register.html` POST to `/login` and `/register`. The `/login` route currently only accepts GET, so form submission is not wired up yet.
- **Static assets**: `static/css/style.css` is the global stylesheet and `static/css/landing.css` is for the landing page. `static/js/main.js` is an empty placeholder for future JavaScript. Page-specific JS is currently inline: the landing page's YouTube "See how it works" modal lives in a `<script>` inside `landing.html`'s `scripts` block.

## Notes

- `README.md` contains only the project name and a one-line description, so there is no further documentation to follow.
- The sample login placeholder uses `nitish@example.com`. This is only placeholder text.
