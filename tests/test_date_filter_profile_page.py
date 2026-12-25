"""Tests for .claude/specs/06-date-filter-profile-page.md."""

import re
import sys
from html import unescape

import pytest

import database.db
from database.db import (
    CATEGORIES,
    create_user,
    get_category_totals,
    get_recent_expenses,
)

EMAIL = "tester@example.com"
PASSWORD = "testpass123"

# (date, amount, category, description), all with fixed dates.
EXPENSES = (
    ("2026-03-01", 12.50, "Food", "Lunch"),
    ("2026-03-04", 45.00, "Transport", "Fuel"),
    ("2026-03-07", 120.75, "Bills", "Electricity bill"),
    ("2026-03-10", 30.00, "Health", "Pharmacy"),
    ("2026-03-14", 18.99, "Entertainment", "Movie ticket"),
    ("2026-03-18", 64.40, "Shopping", "T-shirt"),
    ("2026-03-22", 10.00, "Other", "Miscellaneous"),
    ("2026-03-26", 52.30, "Food", "Groceries"),
)
ALL_DESCRIPTIONS = [row[3] for row in reversed(EXPENSES)]  # newest first


# ------------------------------------------------------------------ #
# Helpers and fixtures                                                #
# ------------------------------------------------------------------ #

def add_expenses(user_id, rows):
    conn = database.db.get_db()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO expenses (user_id, date, amount, category, description) "
                "VALUES (?, ?, ?, ?, ?)",
                [(user_id, *row) for row in rows],
            )
    finally:
        conn.close()


def log_in(client, email=EMAIL):
    response = client.post("/login", data={"email": email, "password": PASSWORD})
    assert response.status_code == 302, "Expected login to succeed"


@pytest.fixture
def user_id():
    return create_user("Test User", EMAIL, PASSWORD)


@pytest.fixture
def auth_client(client, user_id):
    log_in(client)
    return client


@pytest.fixture
def seeded_client(auth_client, user_id):
    add_expenses(user_id, EXPENSES)
    return auth_client


@pytest.fixture
def other_user_id():
    """A second user with expenses on the same days as the signed-in user."""
    other = create_user("Other Person", "other@example.com", PASSWORD)
    add_expenses(
        other,
        [
            ("2026-02-15", 7000.00, "Other", "SECRET-before"),
            ("2026-03-01", 1000.00, "Food", "SECRET-first"),
            ("2026-03-10", 2000.00, "Shopping", "SECRET-tenth"),
            ("2026-03-26", 3000.00, "Health", "SECRET-last"),
            ("2026-04-15", 4000.00, "Transport", "SECRET-after"),
        ],
    )
    return other


def _text(fragment):
    return unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _input_value(html, name):
    tag = re.search(rf'<input[^>]*\bname="{name}"[^>]*>', html)
    assert tag, f"Expected an input named {name!r}"
    value = re.search(r'\bvalue="([^"]*)"', tag.group(0))
    return unescape(value.group(1)) if value else ""


class Page:
    """The parts of the rendered profile page that the spec talks about."""

    def __init__(self, response):
        self.status = response.status_code
        self.html = response.get_data(as_text=True)

        stats = [
            _text(value)
            for value in re.findall(r'<p class="profile-value">(.*?)</p>', self.html, re.S)
        ]
        assert len(stats) == 3, "Expected total, transaction count and top category"
        self.total, self.count, self.top = stats

        body = re.search(r"<tbody>(.*?)</tbody>", self.html, re.S)
        self.rows = [
            tuple(_text(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S))
            for row in re.findall(r"<tr>(.*?)</tr>", body.group(1) if body else "", re.S)
        ]
        self.descriptions = [row[1] for row in self.rows]

        self.breakdown = {
            _text(name): _text(amount)
            for name, amount in re.findall(
                r'<span>([^<]*)</span>\s*<span class="profile-amount">([^<]*)</span>',
                self.html,
            )
        }

        empty = re.search(r'<p class="profile-empty">(.*?)</p>', self.html, re.S)
        self.empty_message = _text(empty.group(1)) if empty else None

        alert = re.search(r'role="alert"[^>]*>(.*?)</', self.html, re.S)
        self.error = _text(alert.group(1)) if alert else None

        self.from_value = _input_value(self.html, "from")
        self.to_value = _input_value(self.html, "to")


def get_profile(client, **params):
    return Page(client.get("/profile", query_string=params))


def breakdown(**used):
    """All seven categories, at zero unless given."""
    return {name: f"₹{used.get(name, 0):.2f}" for name in CATEGORIES}


UNFILTERED_BREAKDOWN = breakdown(
    Food=64.80,
    Transport=45.00,
    Bills=120.75,
    Health=30.00,
    Entertainment=18.99,
    Shopping=64.40,
    Other=10.00,
)


def assert_unfiltered(page):
    assert (page.total, page.count, page.top) == ("₹353.94", "8", "Bills")
    assert page.descriptions == ALL_DESCRIPTIONS
    assert page.breakdown == UNFILTERED_BREAKDOWN


# ------------------------------------------------------------------ #
# Route tests                                                         #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    @pytest.mark.parametrize(
        "url",
        [
            "/profile",
            "/profile?from=2026-01-01",
            "/profile?to=2026-01-01",
            "/profile?from=2026-01-01&to=2026-12-31",
            "/profile?from=abc",
            "/profile?from=2026-02-01&to=2026-01-01",
        ],
    )
    def test_profile_signed_out_redirects_to_login(self, client, url):
        response = client.get(url)

        assert response.status_code == 302, "Signed-out visitors must be redirected"
        assert response.headers["Location"].endswith("/login")


class TestFilterForm:
    def test_profile_renders_get_form_with_date_inputs_and_clear_link(self, seeded_client):
        html = get_profile(seeded_client).html

        assert re.search(r'<form[^>]*method="get"', html, re.I), "Expected a GET form"
        for name in ("from", "to"):
            assert re.search(rf'<input[^>]*type="date"[^>]*name="{name}"', html)
        assert re.search(r'<button[^>]*type="submit"[^>]*>\s*Apply\s*</button>', html)
        assert re.search(r'<a[^>]*href="/profile"[^>]*>\s*Clear\s*</a>', html)

    def test_profile_no_parameters_shows_all_expenses(self, seeded_client):
        page = get_profile(seeded_client)

        assert page.status == 200
        assert_unfiltered(page)
        assert page.error is None
        assert (page.from_value, page.to_value) == ("", "")

    def test_profile_applied_dates_stay_filled_in(self, seeded_client):
        page = get_profile(seeded_client, **{"from": "2026-03-02", "to": "2026-03-20"})

        assert (page.from_value, page.to_value) == ("2026-03-02", "2026-03-20")

    def test_profile_after_clear_shows_all_expenses_and_empty_inputs(self, seeded_client):
        get_profile(seeded_client, **{"from": "2026-03-01", "to": "2026-03-10"})

        page = get_profile(seeded_client)

        assert_unfiltered(page)
        assert (page.from_value, page.to_value) == ("", "")


class TestDateRange:
    def test_range_filters_stats_table_and_breakdown_together(self, seeded_client):
        page = get_profile(seeded_client, **{"from": "2026-03-01", "to": "2026-03-10"})

        assert page.status == 200
        assert page.error is None
        assert (page.total, page.count, page.top) == ("₹208.25", "4", "Bills")
        assert page.rows == [
            ("10 Mar 2026", "Pharmacy", "Health", "₹30.00"),
            ("07 Mar 2026", "Electricity bill", "Bills", "₹120.75"),
            ("04 Mar 2026", "Fuel", "Transport", "₹45.00"),
            ("01 Mar 2026", "Lunch", "Food", "₹12.50"),
        ]
        assert page.breakdown == breakdown(
            Food=12.50, Transport=45.00, Bills=120.75, Health=30.00
        )

    @pytest.mark.parametrize(
        "start, end, total, descriptions",
        [
            pytest.param(
                "2026-03-04", "2026-03-10", "₹195.75",
                ["Pharmacy", "Electricity bill", "Fuel"],
                id="both-bounds-on-expense-dates",
            ),
            pytest.param(
                "2026-03-05", "2026-03-09", "₹120.75",
                ["Electricity bill"],
                id="neighbouring-days-excluded",
            ),
            pytest.param(
                "2026-03-07", "2026-03-07", "₹120.75",
                ["Electricity bill"],
                id="from-equals-to",
            ),
        ],
    )
    def test_range_bounds_are_inclusive(
        self, seeded_client, start, end, total, descriptions
    ):
        page = get_profile(seeded_client, **{"from": start, "to": end})

        assert page.status == 200
        assert page.error is None, "A valid range must not show an error"
        assert page.total == total
        assert page.count == str(len(descriptions))
        assert page.descriptions == descriptions

    def test_from_only_includes_that_day_and_later(self, seeded_client):
        page = get_profile(seeded_client, **{"from": "2026-03-10"})

        assert page.status == 200
        assert (page.total, page.count, page.top) == ("₹175.69", "5", "Shopping")
        assert page.descriptions == ALL_DESCRIPTIONS[:5]
        assert page.breakdown == breakdown(
            Food=52.30, Health=30.00, Entertainment=18.99, Shopping=64.40, Other=10.00
        )
        assert (page.from_value, page.to_value) == ("2026-03-10", "")

    def test_to_only_includes_that_day_and_earlier(self, seeded_client):
        page = get_profile(seeded_client, to="2026-03-10")

        assert page.status == 200
        assert (page.total, page.count, page.top) == ("₹208.25", "4", "Bills")
        assert page.descriptions == ALL_DESCRIPTIONS[-4:]
        assert page.breakdown == breakdown(
            Food=12.50, Transport=45.00, Bills=120.75, Health=30.00
        )
        assert (page.from_value, page.to_value) == ("", "2026-03-10")

    @pytest.mark.parametrize(
        "params",
        [{"from": ""}, {"to": ""}, {"from": "", "to": ""}],
        ids=["from", "to", "both"],
    )
    def test_empty_parameters_are_treated_as_not_given(self, seeded_client, params):
        page = get_profile(seeded_client, **params)

        assert page.status == 200
        assert page.error is None
        assert_unfiltered(page)

    @pytest.mark.parametrize(
        "params, count",
        [
            ({"from": "2026-03-10", "to": ""}, "5"),
            ({"from": "", "to": "2026-03-10"}, "4"),
        ],
        ids=["empty-to", "empty-from"],
    )
    def test_one_empty_parameter_still_applies_the_other(
        self, seeded_client, params, count
    ):
        page = get_profile(seeded_client, **params)

        assert page.status == 200
        assert page.error is None
        assert page.count == count

    @pytest.mark.skipif(
        sys.version_info < (3, 11),
        reason="date.fromisoformat reads the compact form from Python 3.11",
    )
    def test_compact_iso_date_is_normalised_before_filtering(self, seeded_client):
        page = get_profile(seeded_client, **{"from": "20260310", "to": "20260314"})

        assert page.status == 200
        assert page.descriptions == ["Movie ticket", "Pharmacy"]


class TestInvalidInput:
    @pytest.mark.parametrize("field", ["from", "to"])
    @pytest.mark.parametrize(
        "value",
        [
            "abc",
            "2026-13-01",
            "2026-02-30",
            "10/03/2026",
            "2026-3-1",
            " ",
            "2026-03-01' OR '1'='1",
            "9" * 2000,
        ],
        ids=[
            "text", "bad-month", "bad-day", "slashes",
            "unpadded", "space", "sql-injection", "very-long",
        ],
    )
    def test_unreadable_date_returns_400_with_unfiltered_figures(
        self, seeded_client, field, value
    ):
        page = get_profile(seeded_client, **{field: value})

        assert page.status == 400
        assert page.error, "Expected an error message"
        assert_unfiltered(page)

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "abc", "to": "2026-03-10"},
            {"from": "2026-03-10", "to": "abc"},
            {"from": "abc", "to": "xyz"},
        ],
        ids=["bad-from", "bad-to", "both-bad"],
    )
    def test_one_unreadable_date_means_no_filter_at_all(self, seeded_client, params):
        page = get_profile(seeded_client, **params)

        assert page.status == 400
        assert page.error
        assert_unfiltered(page)

    @pytest.mark.parametrize(
        "start, end",
        [("2026-03-10", "2026-03-01"), ("2026-03-02", "2026-03-01")],
        ids=["nine-days", "one-day"],
    )
    def test_from_after_to_returns_400_with_unfiltered_figures(
        self, seeded_client, start, end
    ):
        page = get_profile(seeded_client, **{"from": start, "to": end})

        assert page.status == 400
        assert page.error, "Expected an error message"
        assert_unfiltered(page)


class TestEmptyStates:
    def test_empty_range_shows_zero_figures_and_range_message(self, seeded_client):
        page = get_profile(seeded_client, **{"from": "2025-01-01", "to": "2025-01-31"})

        assert page.status == 200
        assert page.error is None
        assert (page.total, page.count, page.top) == ("₹0.00", "0", "—")
        assert page.rows == []
        assert "<table" not in page.html, "The message replaces the table"
        assert page.empty_message == "No expenses in this date range."
        assert page.breakdown == breakdown()
        assert len(page.breakdown) == 7

    @pytest.mark.parametrize(
        "params",
        [{"from": "2027-01-01"}, {"to": "2025-01-01"}],
        ids=["from-only", "to-only"],
    )
    def test_empty_one_sided_range_shows_range_message(self, seeded_client, params):
        page = get_profile(seeded_client, **params)

        assert page.empty_message == "No expenses in this date range."

    @pytest.mark.parametrize(
        "params", [{}, {"from": "", "to": ""}], ids=["none", "empty"]
    )
    def test_no_expenses_and_no_filter_shows_original_message(
        self, auth_client, params
    ):
        page = get_profile(auth_client, **params)

        assert page.status == 200
        assert page.empty_message == "No expenses yet."


class TestNewestTenLimit:
    @pytest.fixture
    def busy_client(self, auth_client, user_id):
        # In range: two large old Health rows, then ten small Food rows.
        rows = [
            ("2026-05-01", 100.00, "Health", "may-01"),
            ("2026-05-02", 200.00, "Health", "may-02"),
        ]
        rows += [
            (f"2026-05-{day:02d}", 1.00, "Food", f"may-{day:02d}")
            for day in range(3, 13)
        ]
        # Out of range and newer: enough to fill the table if the limit were
        # applied before the date filter.
        rows += [
            (f"2026-06-{day:02d}", 500.00, "Bills", f"june-{day:02d}")
            for day in range(1, 13)
        ]
        add_expenses(user_id, rows)
        return auth_client

    def test_table_lists_newest_ten_within_range(self, busy_client):
        page = get_profile(busy_client, **{"from": "2026-05-01", "to": "2026-05-31"})

        assert page.descriptions == [f"may-{day:02d}" for day in range(12, 2, -1)]

    def test_figures_cover_every_expense_in_range(self, busy_client):
        page = get_profile(busy_client, **{"from": "2026-05-01", "to": "2026-05-31"})

        assert (page.total, page.count, page.top) == ("₹310.00", "12", "Health")
        assert page.breakdown == breakdown(Health=300.00, Food=10.00)


class TestUserIsolation:
    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"from": "2026-03-01", "to": "2026-03-26"},
            {"from": "2026-03-01"},
            {"to": "2026-03-26"},
        ],
        ids=["no-filter", "both", "from-only", "to-only"],
    )
    def test_range_never_shows_another_users_expenses(
        self, seeded_client, other_user_id, params
    ):
        page = get_profile(seeded_client, **params)

        assert "SECRET" not in page.html
        assert_unfiltered(page)

    def test_range_holding_only_another_users_expenses_is_empty(
        self, seeded_client, other_user_id
    ):
        page = get_profile(seeded_client, **{"from": "2026-04-01", "to": "2026-04-30"})

        assert "SECRET" not in page.html
        assert (page.total, page.count) == ("₹0.00", "0")
        assert page.empty_message == "No expenses in this date range."

    @pytest.mark.parametrize(
        "params",
        [{"from": "abc"}, {"from": "2026-04-30", "to": "2026-04-01"}],
        ids=["unreadable", "reversed"],
    )
    def test_invalid_range_shows_only_own_figures(
        self, seeded_client, other_user_id, params
    ):
        page = get_profile(seeded_client, **params)

        assert page.status == 400
        assert "SECRET" not in page.html
        assert_unfiltered(page)

    def test_user_id_query_parameter_is_ignored(self, seeded_client, other_user_id):
        page = get_profile(seeded_client, user_id=other_user_id)

        assert "SECRET" not in page.html
        assert_unfiltered(page)


class TestAccountCard:
    @pytest.mark.parametrize(
        "params",
        [
            {"from": "2025-01-01", "to": "2025-01-31"},
            {"from": "abc"},
            {"from": "2026-03-10", "to": "2026-03-01"},
        ],
        ids=["empty-range", "unreadable", "reversed"],
    )
    def test_account_card_is_not_affected_by_filter(self, seeded_client, params):
        def card(page):
            match = re.search(
                r'<section class="profile-card profile-account">.*?</section>',
                page.html,
                re.S,
            )
            assert match, "Expected the account card"
            return match.group(0)

        before = card(get_profile(seeded_client))
        after = card(get_profile(seeded_client, **params))

        assert after == before
        assert "Test User" in after and EMAIL in after


# ------------------------------------------------------------------ #
# Database helpers                                                    #
# ------------------------------------------------------------------ #

class TestHelpers:
    @pytest.mark.parametrize(
        "bounds, expected",
        [
            ({}, ALL_DESCRIPTIONS),
            ({"start_date": None, "end_date": None}, ALL_DESCRIPTIONS),
            (
                {"start_date": "2026-03-04", "end_date": "2026-03-10"},
                ["Pharmacy", "Electricity bill", "Fuel"],
            ),
            ({"start_date": "2026-03-22"}, ["Groceries", "Miscellaneous"]),
            ({"end_date": "2026-03-04"}, ["Fuel", "Lunch"]),
        ],
        ids=["omitted", "none", "both", "start-only", "end-only"],
    )
    def test_get_recent_expenses_applies_inclusive_bounds(
        self, user_id, other_user_id, bounds, expected
    ):
        add_expenses(user_id, EXPENSES)

        rows = get_recent_expenses(user_id, **bounds)

        assert [row["description"] for row in rows] == expected

    def test_get_recent_expenses_limit_applies_within_range(self, user_id):
        add_expenses(user_id, EXPENSES)

        rows = get_recent_expenses(user_id, limit=2, end_date="2026-03-10")

        assert [row["description"] for row in rows] == ["Pharmacy", "Electricity bill"]

    @pytest.mark.parametrize(
        "bounds, expected",
        [
            (
                {"start_date": "2026-03-01", "end_date": "2026-03-01"},
                {"Food": (12.50, 1)},
            ),
            (
                {"start_date": "2026-03-22"},
                {"Other": (10.00, 1), "Food": (52.30, 1)},
            ),
            (
                {"end_date": "2026-03-04"},
                {"Food": (12.50, 1), "Transport": (45.00, 1)},
            ),
            ({"start_date": "2027-01-01"}, {}),
        ],
        ids=["single-day", "start-only", "end-only", "empty"],
    )
    def test_get_category_totals_applies_inclusive_bounds(
        self, user_id, other_user_id, bounds, expected
    ):
        add_expenses(user_id, EXPENSES)

        rows = get_category_totals(user_id, **bounds)

        actual = {row["category"]: (row["total"], row["count"]) for row in rows}
        assert actual == {
            name: (pytest.approx(total), count)
            for name, (total, count) in expected.items()
        }

    def test_get_category_totals_without_bounds_covers_all_own_expenses(
        self, user_id, other_user_id
    ):
        add_expenses(user_id, EXPENSES)

        rows = get_category_totals(user_id)

        assert sum(row["count"] for row in rows) == 8
        assert sum(row["total"] for row in rows) == pytest.approx(353.94)
