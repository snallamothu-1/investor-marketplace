"""Shared pytest fixtures."""

import pytest

from app import create_app


@pytest.fixture
def client():
    """A test browser for the real app, using the real dataset."""
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()
