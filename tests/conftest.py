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
        }
    )
    # The app context is opened only around setup and teardown, never kept open during the
    # test: if it stayed open, Flask would reuse it (and its ``g``) for every request, and
    # Flask-Login caches the signed-in user in ``g`` - so every test client would act as
    # whichever user made the first request. Flask-SQLAlchemy keeps the in-memory SQLite
    # database alive between contexts (it uses a StaticPool for ``sqlite://``).
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def table(app):
    """A Storyteller (``table.teller``) and one player (``table.player``) in one campaign with one session."""
    return build_table(app)
