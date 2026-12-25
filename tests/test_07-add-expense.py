"""Tests for .claude/specs/07-add-expense.md.

The `app`, `client` and autouse `fresh_db` fixtures come from conftest.py, so
every test runs against its own temporary database.

The form, messages and profile figures are all read from the rendered HTML, so
no test depends on how the route passes data to its template.
"""

import re
import sqlite3
import sys
from collections import namedtuple
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import database.db as db

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)
ADDED_MESSAGE = "Expense added."
PASSWORD = "password123"
ADD_URL = "/expenses/add"
ROOT = Path(__file__).resolve().parent.parent

VALID = {
    "amount": "42.50",
    "category": "Food",
    "date": "2026-03-10",
    "description": "Team lunch",
}


# ------------------------------------------------------------------ #
# HTML parsing                                                        #
# ------------------------------------------------------------------ #

class Page(HTMLParser):
    """Collects text, forms, fields, links, buttons, rows and error boxes."""

    def __init__(self, html):
        super().__init__()
        self.forms = []  # attrs plus "position"
        self.inputs = {}
        self.selects = {}
        self.submits = []  # attrs of submit buttons, plus "label"
        self._outside_rows = []
        self.options = []  # options of <select name="category">
        self.links = []  # [href, text]
        self.stylesheets = []
        self.data_rows = []  # text of each table row that has a <td>
        self.errors = []  # {"text", "position"} for class="...error..."
        self._chunks = []
        self._position = 0
        self._skip = 0
        self._link = None
        self._button = None
        self._row = None
        self._row_has_cell = False
        self._in_category = False
        self._option = None
        self._error = None
        self._error_tag = None
        self._error_depth = 0
        self.feed(html)
        self.close()
        self.text = " ".join("".join(self._chunks).split())
        self.text_outside_rows = " ".join("".join(self._outside_rows).split())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self._position += 1
        if self._error is not None:
            if tag == self._error_tag:
                self._error_depth += 1
        elif any("error" in c for c in (attrs.get("class") or "").split()):
            self._error = {"text": "", "position": self._position}
            self._error_tag, self._error_depth = tag, 1

        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "form":
            self.forms.append({**attrs, "position": self._position})
        elif tag == "input":
            if attrs.get("name"):
                self.inputs[attrs["name"]] = attrs
            if attrs.get("type") == "submit":
                self.submits.append({**attrs, "label": attrs.get("value") or ""})
        elif tag == "select" and attrs.get("name") == "category":
            self.selects["category"] = attrs
            self._in_category = True
        elif tag == "option" and self._in_category:
            self._option = {
                "value": attrs.get("value"),
                "selected": "selected" in attrs,
                "text": "",
            }
            self.options.append(self._option)
        elif tag == "a":
            self._link = [attrs.get("href"), ""]
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs.get("href") or "")
        elif tag == "button":
            self._button = {**attrs, "label": ""}
        elif tag == "tr":
            self._row, self._row_has_cell = [], False
        elif tag == "td":
            self._row_has_cell = True

    def handle_endtag(self, tag):
        if self._error is not None and tag == self._error_tag:
            self._error_depth -= 1
            if self._error_depth == 0:
                self._error["text"] = " ".join(self._error["text"].split())
                self.errors.append(self._error)
                self._error = None

        if tag in ("script", "style"):
            self._skip -= 1
        elif tag == "select":
            self._in_category = False
            self._option = None
        elif tag == "option":
            self._option = None
        elif tag == "a" and self._link is not None:
            self.links.append([self._link[0], self._link[1].strip()])
            self._link = None
        elif tag == "button" and self._button is not None:
            self._button["label"] = self._button["label"].strip()
            # A button with no type attribute submits its form.
            if (self._button.get("type") or "submit").lower() == "submit":
                self.submits.append(self._button)
            self._button = None
        elif tag == "tr" and self._row is not None:
            if self._row_has_cell:
                self.data_rows.append(" ".join("".join(self._row).split()))
            self._row = None

    def handle_data(self, data):
        if self._skip:
            return
        self._chunks.append(data)
        if self._error is not None:
            self._error["text"] += data
        if self._option is not None:
            self._option["text"] += data.strip()
        if self._link is not None:
            self._link[1] += data
        if self._button is not None:
            self._button["label"] += data
        if self._row is not None:
            self._row.append(data + " ")
        else:
            self._outside_rows.append(data)


Profile = namedtuple("Profile", "status total count categories page")


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def make_user(email="alice@example.com", name="Alice"):
    return db.create_user(name, email, PASSWORD)


def log_in(client, email="alice@example.com"):
    response = client.post("/login", data={"email": email, "password": PASSWORD})
    assert response.status_code == 302, "Test setup: login should succeed"


def query(sql, params=()):
    conn = db.get_db()
    try:
        return [tuple(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def expenses():
    """Every stored expense as (user_id, amount, category, date, description)."""
    return query(
        "SELECT user_id, amount, category, date, description "
        "FROM expenses ORDER BY id"
    )


def parse(response):
    return Page(response.get_data(as_text=True))


def view_profile(client, url="/profile"):
    """Read the figures the user sees on the profile page."""
    response = client.get(url)
    page = parse(response)

    def figure(label, text, prefix=""):
        match = re.search(rf"\b{label} {prefix}([\d,]+(?:\.\d+)?)", text)
        assert match, f"Expected a figure for {label!r} on the profile page"
        return float(match.group(1).replace(",", ""))

    return Profile(
        status=response.status_code,
        total=figure("Total spent", page.text, "₹"),
        count=figure("Transactions", page.text),
        # Table rows also read "<category> ₹<amount>", so leave them out.
        categories={
            name: figure(name, page.text_outside_rows, "₹") for name in CATEGORIES
        },
        page=page,
    )


def assert_redirects_to_login(response):
    assert response.status_code == 302, "Expected a redirect to the login page"
    assert urlsplit(response.headers["Location"]).path == "/login"


def assert_saved_redirect(response):
    assert response.status_code == 302, "A successful save must redirect"
    location = urlsplit(response.headers["Location"])
    assert location.path == "/profile", "Expected a redirect to the profile page"
    assert parse_qs(location.query) == {"added": ["1"]}, "Expected ?added=1"


def assert_rejected(response):
    """Status 400, one error message above the form, and nothing saved."""
    assert response.status_code == 400, "Invalid input must return 400"
    page = parse(response)
    assert len(page.errors) == 1, "Expected exactly one error message"
    assert page.errors[0]["text"], "The error message must not be empty"
    form = expense_form(page)
    assert page.errors[0]["position"] < form["position"], (
        "The error should be above the form"
    )
    assert expenses() == [], "Invalid input must save nothing"
    return page


def expense_form(page):
    forms = [
        form for form in page.forms
        if (form.get("method") or "").lower() == "post"
        and (form.get("action") or "") in ("", ADD_URL)
    ]
    assert len(forms) == 1, "Expected one POST form for the expense"
    return forms[0]


def input_value(page, name):
    assert name in page.inputs, f"Missing input named {name}"
    return page.inputs[name].get("value") or ""


def selected_category(page):
    chosen = [option["value"] for option in page.options if option["selected"]]
    return chosen[0] if chosen else ""


# ------------------------------------------------------------------ #
# Fixtures                                                            #
# ------------------------------------------------------------------ #

@pytest.fixture
def user_id(client):
    """A signed-in user with no expenses."""
    uid = make_user()
    log_in(client)
    return uid


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_form_signed_out_redirects_to_login(self, client):
        assert_redirects_to_login(client.get(ADD_URL))

    @pytest.mark.parametrize(
        "data",
        [VALID, {}, {**VALID, "amount": "abc"}],
        ids=["valid", "empty", "invalid"],
    )
    def test_post_signed_out_redirects_to_login_and_saves_nothing(self, client, data):
        make_user()

        response = client.post(ADD_URL, data=data)

        assert_redirects_to_login(response)
        assert expenses() == [], "Signed-out visitors must not save anything"

    def test_post_signed_out_with_user_id_saves_nothing(self, client):
        uid = make_user()

        response = client.post(
            f"{ADD_URL}?user_id={uid}", data={**VALID, "user_id": uid}
        )

        assert_redirects_to_login(response)
        assert expenses() == []

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_deleted_session_user_is_signed_out_and_redirected(self, client, method):
        with client.session_transaction() as session:
            session["user_id"] = 9999

        data = VALID if method == "post" else None
        response = getattr(client, method)(ADD_URL, data=data)

        assert_redirects_to_login(response)
        with client.session_transaction() as session:
            assert "user_id" not in session, "The stale session must be cleared"
        assert expenses() == []


# ------------------------------------------------------------------ #
# The empty form                                                      #
# ------------------------------------------------------------------ #

class TestForm:
    @pytest.fixture
    def form_page(self, client, user_id):
        response = client.get(ADD_URL)
        assert response.status_code == 200, "Signed-in users should see the form"
        return parse(response)

    def test_get_form_posts_to_add_expense(self, form_page):
        expense_form(form_page)

    def test_get_form_amount_is_number_input_with_step_and_min(self, form_page):
        amount = form_page.inputs.get("amount")

        assert amount is not None, "Missing the amount input"
        assert amount.get("type") == "number"
        assert amount.get("step") == "0.01"
        assert amount.get("min") == "0.01"
        assert not amount.get("value"), "The new form should have no amount"

    def test_get_form_category_has_empty_option_then_all_categories(self, form_page):
        options = form_page.options

        assert options, "Missing the category select"
        assert options[0]["value"] == "", "The first option must be empty"
        values = [
            o["value"] if o["value"] is not None else o["text"] for o in options[1:]
        ]
        assert values == list(CATEGORIES), "Expected the 7 categories"
        assert [o["text"] for o in options[1:]] == list(CATEGORIES)
        assert selected_category(form_page) == "", "No category is preselected"

    def test_get_form_date_is_set_to_today(self, client, user_id):
        before = date.today().isoformat()
        page = parse(client.get(ADD_URL))
        after = date.today().isoformat()

        assert page.inputs["date"].get("type") == "date"
        assert input_value(page, "date") in {before, after}, "Expected today's date"

    def test_get_form_description_is_optional_text_with_maxlength(self, form_page):
        description = form_page.inputs.get("description")

        assert description is not None, "Missing the description input"
        assert description.get("type", "text") == "text"
        assert description.get("maxlength") == "200"
        assert "required" not in description, "The description is optional"

    def test_get_form_has_save_button_and_cancel_link(self, form_page):
        labels = [button["label"] for button in form_page.submits]

        assert "Save expense" in labels, "Saving must work without JavaScript"
        assert ["/profile", "Cancel"] in form_page.links

    def test_get_form_reuses_classes_from_the_global_stylesheet(self, form_page):
        css = (ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        defined = set(re.findall(r"\.([A-Za-z_][\w-]*)", css))
        save = [b for b in form_page.submits if b["label"] == "Save expense"]
        controls = {
            "amount": form_page.inputs.get("amount"),
            "category": form_page.selects.get("category"),
            "date": form_page.inputs.get("date"),
            "description": form_page.inputs.get("description"),
            "save": save[0] if save else None,
        }

        for name, attrs in controls.items():
            assert attrs is not None, f"Missing the {name} control"
            classes = set((attrs.get("class") or "").split())
            assert classes & defined, f"{name} should reuse a class from style.css"

    def test_get_form_shows_no_error(self, form_page):
        assert form_page.errors == []

    def test_get_form_extends_base_and_loads_its_stylesheet(self, form_page):
        hrefs = form_page.stylesheets

        assert any(h.endswith("css/style.css") for h in hrefs), "Extend base.html"
        assert any(h.endswith("css/add_expense.css") for h in hrefs)

    def test_cancel_link_returns_to_profile_without_saving(self, client, form_page):
        href = next(href for href, text in form_page.links if text == "Cancel")

        response = client.get(href)

        assert response.status_code == 200
        assert ADDED_MESSAGE not in parse(response).text
        assert expenses() == []


# ------------------------------------------------------------------ #
# Profile page changes                                                #
# ------------------------------------------------------------------ #

class TestProfilePage:
    def test_profile_has_add_expense_link_that_opens_form(self, client, user_id):
        page = parse(client.get("/profile"))

        assert [ADD_URL, "Add expense"] in page.links
        response = client.get(ADD_URL)
        assert response.status_code == 200
        expense_form(parse(response))

    def test_profile_with_added_flag_shows_message(self, client, user_id):
        response = client.get("/profile?added=1")

        assert response.status_code == 200
        assert ADDED_MESSAGE in parse(response).text

    def test_profile_without_added_flag_shows_no_message(self, client, user_id):
        assert ADDED_MESSAGE not in parse(client.get("/profile")).text

    def test_profile_with_added_flag_does_not_save_anything(self, client, user_id):
        client.get("/profile?added=1")

        assert expenses() == []


# ------------------------------------------------------------------ #
# Saving a valid expense                                              #
# ------------------------------------------------------------------ #

class TestSaving:
    def test_post_valid_expense_redirects_and_stores_one_row(self, client, user_id):
        response = client.post(ADD_URL, data=VALID)

        assert_saved_redirect(response)
        assert expenses() == [(user_id, 42.5, "Food", "2026-03-10", "Team lunch")]

    def test_post_valid_expense_updates_profile_figures(self, client, user_id):
        db.create_expense(user_id, 10.0, "Food", "2026-03-01", "existing")
        before = view_profile(client)

        response = client.post(ADD_URL, data=VALID)
        assert_saved_redirect(response)
        after = view_profile(client, response.headers["Location"])

        assert after.status == 200
        assert ADDED_MESSAGE in after.page.text
        assert after.total == pytest.approx(before.total + 42.5)
        assert after.count == before.count + 1
        assert after.categories["Food"] == pytest.approx(52.5)
        assert any(
            "Team lunch" in row and "42.50" in row for row in after.page.data_rows
        ), "The new expense should be in the transactions table"

    def test_reloading_profile_after_save_does_not_add_again(self, client, user_id):
        location = client.post(ADD_URL, data=VALID).headers["Location"]

        for _ in range(3):
            assert client.get(location).status_code == 200

        assert len(expenses()) == 1, "Reloading must not add a second expense"

    @pytest.mark.parametrize(
        "description",
        ["", "   ", " \t\n ", None],
        ids=["empty", "spaces", "whitespace", "field-absent"],
    )
    def test_post_without_description_stores_null_and_shows_dash(
        self, client, user_id, description
    ):
        data = {**VALID, "description": description}
        if description is None:
            del data["description"]

        response = client.post(ADD_URL, data=data)

        assert_saved_redirect(response)
        assert expenses() == [(user_id, 42.5, "Food", "2026-03-10", None)]
        page = parse(client.get("/profile"))
        assert len(page.data_rows) == 1
        assert "—" in page.data_rows[0], "A missing description shows as a dash"
        assert "None" not in page.data_rows[0]

    @pytest.mark.parametrize(
        "entered, stored",
        [
            ("  Team lunch  ", "Team lunch"),
            ("x" * 200, "x" * 200),
            ("   " + "y" * 200 + "   ", "y" * 200),
            ("é" * 200, "é" * 200),
        ],
        ids=["trimmed", "exactly-200", "200-after-trimming", "200-non-ascii"],
    )
    def test_post_description_is_trimmed_and_allows_200_characters(
        self, client, user_id, entered, stored
    ):
        response = client.post(ADD_URL, data={**VALID, "description": entered})

        assert_saved_redirect(response)
        assert expenses()[0][4] == stored

    @pytest.mark.parametrize(
        "entered, stored",
        [
            ("0.01", 0.01),
            ("0.006", 0.01),
            ("12.346", 12.35),
            ("19.994", 19.99),
            ("7", 7.0),
            ("1e2", 100.0),
            ("1000000", 1000000.0),
        ],
    )
    def test_post_amount_is_stored_rounded_to_two_decimals(
        self, client, user_id, entered, stored
    ):
        response = client.post(ADD_URL, data={**VALID, "amount": entered})

        assert_saved_redirect(response)
        assert expenses()[0][1] == stored

    @pytest.mark.parametrize("category", CATEGORIES)
    def test_post_each_category_is_accepted_and_totalled(
        self, client, user_id, category
    ):
        response = client.post(ADD_URL, data={**VALID, "category": category})

        assert_saved_redirect(response)
        assert expenses()[0][2] == category
        assert view_profile(client).categories[category] == pytest.approx(42.5)

    @pytest.mark.parametrize(
        "entered",
        [
            "1999-12-31",
            "2024-02-29",
            (date.today() + timedelta(days=400)).isoformat(),
        ],
        ids=["past", "leap-day", "future"],
    )
    def test_post_past_and_future_dates_are_allowed(self, client, user_id, entered):
        response = client.post(ADD_URL, data={**VALID, "date": entered})

        assert_saved_redirect(response)
        assert expenses()[0][3] == entered

    @pytest.mark.skipif(
        sys.version_info < (3, 11),
        reason="date.fromisoformat reads only YYYY-MM-DD before Python 3.11",
    )
    def test_post_compact_iso_date_is_stored_in_isoformat(self, client, user_id):
        response = client.post(ADD_URL, data={**VALID, "date": "20260310"})

        assert_saved_redirect(response)
        assert expenses()[0][3] == "2026-03-10"

    def test_post_expense_older_than_newest_ten_counts_but_is_not_listed(
        self, client, user_id
    ):
        for day in range(1, 11):
            db.create_expense(user_id, 1.0, "Bills", f"2026-04-{day:02d}", "newer")

        client.post(
            ADD_URL, data={**VALID, "date": "2020-01-01", "description": "very-old"}
        )
        profile = view_profile(client)

        assert profile.total == pytest.approx(52.5)
        assert profile.count == 11
        assert profile.categories["Food"] == pytest.approx(42.5)
        assert len(profile.page.data_rows) == 10
        assert "very-old" not in profile.page.text

    @pytest.mark.parametrize(
        "text",
        ["'; DROP TABLE expenses; --", "a' OR '1'='1", 'He said "hi" & left'],
        ids=["sql-drop", "sql-or", "quotes"],
    )
    def test_post_special_characters_in_description_are_stored_as_text(
        self, client, user_id, text
    ):
        response = client.post(ADD_URL, data={**VALID, "description": text})

        assert_saved_redirect(response)
        assert expenses() == [(user_id, 42.5, "Food", "2026-03-10", text)]

    def test_post_html_in_description_is_escaped_on_profile(self, client, user_id):
        text = "<script>alert(1)</script>"

        client.post(ADD_URL, data={**VALID, "description": text})
        html = client.get("/profile").get_data(as_text=True)

        assert text not in html, "The description must be escaped"
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


# ------------------------------------------------------------------ #
# Data isolation                                                      #
# ------------------------------------------------------------------ #

class TestIsolation:
    def test_post_ignores_user_id_from_form_and_url(self, client, user_id):
        other = make_user("bob@example.com", "Bob")

        response = client.post(
            f"{ADD_URL}?user_id={other}", data={**VALID, "user_id": other}
        )

        assert_saved_redirect(response)
        assert [row[0] for row in expenses()] == [user_id]

    def test_another_user_does_not_see_the_new_expense(self, app, client, user_id):
        make_user("bob@example.com", "Bob")
        client.post(ADD_URL, data={**VALID, "description": "alice-only"})
        other_client = app.test_client()
        log_in(other_client, "bob@example.com")

        profile = view_profile(other_client)

        assert "alice-only" not in profile.page.text
        assert profile.total == 0
        assert profile.count == 0


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

class TestValidation:
    @pytest.mark.parametrize(
        "amount",
        [
            "", "   ", "0", "0.00", "-0", "-5", "-0.01", "0.004", "abc", "12,50",
            "₹5", "1; DROP TABLE expenses", "nan", "NaN", "inf", "-inf",
            "Infinity", "1e400",
        ],
    )
    def test_post_bad_amount_is_rejected(self, client, user_id, amount):
        assert_rejected(client.post(ADD_URL, data={**VALID, "amount": amount}))

    @pytest.mark.parametrize(
        "category",
        ["", "Groceries", "food", "FOOD", "Food' OR '1'='1", "x" * 2000],
        ids=["empty", "unknown", "lowercase", "uppercase", "sql", "very-long"],
    )
    def test_post_bad_category_is_rejected(self, client, user_id, category):
        assert_rejected(client.post(ADD_URL, data={**VALID, "category": category}))

    @pytest.mark.parametrize(
        "value",
        [
            "", "abc", "2026-13-01", "2026-02-30", "2025-02-29", "10-03-2026",
            "2026/03/10", "2026-03-10T10:00:00", "2026-03-10' OR '1'='1",
        ],
    )
    def test_post_bad_date_is_rejected(self, client, user_id, value):
        assert_rejected(client.post(ADD_URL, data={**VALID, "date": value}))

    @pytest.mark.parametrize("length", [201, 5000])
    def test_post_too_long_description_is_rejected(self, client, user_id, length):
        data = {**VALID, "description": "z" * length}

        assert_rejected(client.post(ADD_URL, data=data))

    @pytest.mark.parametrize("field", ["amount", "category", "date"])
    def test_post_missing_required_field_is_rejected(self, client, user_id, field):
        data = {key: value for key, value in VALID.items() if key != field}

        assert_rejected(client.post(ADD_URL, data=data))

    def test_post_everything_invalid_shows_only_one_error(self, client, user_id):
        data = {
            "amount": "abc",
            "category": "nope",
            "date": "nope",
            "description": "z" * 201,
        }

        assert_rejected(client.post(ADD_URL, data=data))

    @pytest.mark.parametrize(
        "bad",
        [
            {"amount": "-5"},
            {"category": ""},
            {"date": ""},
            {"description": "z" * 201},
        ],
        ids=["amount", "category", "date", "description"],
    )
    def test_post_invalid_keeps_entered_values(self, client, user_id, bad):
        data = {**VALID, **bad}

        page = assert_rejected(client.post(ADD_URL, data=data))

        assert input_value(page, "amount") == data["amount"]
        assert selected_category(page) == data["category"]
        assert input_value(page, "date") == data["date"]
        assert input_value(page, "description") == data["description"]

    def test_post_invalid_keeps_special_characters_escaped(self, client, user_id):
        text = '"><script>alert(1)</script> & more'
        data = {**VALID, "amount": "0", "description": text}

        response = client.post(ADD_URL, data=data)
        page = assert_rejected(response)

        assert input_value(page, "description") == text, "Kept exactly as entered"
        assert "<script>alert(1)</script>" not in response.get_data(as_text=True)


# ------------------------------------------------------------------ #
# Database helper                                                     #
# ------------------------------------------------------------------ #

class TestCreateExpense:
    def test_create_expense_inserts_one_row_and_returns_its_id(self):
        uid = make_user()

        new_id = db.create_expense(uid, 9.99, "Health", "2026-03-10", "Pharmacy")

        rows = query(
            "SELECT id, user_id, amount, category, date, description FROM expenses"
        )
        assert rows == [(new_id, uid, 9.99, "Health", "2026-03-10", "Pharmacy")]

    def test_create_expense_description_defaults_to_null(self):
        uid = make_user()

        db.create_expense(uid, 5.0, "Other", "2026-03-10")

        assert expenses() == [(uid, 5.0, "Other", "2026-03-10", None)]

    def test_create_expense_returns_a_new_id_each_time(self):
        uid = make_user()

        first = db.create_expense(uid, 1.0, "Food", "2026-03-10")
        second = db.create_expense(uid, 1.0, "Food", "2026-03-10")

        assert first != second
        assert query("SELECT id FROM expenses ORDER BY id") == [(first,), (second,)]

    def test_create_expense_closes_its_connection(self, monkeypatch):
        uid = make_user()
        real_connect = sqlite3.connect
        opened = []

        def tracking_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            opened.append(conn)
            return conn

        monkeypatch.setattr(sqlite3, "connect", tracking_connect)
        db.create_expense(uid, 1.0, "Food", "2026-03-10")

        assert opened, "Expected the helper to open a connection"
        for conn in opened:
            # A closed sqlite3 connection refuses any further statement.
            with pytest.raises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")


# ------------------------------------------------------------------ #
# Styling                                                             #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("filename", ["add_expense.css", "profile.css"])
def test_feature_css_has_no_hardcoded_hex_colours(filename):
    css_path = ROOT / "static" / "css" / filename
    css = re.sub(r"/\*.*?\*/", "", css_path.read_text(encoding="utf-8"), flags=re.S)

    # Only look at property values, so id selectors are not mistaken for colours.
    hex_values = re.findall(r":[^;{}]*(#[0-9a-fA-F]{3,8})\b[^;{}]*[;}]", css)

    assert hex_values == [], f"Use CSS variables instead of {hex_values}"
