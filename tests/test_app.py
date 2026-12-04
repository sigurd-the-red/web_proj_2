"""Smoke tests for accounts, characters, campaigns, the live feed, roll pages and the URL wiring.

Dice, presence, notes, the feed and login have their own files; shared helpers are in helpers.py.
"""

from app.extensions import db
from app.models import Campaign, CampaignMembership, Character, RollRecord, User
from helpers import PASSWORD, invite_code, make_session, register


def test_public_pages_load(client):
    assert client.get("/").status_code == 200
    assert client.get("/mechanics").status_code == 200
    assert client.get("/map").status_code == 200


def test_registration_and_dashboard(client):
    response = register(client, "solara")
    assert response.status_code == 200
    assert b"Welcome" in response.data or b"dashboard" in response.data.lower()
    assert client.get("/dashboard").status_code == 200


def test_campaign_form_and_character_list_templates_load(client):
    register(client, "solara")
    campaign_form = client.get("/campaigns/new")
    character_list = client.get("/characters")

    assert campaign_form.status_code == 200
    assert character_list.status_code == 200


def test_owner_can_create_campaign_and_character(client, app):
    register(client, "solara")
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
    register(client, "storyteller")
    client.post(
        "/campaigns/new",
        data={"name": "The East Burns", "setting_location": "The East", "description": "A campaign."},
    )
    with app.app_context():
        campaign = Campaign.query.filter_by(name="The East Burns").one()
        invite_code = campaign.invite_code
    client.post("/logout")
    register(client, "player")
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
    register(client, "solara")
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
    register(client, "owner")
    client.post("/campaigns/new", data={"name": "Private chronicle", "setting_location": "Creation"})
    with app.app_context():
        campaign = Campaign.query.filter_by(name="Private chronicle").one()
        campaign_id = campaign.id
    client.post("/logout")
    register(client, "outsider")
    response = client.get(f"/campaigns/{campaign_id}")
    assert response.status_code == 403
    assert b"Forbidden" in response.data


def test_character_player_name_is_always_the_logged_in_user(client, app):
    register(client, "solara")
    payload = valid_character_payload("Forged Name")
    payload["player_name"] = "someone else"  # a tampered request must be ignored
    assert client.post("/characters/new", data=payload).status_code == 302
    with app.app_context():
        character = Character.query.filter_by(name="Forged Name").one()
        assert character.player_name == "solara"
        character_id = character.id
    payload["player_name"] = "another attempt"
    assert client.post(f"/characters/{character_id}/edit", data=payload).status_code == 302
    with app.app_context():
        assert db.session.get(Character, character_id).player_name == "solara"
    import re

    html = client.get("/characters/new").get_data(as_text=True)
    assert re.search(r'"player_name":\s*"solara"', html)  # prefilled for the builder script


def test_updates_feed_reports_rolls_notes_and_roster(client, app):
    register(client, "teller")
    campaign_id, session_id = make_session(client, app, "Feed chronicle")
    code = invite_code(app, campaign_id)
    feed_url = f"/campaigns/{campaign_id}/updates"
    scope = {"panels": "roster,rolls,notes", "session": session_id}

    # A page opened now has nothing stale.
    cursor = client.get(feed_url, query_string=scope).get_json()["cursor"]
    quiet = client.get(feed_url, query_string={**scope, "after": cursor}).get_json()
    assert quiet["panels"] == {}

    # A new note refreshes only the notes panel.
    client.post(f"/sessions/{session_id}", data={"content": "The gate was open.", "visibility": "party"})
    feed = client.get(feed_url, query_string={**scope, "after": cursor}).get_json()
    assert list(feed["panels"]) == ["notes"]
    assert "The gate was open." in feed["panels"]["notes"]
    cursor = feed["cursor"]

    # A note posted by the page's script (fetch) answers with JSON instead of a redirect.
    response = client.post(
        f"/sessions/{session_id}", data={"content": "Second note", "visibility": "party"},
        headers={"X-Requested-With": "fetch"},
    )
    assert response.get_json() == {"ok": True}
    bad = client.post(f"/sessions/{session_id}", data={"content": "", "visibility": "party"}, headers={"X-Requested-With": "fetch"})
    assert bad.status_code == 400 and bad.get_json()["error"]
    cursor = client.get(feed_url, query_string={**scope, "after": cursor}).get_json()["cursor"]

    # Entering the Session screen and rolling refresh the active list and the roll history.
    client.get(f"/sessions/{session_id}/live")
    client.post(f"/sessions/{session_id}/roll", data={"pool": 3, "difficulty": 1, "roll_type": "standard"})
    feed = client.get(feed_url, query_string={**scope, "panels": "active,rolls", "after": cursor}).get_json()
    assert set(feed["panels"]) == {"active", "rolls"}
    assert "d10 vs difficulty 1" in feed["panels"]["rolls"]
    cursor = feed["cursor"]

    # A player joining the campaign refreshes the roster for the storyteller.
    client.post("/logout")
    register(client, "player")
    client.post("/campaigns/join", data={"invite_code": code, "character_id": 0})
    client.post("/logout")
    client.post("/login", data={"identity": "teller", "password": PASSWORD})
    feed = client.get(feed_url, query_string={**scope, "after": cursor}).get_json()
    assert "player" in feed["panels"]["roster"]
    assert feed["counts"]["roster"] == 2
    cursor = feed["cursor"]

    # ... and so does the storyteller removing them again.
    with app.app_context():
        player_id = User.query.filter_by(username="player").one().id
    client.post(f"/campaigns/{campaign_id}/members/{player_id}/remove")
    feed = client.get(feed_url, query_string={**scope, "after": cursor}).get_json()
    assert feed["counts"]["roster"] == 1


def test_roll_history_is_paginated(client, app):
    register(client, "pager")
    campaign_id, session_id = make_session(client, app, "Paged chronicle")
    with app.app_context():
        for _ in range(45):
            db.session.add(
                RollRecord(
                    campaign_id=campaign_id, session_id=session_id, pool=1, difficulty=1,
                    roll_type="standard", dice=[7], successes=1, succeeded=True,
                )
            )
        db.session.commit()

    # 45 rolls at 20 per page: pages 1 and 2 are full, page 3 (the newest) holds the last 5.
    newest = client.get(f"/sessions/{session_id}/rolls").get_json()
    assert (newest["page"], newest["pages"]) == (3, 3)
    assert newest["html"].count("live-row") == 5
    first = client.get(f"/sessions/{session_id}/rolls", query_string={"page": 1}).get_json()
    assert first["page"] == 1 and first["html"].count("live-row") == 20
    assert client.get(f"/sessions/{session_id}/rolls", query_string={"page": 99}).get_json()["page"] == 3

    # The live screen and the live feed open on the newest page unless another one is asked for.
    live = client.get(f"/sessions/{session_id}/live").get_data(as_text=True)
    assert 'data-page="3"' in live
    assert 'data-page="1"' in client.get(f"/sessions/{session_id}/live", query_string={"rolls_page": 1}).get_data(as_text=True)
    feed_url = f"/campaigns/{campaign_id}/updates"
    scope = {"panels": "rolls", "session": session_id, "after": 10**9}  # a cursor from the future refreshes everything
    assert 'data-page="3"' in client.get(feed_url, query_string=scope).get_json()["panels"]["rolls"]
    assert 'data-page="1"' in client.get(feed_url, query_string={**scope, "rolls_page": 1}).get_json()["panels"]["rolls"]


def test_roll_history_page_window():
    from app.realtime import page_window

    assert page_window(1, 1) == [1]
    assert page_window(5, 5) == [5, 4, 3, 2, 1]
    assert page_window(1, 10) == [10, None, 3, 2, 1]
    assert page_window(6, 12) == [12, None, 8, 7, 6, 5, 4, None, 1]
    assert page_window(10, 10) == [10, 9, 8, None, 1]


def test_blueprints_are_registered(app):
    assert set(app.blueprints) == {"main", "auth", "characters", "campaigns", "sessions"}
    endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}
    assert not {name for name in endpoints if name != "static" and "." not in name}, "every view belongs to a blueprint"


def test_every_url_for_in_templates_and_code_resolves_to_a_real_endpoint(app):
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent / "app"
    endpoints = {rule.endpoint for rule in app.url_map.iter_rules()}
    pattern = re.compile(r"""url_for\(\s*['"]([\w.]+)['"]""")
    found = {}
    for path in [*root.rglob("*.html"), *root.rglob("*.py")]:
        for name in pattern.findall(path.read_text(encoding="utf-8")):
            found.setdefault(name, path.name)
    missing = {name: where for name, where in found.items() if name not in endpoints}
    assert not missing, f"url_for() points to unknown endpoints: {missing}"


def test_login_required_redirects_to_the_auth_login_page(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/login")
