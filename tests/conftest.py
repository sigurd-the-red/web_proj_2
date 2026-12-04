"""Shared pytest fixtures. Helper functions live in ``helpers.py``."""

import pytest

from app import create_app
from app.extensions import db
from helpers import build_table


@pytest.fixture()
def app():
    application = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SECRET_KEY": "test-secret",
        }
    )
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def table(app):
    """A Storyteller (``table.teller``) and one player (``table.player``) in one campaign with one session."""
    return build_table(app)
