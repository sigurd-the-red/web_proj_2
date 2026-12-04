"""Smoke tests for the main account, character, and campaign workflows."""

from app.extensions import db
from app.models import Campaign, CampaignMembership, Character, RollRecord, SessionPresence, SessionRecord, User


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


def _make_session(client, app, name):
    client.post("/campaigns/new", data={"name": name, "setting_location": "Creation"})
    with app.app_context():
        campaign_id = Campaign.query.filter_by(name=name).one().id
    client.post(f"/campaigns/{campaign_id}/sessions/new", data={"title": "Opening"})
    with app.app_context():
        session_id = SessionRecord.query.filter_by(campaign_id=campaign_id).one().id
    return campaign_id, session_id


def test_botch_and_damage_tens_count_as_one(monkeypatch, client, app):
    register(client, "roller", "roller@example.com")
    _campaign_id, session_id = _make_session(client, app, "Dice chronicle")
    import app.realtime as realtime
    # Rolling before joining the Session screen is refused.
    assert client.post(f"/sessions/{session_id}/roll", data={"pool": 1, "difficulty": 1, "roll_type": "standard"}).status_code == 403
    assert client.get(f"/sessions/{session_id}/live").status_code == 200
    values = iter([0, 5])  # d10 results 1 and 6 vs difficulty 6: below and equal => no successes, and a 1 => botch
    monkeypatch.setattr(realtime.secrets, "randbelow", lambda _n: next(values))
    assert client.post(f"/sessions/{session_id}/roll", data={"pool": 2, "difficulty": 6, "roll_type": "standard"}).status_code == 200
    with app.app_context():
        botch = RollRecord.query.order_by(RollRecord.id.desc()).first()
        assert botch.is_botch is True
        assert botch.successes == 0
        assert botch.session_id == session_id
    values = iter([9])  # a 10 on a damage roll is one success
    monkeypatch.setattr(realtime.secrets, "randbelow", lambda _n: next(values))
    client.post(f"/sessions/{session_id}/roll", data={"pool": 1, "difficulty": 1, "roll_type": "damage"})
    with app.app_context():
        damage = RollRecord.query.order_by(RollRecord.id.desc()).first()
        assert damage.dice == [10]
        assert damage.successes == 1
        assert damage.is_botch is False


def test_dice_above_difficulty_are_green_equal_yellow_below_red(monkeypatch, client, app):
    register(client, "colorist", "colorist@example.com")
    _campaign_id, session_id = _make_session(client, app, "Color chronicle")
    import app.realtime as realtime
    assert client.get(f"/sessions/{session_id}/live").status_code == 200
    values = iter([2, 4, 5, 9])  # d10 results 3, 5, 6, 10 vs difficulty 5
    monkeypatch.setattr(realtime.secrets, "randbelow", lambda _n: next(values))
    response = client.post(f"/sessions/{session_id}/roll", data={"pool": 4, "difficulty": 5, "roll_type": "standard"})
    assert response.status_code == 200
    with app.app_context():
        roll = RollRecord.query.order_by(RollRecord.id.desc()).first()
        assert roll.dice == [3, 5, 6, 10]
        assert roll.successes == 3  # the 6 counts once, the 10 counts twice; the tie (5) counts for nothing
        assert roll.succeeded is True
        assert roll.is_botch is False
    html = client.get(f"/sessions/{session_id}").get_data(as_text=True)
    assert 'class="dice fail">3<' in html
    assert 'class="dice tie">5<' in html
    assert html.count('class="dice success"') >= 2


def test_session_shows_active_members_and_blocks_outsiders(client, app):
    register(client, "teller", "teller@example.com")
    campaign_id, session_id = _make_session(client, app, "Live chronicle")
    with app.app_context():
        code = Campaign.query.get(campaign_id).invite_code
    client.get(f"/sessions/{session_id}/live")
    client.post("/logout")
    register(client, "player", "player@example.com")
    client.post("/campaigns/join", data={"invite_code": code, "character_id": 0})
    client.get(f"/sessions/{session_id}/live")
    feed = client.get(
        f"/campaigns/{campaign_id}/updates",
        query_string={"panels": "active", "session": session_id, "after": 0, "heartbeat": 1},
    ).get_json()
    assert feed["counts"]["active"] == 2
    assert "teller" in feed["panels"]["active"] and "player (you)" in feed["panels"]["active"]
    client.post(f"/sessions/{session_id}/live/leave")
    with app.app_context():
        assert SessionPresence.query.filter_by(session_id=session_id).count() == 1  # only the Storyteller remains
    client.post("/logout")
    register(client, "outsider", "outsider@example.com")
    assert client.get(f"/sessions/{session_id}/live").status_code == 403
    assert client.post(f"/sessions/{session_id}/roll", data={"pool": 1, "difficulty": 1, "roll_type": "standard"}).status_code == 403


def test_character_player_name_is_always_the_logged_in_user(client, app):
    register(client, "solara", "solara@example.com")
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
    register(client, "teller", "teller@example.com")
    campaign_id, session_id = _make_session(client, app, "Feed chronicle")
    with app.app_context():
        code = Campaign.query.get(campaign_id).invite_code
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
    register(client, "player", "player@example.com")
    client.post("/campaigns/join", data={"invite_code": code, "character_id": 0})
    client.post("/logout")
    client.post("/login", data={"identity": "teller", "password": "radiant-password"})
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


def test_private_notes_stay_private_in_the_feed(client, app):
    register(client, "teller", "teller@example.com")
    campaign_id, session_id = _make_session(client, app, "Secret chronicle")
    with app.app_context():
        code = Campaign.query.get(campaign_id).invite_code
    client.post(f"/sessions/{session_id}", data={"content": "Only the GM knows.", "visibility": "gm"})
    client.post("/logout")
    register(client, "player", "player@example.com")
    client.post("/campaigns/join", data={"invite_code": code, "character_id": 0})
    feed = client.get(
        f"/campaigns/{campaign_id}/updates", query_string={"panels": "notes", "session": session_id, "after": 0}
    ).get_json()
    assert "Only the GM knows." not in feed["panels"].get("notes", "")


def test_leaving_the_session_screen_is_published(client, app):
    register(client, "teller", "teller@example.com")
    campaign_id, session_id = _make_session(client, app, "Leaving chronicle")
    client.get(f"/sessions/{session_id}/live")
    cursor = client.get(
        f"/campaigns/{campaign_id}/updates", query_string={"panels": "active", "session": session_id}
    ).get_json()["cursor"]
    client.post(f"/sessions/{session_id}/live/leave")
    feed = client.get(
        f"/campaigns/{campaign_id}/updates", query_string={"panels": "active", "session": session_id, "after": cursor}
    ).get_json()
    assert feed["counts"]["active"] == 0


def test_updates_feed_requires_membership(client, app):
    register(client, "teller", "teller@example.com")
    campaign_id, _session_id = _make_session(client, app, "Closed chronicle")
    client.post("/logout")
    register(client, "outsider", "outsider@example.com")
    assert client.get(f"/campaigns/{campaign_id}/updates", query_string={"panels": "roster"}).status_code == 403


def test_roll_history_is_paginated(client, app):
    register(client, "pager", "pager@example.com")
    campaign_id, session_id = _make_session(client, app, "Paged chronicle")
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
        for name in pattern.findall(path.read_text()):
            found.setdefault(name, path.name)
    missing = {name: where for name, where in found.items() if name not in endpoints}
    assert not missing, f"url_for() points to unknown endpoints: {missing}"
    assert not [name for name in found if name.startswith("main.") and name not in endpoints]


def test_login_required_redirects_to_the_auth_login_page(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/login")
