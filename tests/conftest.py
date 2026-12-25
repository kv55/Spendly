"""Shared fixtures. No test may touch the real expense_tracker.db.

app.py calls init_db() and seed_db() at import time, so database.db.DB_PATH
is pointed at a temporary file below, before app is first imported.
"""

import atexit
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Make `import app` work when running plain `pytest` from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database.db  # noqa: E402

_import_dir = Path(tempfile.mkdtemp(prefix="spendly-tests-"))
atexit.register(shutil.rmtree, _import_dir, ignore_errors=True)
database.db.DB_PATH = _import_dir / "import.db"

from app import app as flask_app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Give every test its own empty database (tables only, no seed data)."""
    path = tmp_path / "test.db"
    monkeypatch.setattr(database.db, "DB_PATH", path)
    database.db.init_db()
    return path


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setitem(flask_app.config, "TESTING", True)
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()
