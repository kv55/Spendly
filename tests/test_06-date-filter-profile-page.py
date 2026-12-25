"""Tests for .claude/specs/06-date-filter-profile-page.md.

The `app`, `client` and autouse `fresh_db` fixtures come from conftest.py, so
every test runs against its own temporary database.

Figures are read from the context passed to the template. Wording and form
elements that the spec names are read from the rendered HTML.
"""

import re
from collections import namedtuple
from html.parser import HTMLParser
from pathlib import Path

import pytest
from flask import template_rendered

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
NO_RANGE_MESSAGE = "No expenses in this date range."
NO_EXPENSES_MESSAGE = "No expenses yet."
PASSWORD = "password123"

# (date, amount, category, description). The amounts are powers of two, so
# every subset has a different total.
SAMPLES = (
    ("2026-03-04", 1.0, "Food", "day-before-from"),
    ("2026-03-05", 2.0, "Transport", "exactly-on-from"),
    ("2026-03-10", 4.0, "Bills", "middle-of-range"),
    ("2026-03-15", 8.0, "Health", "exactly-on-to"),
    ("2026-03-16", 16.0, "Shopping", "day-after-to"),
)
ALL_DESCRIPTIONS = {row[3] for row in SAMPLES}


# ------------------------------------------------------------------ #
# HTML parsing                                                        #
# ------------------------------------------------------------------ #

class Page(HTMLParser):
    """Collects the visible text, inputs, forms, links, buttons and rows."""

    def __init__(self, html):
        super().__init__()
        self.inputs = {}
        self.forms = []
        self.links = []  # [href, text]
        self.buttons = []
        self.data_rows = []  # text of each table row that has a <td>
        self._chunks = []
        self._skip = 0
        self._link = None
        self._button = None
        self._row = None
        self._row_has_cell = False
        self.feed(html)
        self.close()
        self.text = " ".join("".join(self._chunks).split())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "form":
            self.forms.append(attrs)
        elif tag == "input":
            if attrs.get("name"):
                self.inputs[attrs["name"]] = attrs
            if attrs.get("type") == "submit":
                self.buttons.append(attrs.get("value") or "")
        elif tag == "a":
            self._link = [attrs.get("href"), ""]
        elif tag == "button":
            self._button = ""
        elif tag == "tr":
            self._row, self._row_has_cell = [], False
        elif tag == "td":
            self._row_has_cell = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1
        elif tag == "a" and self._link is not None:
            self.links.append([self._link[0], self._link[1].strip()])
            self._link = None
        elif tag == "button" and self._button is not None:
            self.buttons.append(self._button.strip())
            self._button = None
        elif tag == "tr" and self._row is not None:
            if self._row_has_cell:
                self.data_rows.append(" ".join("".join(self._row).split()))
            self._row = None

    def handle_data(self, data):
        if self._skip:
            return
        self._chunks.append(data)
        if self._link is not None:
            self._link[1] += data
        if self._button is not None:
            self._button += data
        if self._row is not None:
            self._row.append(data + " ")


Result = namedtuple("Result", "status context page html")


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def make_user(email="alice@example.com", name="Alice"):
    return db.create_user(name, email, PASSWORD)


def add_expenses(user_id, rows):
    conn = db.get_db()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO expenses (user_id, date, amount, category, description) "
                "VALUES (?, ?, ?, ?, ?)",
                [(user_id, *row) for row in rows],
            )
    finally:
        conn.close()


def query(sql, params=()):
    conn = db.get_db()
    try:
        return [tuple(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def snapshot():
    return (
        query("SELECT * FROM users ORDER BY id"),
        query("SELECT * FROM expenses ORDER BY id"),
    )


def log_in(client, email, password=PASSWORD):
    response = client.post("/login", data={"email": email, "password": password})
    assert response.status_code == 302, "Test setup: login should succeed"


def view(app, client, url="/profile", **params):
    """GET the page and return its status, template context and parsed HTML."""
    contexts = []

    def record(sender, template, context, **extra):
        contexts.append(context)

    with template_rendered.connected_to(record, app):
        response = client.get(url, query_string=params or None)
    assert contexts, f"Expected a rendered page, got {response.status_code}"
    html = response.get_data(as_text=True)
    return Result(response.status_code, contexts[0], Page(html), html)


def descriptions(result):
    return [item["description"] for item in result.context["transactions"]]


def breakdown(result):
    return {item["name"]: item["total"] for item in result.context["categories"]}


def assert_figures(result, total, count, top, names):
    stats = result.context["stats"]
    assert stats["total"] == pytest.approx(total), "Wrong total spent"
    assert stats["count"] == count, "Wrong transaction count"
    assert stats["top_category"] == top, "Wrong top category"
    assert set(descriptions(result)) == set(names), "Wrong transactions listed"
    assert sum(breakdown(result).values()) == pytest.approx(total), (
        "Breakdown totals should add up to the total spent"
    )
    assert f"₹{total:.2f}" in result.page.text, "Total is not shown on the page"
    for name in ALL_DESCRIPTIONS:
        assert (name in result.page.text) == (name in names), (
            f"Wrong visibility on the page for {name}"
        )


def assert_unfiltered(result):
    assert_figures(result, 31.0, 5, "Shopping", ALL_DESCRIPTIONS)


def input_value(result, name):
    return result.page.inputs[name].get("value") or ""


# ------------------------------------------------------------------ #
# Fixtures                                                            #
# ------------------------------------------------------------------ #

@pytest.fixture
def user_id(client):
    """A signed-in user with no expenses."""
    uid = make_user()
    log_in(client, "alice@example.com")
    return uid


@pytest.fixture
def sample_user(user_id):
    """A signed-in user with the SAMPLES expenses."""
    add_expenses(user_id, SAMPLES)
    return user_id


@pytest.fixture
def demo(client):
    """Sign in as the seeded demo user and return the seed month (YYYY-MM)."""
    db.seed_db()
    log_in(client, "demo@spendly.com", "demo123")
    return query("SELECT MIN(date) FROM expenses")[0][0][:7]


# ------------------------------------------------------------------ #
# Auth guard                                                          #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    @pytest.mark.parametrize(
        "url",
        [
            "/profile",
            "/profile?from=2026-01-01",
            "/profile?to=2026-01-31",
            "/profile?from=2026-01-01&to=2026-01-31",
            "/profile?from=abc",
            "/profile?from=2026-02-01&to=2026-01-01",
        ],
    )
    def test_profile_signed_out_redirects_to_login(self, client, url):
        response = client.get(url)

        assert response.status_code == 302, "Signed-out visitors must be redirected"
        assert response.headers["Location"].endswith("/login"), "Expected /login"


# ------------------------------------------------------------------ #
# Demo data checks from the definition of done                        #
# ------------------------------------------------------------------ #

class TestDemoData:
    def test_profile_without_parameters_shows_all_demo_figures(self, app, client, demo):
        result = view(app, client)

        assert result.status == 200
        assert result.context["stats"]["total"] == pytest.approx(353.94)
        assert result.context["stats"]["count"] == 8
        assert result.context["stats"]["top_category"] == "Bills"
        assert len(result.context["transactions"]) == 8
        assert "₹353.94" in result.page.text

    def test_profile_first_to_tenth_of_seed_month_shows_four_expenses(
        self, app, client, demo
    ):
        result = view(app, client, **{"from": f"{demo}-01", "to": f"{demo}-10"})

        assert result.status == 200
        assert result.context["stats"]["total"] == pytest.approx(208.25)
        assert result.context["stats"]["count"] == 4
        assert result.context["stats"]["top_category"] == "Bills"
        assert sorted(descriptions(result)) == sorted(
            ["Lunch", "Fuel", "Electricity bill", "Pharmacy"]
        )
        assert sum(breakdown(result).values()) == pytest.approx(208.25)
        assert "₹208.25" in result.page.text
        assert len(result.page.data_rows) == 4, "Table should list only 4 rows"
        for hidden in ("Movie ticket", "T-shirt", "Miscellaneous", "Groceries"):
            assert hidden not in result.page.text, f"{hidden} is outside the range"


# ------------------------------------------------------------------ #
# Filtering                                                           #
# ------------------------------------------------------------------ #

class TestFiltering:
    def test_filter_both_dates_includes_both_boundaries(self, app, client, sample_user):
        result = view(app, client, **{"from": "2026-03-05", "to": "2026-03-15"})

        assert result.status == 200
        assert_figures(
            result,
            14.0,
            3,
            "Health",
            {"exactly-on-from", "middle-of-range", "exactly-on-to"},
        )

    @pytest.mark.parametrize(
        "params",
        [{"from": "2026-03-05"}, {"from": "2026-03-05", "to": ""}],
        ids=["to-absent", "to-empty"],
    )
    def test_filter_from_only_includes_that_date_onwards(
        self, app, client, sample_user, params
    ):
        result = view(app, client, **params)

        assert result.status == 200, "An empty parameter is not an error"
        assert_figures(
            result, 30.0, 4, "Shopping", ALL_DESCRIPTIONS - {"day-before-from"}
        )

    @pytest.mark.parametrize(
        "params",
        [{"to": "2026-03-15"}, {"from": "", "to": "2026-03-15"}],
        ids=["from-absent", "from-empty"],
    )
    def test_filter_to_only_includes_up_to_that_date(
        self, app, client, sample_user, params
    ):
        result = view(app, client, **params)

        assert result.status == 200, "An empty parameter is not an error"
        assert_figures(result, 15.0, 4, "Health", ALL_DESCRIPTIONS - {"day-after-to"})

    def test_filter_same_from_and_to_shows_that_day(self, app, client, sample_user):
        result = view(app, client, **{"from": "2026-03-10", "to": "2026-03-10"})

        assert result.status == 200, "Equal dates are a valid range"
        assert_figures(result, 4.0, 1, "Bills", {"middle-of-range"})

    def test_filter_both_empty_is_treated_as_no_filter(self, app, client, sample_user):
        result = view(app, client, **{"from": "", "to": ""})

        assert result.status == 200
        assert not result.context["error"]
        assert_unfiltered(result)

    def test_filter_compact_iso_date_is_normalised_before_querying(
        self, app, client, sample_user
    ):
        # date.fromisoformat accepts YYYYMMDD on Python 3.11+. The helpers must
        # receive isoformat() of the result, or the text comparison is wrong.
        result = view(app, client, **{"from": "20260305", "to": "20260315"})

        assert result.status == 200
        assert result.context["stats"]["total"] == pytest.approx(14.0)
        assert result.context["stats"]["count"] == 3

    def test_filter_breakdown_lists_all_categories_for_range(
        self, app, client, sample_user
    ):
        result = view(app, client, **{"from": "2026-03-05", "to": "2026-03-15"})

        expected = dict.fromkeys(CATEGORIES, 0)
        expected.update({"Transport": 2.0, "Bills": 4.0, "Health": 8.0})
        assert breakdown(result) == pytest.approx(expected)

    def test_filter_more_than_ten_matches_totals_all_but_lists_newest_ten(
        self, app, client, user_id
    ):
        add_expenses(
            user_id,
            [
                (f"2026-03-{day:02d}", float(day), "Food", f"item-{day:02d}")
                for day in range(1, 16)
            ]
            + [("2026-04-01", 500.0, "Bills", "outside-range")],
        )

        result = view(app, client, **{"from": "2026-03-01", "to": "2026-03-31"})

        assert result.context["stats"]["total"] == pytest.approx(120.0)
        assert result.context["stats"]["count"] == 15
        assert result.context["stats"]["top_category"] == "Food"
        assert breakdown(result)["Food"] == pytest.approx(120.0)
        assert breakdown(result)["Bills"] == 0
        assert descriptions(result) == [f"item-{day:02d}" for day in range(15, 5, -1)]
        assert len(result.page.data_rows) == 10

    def test_filter_does_not_change_account_card(self, app, client, sample_user):
        before = view(app, client)
        after = view(app, client, **{"from": "2020-01-01", "to": "2020-01-31"})

        assert after.context["user"] == before.context["user"]
        for value in ("Alice", "alice@example.com", before.context["user"]["member_since"]):
            assert value in after.page.text, f"Account card should still show {value}"


# ------------------------------------------------------------------ #
# Empty results                                                       #
# ------------------------------------------------------------------ #

class TestEmptyStates:
    def test_filter_matching_nothing_shows_zero_figures_and_message(
        self, app, client, sample_user
    ):
        result = view(app, client, **{"from": "2020-01-01", "to": "2020-01-31"})

        assert result.status == 200
        assert result.context["stats"]["total"] == 0
        assert result.context["stats"]["count"] == 0
        assert result.context["stats"]["top_category"] == "—"
        assert "—" in result.page.text
        assert breakdown(result) == dict.fromkeys(CATEGORIES, 0)
        assert result.page.text.count("₹0.00") >= 8, "Total and 7 categories"
        for category in CATEGORIES:
            assert category in result.page.text, f"Missing category {category}"
        assert NO_RANGE_MESSAGE in result.page.text
        assert NO_EXPENSES_MESSAGE not in result.page.text
        assert result.page.data_rows == [], "The message replaces the table"

    def test_profile_without_filter_and_no_expenses_shows_no_expenses_yet(
        self, app, client, user_id
    ):
        result = view(app, client)

        assert NO_EXPENSES_MESSAGE in result.page.text
        assert NO_RANGE_MESSAGE not in result.page.text

    def test_invalid_filter_and_no_expenses_shows_no_expenses_yet(
        self, app, client, user_id
    ):
        result = view(app, client, **{"from": "abc"})

        assert result.status == 400
        assert NO_EXPENSES_MESSAGE in result.page.text
        assert NO_RANGE_MESSAGE not in result.page.text


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

class TestValidation:
    @staticmethod
    def assert_rejected(result):
        assert result.status == 400, "Invalid input must return 400"
        error = result.context["error"]
        assert error, "Expected an error message"
        assert error in result.page.text, "The error must be shown on the page"
        assert_unfiltered(result)

    def test_filter_from_after_to_shows_error_and_all_expenses(
        self, app, client, sample_user
    ):
        result = view(app, client, **{"from": "2026-03-15", "to": "2026-03-05"})

        self.assert_rejected(result)

    @pytest.mark.parametrize("field", ["from", "to"])
    @pytest.mark.parametrize(
        "value",
        [
            "abc",
            "2026-13-01",
            "2026-02-30",
            "2025-02-29",
            "05-03-2026",
            "2026/03/05",
            "2026-03-05T10:00:00",
            "2026-03-05' OR '1'='1",
            "1; DROP TABLE expenses; --",
            "9" * 2000,
        ],
        ids=[
            "word",
            "bad-month",
            "bad-day",
            "non-leap-day",
            "day-first",
            "slashes",
            "datetime",
            "sql-quote",
            "sql-drop",
            "very-long",
        ],
    )
    def test_filter_unreadable_date_shows_error_and_all_expenses(
        self, app, client, sample_user, field, value
    ):
        result = view(app, client, **{field: value})

        self.assert_rejected(result)

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "abc", "to": "2026-03-05"},
            {"from": "2026-03-15", "to": "abc"},
        ],
        ids=["bad-from", "bad-to"],
    )
    def test_filter_one_bad_date_ignores_the_valid_one(
        self, app, client, sample_user, params
    ):
        result = view(app, client, **params)

        self.assert_rejected(result)

    def test_filter_valid_leap_day_is_accepted(self, app, client, sample_user):
        result = view(app, client, **{"from": "2024-02-29"})

        assert result.status == 200
        assert not result.context["error"]
        assert_unfiltered(result)


# ------------------------------------------------------------------ #
# Filter form                                                         #
# ------------------------------------------------------------------ #

class TestFilterForm:
    def test_profile_has_get_form_with_date_inputs_apply_and_clear(
        self, app, client, sample_user
    ):
        result = view(app, client)

        assert any(
            form.get("method", "get").lower() == "get"
            and form.get("action", "") in ("", "/profile")
            for form in result.page.forms
        ), "Expected a GET form that submits to /profile without JavaScript"
        for name in ("from", "to"):
            field = result.page.inputs.get(name)
            assert field is not None, f"Missing input named {name}"
            assert field.get("type") == "date"
            assert "required" not in field, "Either date may be given alone"
            assert input_value(result, name) == "", "No filter, so no value"
        assert "Apply" in result.page.buttons
        assert ["/profile", "Clear"] in result.page.links
        assert re.search(r"\bFrom\b", result.page.text)
        assert re.search(r"\bTo\b", result.page.text)

    def test_filter_card_is_below_account_card(self, app, client, sample_user):
        result = view(app, client)

        account = result.html.index("alice@example.com")
        filter_input = re.search(r"""name=["']from["']""", result.html)
        assert filter_input, "Missing the From input"
        assert account < filter_input.start(), "Filter should follow the account card"

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "2026-03-05", "to": "2026-03-15"},
            {"from": "2026-03-05"},
            {"to": "2026-03-15"},
            {"from": "2020-01-01", "to": "2020-01-31"},
        ],
        ids=["both", "from-only", "to-only", "empty-result"],
    )
    def test_applied_dates_stay_filled_in(self, app, client, sample_user, params):
        result = view(app, client, **params)

        for name in ("from", "to"):
            assert input_value(result, name) == params.get(name, "")

    def test_clear_link_returns_to_all_expenses_with_empty_inputs(
        self, app, client, sample_user
    ):
        filtered = view(app, client, **{"from": "2026-03-05", "to": "2026-03-15"})
        hrefs = [href for href, text in filtered.page.links if text == "Clear"]
        assert hrefs == ["/profile"], "Clear should link to /profile"

        cleared = view(app, client, hrefs[0])

        assert cleared.status == 200
        assert input_value(cleared, "from") == ""
        assert input_value(cleared, "to") == ""
        assert_unfiltered(cleared)


# ------------------------------------------------------------------ #
# Data isolation and side effects                                     #
# ------------------------------------------------------------------ #

class TestIsolationAndSideEffects:
    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"from": "2026-03-05", "to": "2026-03-15"},
            {"from": "2026-03-05"},
            {"to": "2026-03-15"},
            {"from": "abc"},
            {"from": "2026-03-15", "to": "2026-03-05"},
        ],
        ids=["none", "both", "from-only", "to-only", "unreadable", "reversed"],
    )
    def test_filter_never_shows_another_users_expenses(
        self, app, client, sample_user, params
    ):
        other = make_user("bob@example.com", "Bob")
        add_expenses(other, [("2026-03-10", 999.0, "Other", "bob-secret")])

        # A user_id in the query string must have no effect.
        result = view(app, client, user_id=other, **params)

        assert "bob-secret" not in result.page.text
        assert "999.00" not in result.page.text
        assert "bob-secret" not in descriptions(result)
        assert breakdown(result)["Other"] == 0

    def test_viewing_with_filters_does_not_change_the_database(
        self, app, client, sample_user
    ):
        before = snapshot()

        for params in (
            {"from": "2026-03-05", "to": "2026-03-15"},
            {"from": "2020-01-01", "to": "2020-01-31"},
            {"from": "'; DELETE FROM expenses; --"},
            {"from": "2026-03-15", "to": "2026-03-05"},
        ):
            view(app, client, **params)

        assert snapshot() == before, "Filtering must be read-only"


# ------------------------------------------------------------------ #
# Database helpers                                                    #
# ------------------------------------------------------------------ #

@pytest.fixture
def helper_user():
    uid = make_user()
    add_expenses(uid, SAMPLES)
    other = make_user("bob@example.com", "Bob")
    add_expenses(other, [("2026-03-10", 999.0, "Other", "bob-secret")])
    return uid


BOUNDS = [
    ({}, [4, 3, 2, 1, 0]),
    ({"start_date": None, "end_date": None}, [4, 3, 2, 1, 0]),
    ({"start_date": "2026-03-05"}, [4, 3, 2, 1]),
    ({"end_date": "2026-03-15"}, [3, 2, 1, 0]),
    ({"start_date": "2026-03-05", "end_date": "2026-03-15"}, [3, 2, 1]),
    ({"start_date": "2026-03-10", "end_date": "2026-03-10"}, [2]),
    ({"start_date": "2020-01-01", "end_date": "2020-01-31"}, []),
]
BOUND_IDS = ["none", "explicit-none", "start", "end", "both", "one-day", "no-match"]


class TestDatabaseHelpers:
    @pytest.mark.parametrize("bounds, indexes", BOUNDS, ids=BOUND_IDS)
    def test_get_recent_expenses_applies_inclusive_bounds(
        self, helper_user, bounds, indexes
    ):
        rows = db.get_recent_expenses(helper_user, **bounds)

        assert [row["description"] for row in rows] == [SAMPLES[i][3] for i in indexes]

    @pytest.mark.parametrize("bounds, indexes", BOUNDS, ids=BOUND_IDS)
    def test_get_category_totals_applies_inclusive_bounds(
        self, helper_user, bounds, indexes
    ):
        rows = db.get_category_totals(helper_user, **bounds)

        actual = {row["category"]: (row["total"], row["count"]) for row in rows}
        assert actual == {SAMPLES[i][2]: (SAMPLES[i][1], 1) for i in indexes}

    def test_get_recent_expenses_applies_limit_within_range(self, helper_user):
        rows = db.get_recent_expenses(
            helper_user, limit=2, start_date="2026-03-05", end_date="2026-03-15"
        )

        assert [row["description"] for row in rows] == [
            "exactly-on-to",
            "middle-of-range",
        ]

    @pytest.mark.parametrize("bound", ["start_date", "end_date"])
    def test_helpers_treat_date_argument_as_a_value_not_sql(self, helper_user, bound):
        before = snapshot()
        payload = {bound: "x' OR '1'='1'; DROP TABLE expenses; --"}

        recent = db.get_recent_expenses(helper_user, **payload)
        totals = db.get_category_totals(helper_user, **payload)

        assert "bob-secret" not in [row["description"] for row in recent]
        assert "Other" not in [row["category"] for row in totals]
        assert snapshot() == before, "The date argument must not run as SQL"


# ------------------------------------------------------------------ #
# Styling                                                             #
# ------------------------------------------------------------------ #

def test_profile_css_has_no_hardcoded_hex_colours():
    css_path = Path(__file__).resolve().parent.parent / "static" / "css" / "profile.css"
    css = re.sub(r"/\*.*?\*/", "", css_path.read_text(encoding="utf-8"), flags=re.S)

    # Only look at property values, so id selectors are not mistaken for colours.
    hex_values = re.findall(r":[^;{}]*(#[0-9a-fA-F]{3,8})\b[^;{}]*[;}]", css)

    assert hex_values == [], f"Use CSS variables instead of {hex_values}"
