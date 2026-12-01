"""Smoke tests for the main account, character, and campaign workflows."""

import pytest

from app import create_app
from app.extensions import db
from app.models import Campaign, CampaignMembership, Character, RollRecord, User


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


def register(client, username="solara", email="solara@example.com"):
    return client.post(
        "/register",
        data={
            "username": username,
            "email": email,
            "password": "radiant-password",
            "confirm_password": "radiant-password",
        },
        follow_redirects=True,
    )


def test_public_pages_load(client):
    assert client.get("/").status_code == 200
    assert client.get("/mechanics").status_code == 200
    assert client.get("/map").status_code == 200


def test_registration_and_dashboard(client):
    response = register(client)
    assert response.status_code == 200
    assert b"Welcome" in response.data or b"dashboard" in response.data.lower()
    assert client.get("/dashboard").status_code == 200


def test_campaign_form_and_character_list_templates_load(client):
    register(client)
    campaign_form = client.get("/campaigns/new")
    character_list = client.get("/characters")

    assert campaign_form.status_code == 200
    assert character_list.status_code == 200


def test_login_logout(client):
    register(client)
    client.post("/logout", follow_redirects=True)
    response = client.post(
        "/login",
        data={"identity": "solara", "password": "radiant-password"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert client.get("/dashboard").status_code == 200


def test_owner_can_create_campaign_and_character(client, app):
    register(client)
    campaign_response = client.post(
        "/campaigns/new",
        data={"name": "The Sunless Throne", "setting_location": "The Imperial City", "description": "A test chronicle."},
        follow_redirects=True,
    )
    assert campaign_response.status_code == 200
    with app.app_context():
        user = User.query.filter_by(username="solara").one()
        campaign = Campaign.query.filter_by(name="The Sunless Throne").one()
        assert CampaignMembership.query.filter_by(campaign_id=campaign.id, user_id=user.id, role="storyteller").one()

        # A character sheet with 8/6/4 priorities and five Dawn caste dots.
        payload = {
            "name": "Ashen Dawn", "player_name": "solara", "caste": "Dawn",
            "concept": "Disgraced general", "nature": "Rebel", "anima": "A burning halo",
            "physical-priority": "8", "social-priority": "6", "mental-priority": "4",
            "strength": "3", "dexterity": "4", "stamina": "3",
            "charisma": "3", "manipulation": "3", "appearance": "3",
            "perception": "2", "intelligence": "2", "wits": "3",
            "archery": "1", "brawl": "1", "martial-arts": "1", "thrown": "1", "melee": "1",
            "willpower": "5", "essence": "2",
            "compassion": "1", "conviction": "1", "temperance": "1", "valor": "1",
        }
    response = client.post("/characters/new", data=payload, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        character = Character.query.filter_by(name="Ashen Dawn").one()
        assert character.sheet["attributes"]["dexterity"] == 4
        assert character.sheet["abilities"]["archery"] == 1


def test_invitation_code_join_flow(client, app):
    register(client, "storyteller", "storyteller@example.com")
    client.post(
        "/campaigns/new",
        data={"name": "The East Burns", "setting_location": "The East", "description": "A campaign."},
    )
    with app.app_context():
        campaign = Campaign.query.filter_by(name="The East Burns").one()
        invite_code = campaign.invite_code
    client.post("/logout")
    register(client, "player", "player@example.com")
    response = client.post(
        "/campaigns/join",
        data={"invite_code": invite_code, "character_id": "0"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        player = User.query.filter_by(username="player").one()
        campaign = Campaign.query.filter_by(name="The East Burns").one()
        assert CampaignMembership.query.filter_by(campaign_id=campaign.id, user_id=player.id, role="player").one()


def valid_character_payload(name="Budget Test"):
    return {
        "name": name, "player_name": "solara", "caste": "Dawn",
        "concept": "Test", "nature": "Rebel", "anima": "Sunfire",
        "physical-priority": "8", "social-priority": "6", "mental-priority": "4",
        "strength": "3", "dexterity": "4", "stamina": "3",
        "charisma": "3", "manipulation": "3", "appearance": "3",
        "perception": "2", "intelligence": "2", "wits": "3",
        "archery": "1", "brawl": "1", "martial-arts": "1", "thrown": "1", "melee": "1",
        "willpower": "5", "essence": "2",
        "compassion": "1", "conviction": "1", "temperance": "1", "valor": "1",
    }


def test_character_attribute_budget_is_rejected(client, app):
    register(client)
    payload = valid_character_payload("Over-budget")
    payload["strength"] = "5"
    payload["dexterity"] = "5"
    payload["stamina"] = "5"  # 12 spend against an 8-point priority
    response = client.post("/characters/new", data=payload, follow_redirects=True)
    assert response.status_code == 200
    assert b"exceeding the 8-point priority" in response.data
    with app.app_context():
        assert Character.query.filter_by(name="Over-budget").count() == 0


def test_non_member_gets_403_for_campaign(client, app):
    register(client, "owner", "owner@example.com")
    client.post("/campaigns/new", data={"name": "Private chronicle", "setting_location": "Creation"})
    with app.app_context():
        campaign = Campaign.query.filter_by(name="Private chronicle").one()
        campaign_id = campaign.id
    client.post("/logout")
    register(client, "outsider", "outsider@example.com")
    response = client.get(f"/campaigns/{campaign_id}")
    assert response.status_code == 403
    assert b"Forbidden" in response.data


def test_botch_and_damage_tens_count_as_one(monkeypatch, client, app):
    register(client, "roller", "roller@example.com")
    client.post("/campaigns/new", data={"name": "Dice chronicle", "setting_location": "Creation"})
    with app.app_context():
        campaign = Campaign.query.filter_by(name="Dice chronicle").one()
        campaign_id = campaign.id
    import app.routes as routes
    values = iter([0, 5])  # d10 results 1 and 6: no successes and at least one 1 => botch
    monkeypatch.setattr(routes.secrets, "randbelow", lambda _n: next(values))
    client.post(f"/campaigns/{campaign_id}/roll", data={"pool": 2, "difficulty": 1, "roll_type": "standard"})
    with app.app_context():
        botch = RollRecord.query.order_by(RollRecord.id.desc()).first()
        assert botch.is_botch is True
        assert botch.successes == 0
    values = iter([9])  # a 10 on a damage roll is one success
    monkeypatch.setattr(routes.secrets, "randbelow", lambda _n: next(values))
    client.post(f"/campaigns/{campaign_id}/roll", data={"pool": 1, "difficulty": 1, "roll_type": "damage"})
    with app.app_context():
        damage = RollRecord.query.order_by(RollRecord.id.desc()).first()
        assert damage.dice == [10]
        assert damage.successes == 1
        assert damage.is_botch is False
