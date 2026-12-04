"""Invalid and valid logins, safe redirects, logout and CSRF."""

import logging

import pytest

from app import create_app
from helpers import PASSWORD, register

MESSAGE = b"The credentials were not recognized."


@pytest.fixture()
def account(client):
    """A registered user who is then signed out."""
    register(client, "solara", "solara@example.com")
    client.post("/logout")
    assert client.get("/dashboard").status_code == 302
    return client


def attempt(client, identity, password, **kwargs):
    return client.post("/login", data={"identity": identity, "password": password}, **kwargs)


def signed_in(client):
    return client.get("/dashboard").status_code == 200


def test_login_page_renders(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert b"Sign in" in response.data


@pytest.mark.parametrize("identity", ["solara", "SOLARA", "solara@example.com"])
def test_wrong_password_is_refused(account, identity):
    response = attempt(account, identity, "not-the-password")
    assert response.status_code == 200
    assert MESSAGE in response.data
    assert b"not-the-password" not in response.data  # the password is never echoed back
    assert not signed_in(account)


@pytest.mark.parametrize("identity", ["nobody", "nobody@example.com", "sol%ra", "solara2"])
def test_unknown_account_gets_the_same_message_as_a_wrong_password(account, identity):
    response = attempt(account, identity, PASSWORD)
    assert response.status_code == 200 and MESSAGE in response.data
    assert not signed_in(account)


@pytest.mark.parametrize(
    "identity,password",
    [("", ""), ("solara", ""), ("", PASSWORD), ("   ", PASSWORD)],
    ids=["both-empty", "no-password", "no-identity", "blank-identity"],
)
def test_missing_fields_fail_validation_without_a_credential_check(account, caplog, identity, password):
    with caplog.at_level(logging.WARNING):
        response = attempt(account, identity, password)
    assert response.status_code == 200
    assert MESSAGE not in response.data
    assert not signed_in(account)
    assert "Failed login attempt" not in caplog.text


def test_overlong_identity_is_rejected_by_the_form(account):
    response = attempt(account, "x" * 256, PASSWORD)
    assert response.status_code == 200 and MESSAGE not in response.data
    assert not signed_in(account)


def test_sql_metacharacters_in_the_identity_are_just_text(account):
    response = attempt(account, "' OR '1'='1' --", "whatever")
    assert response.status_code == 200 and MESSAGE in response.data
    assert not signed_in(account)


def test_password_is_case_sensitive(account):
    assert MESSAGE in attempt(account, "solara", PASSWORD.upper()).data
    assert not signed_in(account)


def test_failed_attempts_are_logged_without_the_password(account, caplog):
    with caplog.at_level(logging.WARNING):
        attempt(account, "solara", "super-secret-guess")
    assert "Failed login attempt for identity=solara" in caplog.text
    assert "super-secret-guess" not in caplog.text


def test_logged_identity_is_truncated(account, caplog):
    with caplog.at_level(logging.WARNING):
        attempt(account, "y" * 200, "nope")
    assert "y" * 120 in caplog.text and "y" * 121 not in caplog.text


def test_repeated_failures_do_not_lock_out_the_real_owner(account):
    for _ in range(5):
        attempt(account, "solara", "wrong")
    response = attempt(account, "solara", PASSWORD)
    assert response.status_code == 302 and response.headers["Location"].endswith("/dashboard")
    assert signed_in(account)


@pytest.mark.parametrize("identity", ["solara", "SoLaRa", "  solara  ", "solara@example.com", "SOLARA@EXAMPLE.COM"])
def test_valid_logins_by_username_or_email_ignore_case_and_padding(account, identity):
    response = attempt(account, identity, PASSWORD)
    assert response.status_code == 302 and response.headers["Location"].endswith("/dashboard")
    assert signed_in(account)


def test_successful_login_after_a_failure_works(account):
    attempt(account, "solara", "wrong")
    assert not signed_in(account)
    attempt(account, "solara", PASSWORD)
    assert signed_in(account)


def test_login_logs_the_signed_in_user_id(account, caplog):
    with caplog.at_level(logging.INFO):
        attempt(account, "solara", PASSWORD)
    assert "User signed in: user_id=" in caplog.text


def test_next_parameter_sends_the_user_to_a_local_page(account):
    response = attempt(account, "solara", PASSWORD, query_string={"next": "/characters"})
    assert response.status_code == 302 and response.headers["Location"] == "/characters"


@pytest.mark.parametrize(
    "target",
    ["https://evil.example/", "//evil.example/path", "/\\evil.example", "javascript:alert(1)", "evil.example"],
)
def test_next_parameter_never_leaves_the_site(account, target):
    response = attempt(account, "solara", PASSWORD, query_string={"next": target})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")


def test_protected_page_redirects_to_login_with_next_and_back_again(account):
    response = account.get("/characters")
    assert response.status_code == 302 and response.headers["Location"].startswith("/login")
    assert "next=" in response.headers["Location"]
    back = attempt(account, "solara", PASSWORD, query_string={"next": "/characters"})
    assert back.headers["Location"] == "/characters"
    assert account.get("/characters").status_code == 200


def test_signed_in_users_are_sent_away_from_the_login_page(account):
    attempt(account, "solara", PASSWORD)
    response = account.get("/login")
    assert response.status_code == 302 and response.headers["Location"].endswith("/dashboard")


def test_logout_ends_the_session_and_only_accepts_post(account):
    attempt(account, "solara", PASSWORD)
    assert account.get("/logout").status_code == 405
    assert signed_in(account)
    response = account.post("/logout")
    assert response.status_code == 302 and response.headers["Location"].endswith("/")
    assert not signed_in(account)


def test_logout_requires_a_session(client):
    response = client.post("/logout")
    assert response.status_code == 302 and response.headers["Location"].startswith("/login")


def test_login_form_rejects_posts_without_a_csrf_token():
    strict = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SECRET_KEY": "csrf-test-secret",
        }
    )
    response = strict.test_client().post("/login", data={"identity": "solara", "password": PASSWORD})
    assert response.status_code == 400
