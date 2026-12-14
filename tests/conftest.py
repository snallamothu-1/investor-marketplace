"""Shared pytest setup.

Tests never use the real database: DATABASE_URL is blanked before the app
loads .env (values already in the environment win), and the app gets a
FakeStore. The opt-in Neon check in test_neon_integration.py reads .env
itself.
"""

import os

import pytest

os.environ["DATABASE_URL"] = ""
os.environ["SECRET_KEY"] = "test-only-secret-key"
for name in ("VERCEL", "VERCEL_ENV", "SESSION_COOKIE_SECURE", "FLASK_DEBUG"):
    os.environ.pop(name, None)

from app import create_app  # noqa: E402  (must come after the environment is set)
from tests.fakes import FakeStore  # noqa: E402


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def app(store):
    app = create_app(store=store)
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    """A test browser for the real app, using the real dataset and a fake shortlist store."""
    return app.test_client()
