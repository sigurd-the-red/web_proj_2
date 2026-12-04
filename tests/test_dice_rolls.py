"""Dice rolls: success/failure per die, botches, damage, validation, presence and permissions."""

from datetime import datetime, timedelta

import pytest

from app.models import RollRecord, SessionRecord, utcnow
from helpers import (
    age_presence,
    enter_live,
    event_count,
    force_dice,
    last_seen,
    make_outsider,
    roll,
    user_id,
)


def latest_roll(app):
    with app.app_context():
        record = RollRecord.query.order_by(RollRecord.id.desc()).first()
        return record and {
            "dice": record.dice,
            "successes": record.successes,
            "is_botch": record.is_botch,
            "succeeded": record.succeeded,
            "roll_type": record.roll_type,
            "difficulty": record.difficulty,
            "pool": record.pool,
            "user_id": record.user_id,
            "session_id": record.session_id,
            "campaign_id": record.campaign_id,
        }


def roll_count(app):
    with app.app_context():
        return RollRecord.query.count()


@pytest.fixture()
def live(app, table):
    """The Storyteller and the player are both on the live Session screen."""
    enter_live(table.teller, table.player, session_id=table.session_id)
    return table


# faces, difficulty, roll type -> successes, botch, succeeded
ROLL_CASES = [
    pytest.param([3, 5, 6, 10], 5, "standard", 4, False, True, id="red-equal-green-and-a-double-ten"),
    pytest.param([7, 8, 9], 6, "standard", 3, False, True, id="all-green"),
    pytest.param([10, 10], 1, "standard", 4, False, True, id="two-tens-count-four"),
    pytest.param([10], 1, "damage", 1, False, True, id="damage-ten-counts-once"),
    pytest.param([10, 9], 9, "damage", 2, False, True, id="damage-ten-and-equal-nine-count-once-each"),
    pytest.param([5, 5, 5], 5, "standard", 3, False, True, id="dice-equal-to-difficulty-are-successes"),
    pytest.param([10, 10], 10, "standard", 4, False, True, id="difficulty-ten-is-met-by-tens"),
    pytest.param([2, 3, 4], 5, "standard", 0, False, False, id="all-red-no-ones-is-a-plain-failure"),
    pytest.param([1, 5], 6, "standard", 0, True, False, id="a-one-without-successes-is-a-botch"),
    pytest.param([1, 1, 1], 1, "standard", 3, False, True, id="ones-meeting-difficulty-one-are-successes"),
    pytest.param([1, 7], 6, "standard", 1, False, True, id="a-one-with-a-success-is-not-a-botch"),
]


@pytest.mark.parametrize("faces,difficulty,roll_type,successes,botch,succeeded", ROLL_CASES)
def test_roll_outcomes(monkeypatch, app, live, faces, difficulty, roll_type, successes, botch, succeeded):
    force_dice(monkeypatch, *faces)
    response = roll(live.teller, live.session_id, pool=len(faces), difficulty=difficulty, roll_type=roll_type)
    assert response.status_code == 200
    stored = latest_roll(app)
    assert stored["dice"] == faces
    assert (stored["successes"], stored["is_botch"], stored["succeeded"]) == (successes, botch, succeeded)
    assert stored["roll_type"] == roll_type and stored["difficulty"] == difficulty and stored["pool"] == len(faces)
    returned = response.get_json()["roll"]
    assert (returned["successes"], returned["is_botch"], returned["succeeded"]) == (successes, botch, succeeded)


def test_roll_response_payload_and_history(monkeypatch, app, live):
    force_dice(monkeypatch, 4, 7, 10)
    payload = roll(live.player, live.session_id, pool=3, difficulty=5).get_json()["roll"]
    assert set(payload) == {
        "id", "username", "pool", "difficulty", "roll_type", "dice", "successes", "is_botch", "succeeded", "created_at",
    }
    assert payload["username"] == "player"
    assert payload["dice"] == [4, 7, 10]
    assert payload["successes"] == 3  # the 7 counts once and the 10 twice
    assert datetime.fromisoformat(payload["created_at"]).tzinfo is not None
    history = live.teller.get(f"/sessions/{live.session_id}/rolls").get_json()["html"]
    assert "player" in history and "3 success(es)" in history


def test_roll_is_stored_for_the_roller_session_and_campaign(app, live):
    assert roll(live.player, live.session_id, pool=4, difficulty=3).status_code == 200
    stored = latest_roll(app)
    assert stored["user_id"] == user_id(app, "player")
    assert stored["session_id"] == live.session_id
    assert stored["campaign_id"] == live.campaign_id


def test_unmocked_roll_has_one_die_per_pool_and_faces_from_one_to_ten(app, live):
    assert roll(live.teller, live.session_id, pool=50, difficulty=10).status_code == 200
    dice = latest_roll(app)["dice"]
    assert len(dice) == 50 and all(1 <= face <= 10 for face in dice)


def test_pool_zero_rolls_no_dice_and_is_never_a_botch(app, live):
    response = roll(live.teller, live.session_id, pool=0, difficulty=1)
    assert response.status_code == 200
    stored = latest_roll(app)
    assert stored["dice"] == []
    assert (stored["successes"], stored["is_botch"], stored["succeeded"]) == (0, False, False)
    history = live.teller.get(f"/sessions/{live.session_id}/rolls").get_json()["html"]
    assert "No dice rolled" in history


@pytest.mark.parametrize(
    "override",
    [
        pytest.param({"pool": 51}, id="pool-too-big"),
        pytest.param({"pool": -1}, id="pool-negative"),
        pytest.param({"pool": "abc"}, id="pool-not-a-number"),
        pytest.param({"pool": ""}, id="pool-empty"),
        pytest.param({"pool": None}, id="pool-missing"),
        pytest.param({"difficulty": 0}, id="difficulty-zero"),
        pytest.param({"difficulty": 11}, id="difficulty-too-high"),
        pytest.param({"difficulty": "x"}, id="difficulty-not-a-number"),
        pytest.param({"roll_type": "bogus"}, id="unknown-roll-type"),
    ],
)
def test_invalid_roll_is_rejected_and_not_stored(app, live, override):
    data = {"pool": 3, "difficulty": 1, "roll_type": "standard", **override}
    data = {key: value for key, value in data.items() if value is not None}
    response = live.teller.post(f"/sessions/{live.session_id}/roll", data=data)
    assert response.status_code == 400
    assert response.get_json()["error"]
    assert roll_count(app) == 0


@pytest.mark.parametrize("pool,difficulty", [(0, 1), (1, 1), (50, 10), (5, 10)])
def test_boundary_values_are_accepted(live, pool, difficulty):
    assert roll(live.teller, live.session_id, pool=pool, difficulty=difficulty).status_code == 200


def test_only_members_on_the_live_screen_may_roll(app, table):
    # Members who have not opened the live screen are refused, with a JSON error.
    refused = roll(table.player, table.session_id)
    assert refused.status_code == 403
    assert "Session screen" in refused.get_json()["error"]
    assert roll_count(app) == 0
    enter_live(table.player, session_id=table.session_id)
    assert roll(table.player, table.session_id).status_code == 200


def test_expired_presence_blocks_rolling_until_the_screen_is_reopened(app, live):
    age_presence(app, live.session_id, "player", seconds=120)
    assert roll(live.player, live.session_id).status_code == 403
    assert roll_count(app) == 0
    enter_live(live.player, session_id=live.session_id)
    assert roll(live.player, live.session_id).status_code == 200


def test_presence_in_another_session_does_not_allow_rolling(app, table):
    table.teller.post(f"/campaigns/{table.campaign_id}/sessions/new", data={"title": "Second"})
    with app.app_context():
        second_id = SessionRecord.query.filter_by(title="Second").one().id
    enter_live(table.teller, session_id=table.session_id)
    assert roll(table.teller, second_id).status_code == 403
    assert roll(table.teller, table.session_id).status_code == 200


def test_removed_member_cannot_roll(app, live):
    assert live.teller.post(f"/campaigns/{live.campaign_id}/members/{user_id(app, 'player')}/remove").status_code == 302
    assert roll(live.player, live.session_id).status_code == 403
    assert roll_count(app) == 0


def test_outsiders_and_anonymous_users_cannot_roll(app, live):
    outsider = make_outsider(app)
    assert roll(outsider, live.session_id).status_code == 403
    anonymous = app.test_client()
    response = roll(anonymous, live.session_id)
    assert response.status_code == 302 and response.headers["Location"].startswith("/login")
    assert roll_count(app) == 0


def test_roll_endpoint_is_post_only_and_unknown_session_is_404(live):
    assert live.teller.get(f"/sessions/{live.session_id}/roll").status_code == 405
    assert roll(live.teller, 99999).status_code == 404


def test_roll_publishes_a_rolls_event_for_its_session(app, live):
    before = event_count(app, "rolls", session_id=live.session_id)
    roll(live.teller, live.session_id)
    assert event_count(app, "rolls", session_id=live.session_id) == before + 1
    roll(live.player, live.session_id)
    assert event_count(app, "rolls", session_id=live.session_id) == before + 2


def test_rejected_roll_publishes_no_event(app, live):
    before = event_count(app, "rolls")
    roll(live.teller, live.session_id, pool=99)
    assert event_count(app, "rolls") == before


def test_rolling_refreshes_the_presence_heartbeat(app, live):
    age_presence(app, live.session_id, "teller", seconds=20)  # still inside the 30 s window
    assert roll(live.teller, live.session_id).status_code == 200
    assert last_seen(app, live.session_id, "teller") > utcnow() - timedelta(seconds=5)


def test_roll_history_is_shared_by_all_members(monkeypatch, live):
    force_dice(monkeypatch, 9, 2)
    roll(live.teller, live.session_id, pool=1, difficulty=5)
    roll(live.player, live.session_id, pool=1, difficulty=5)
    for member in (live.teller, live.player):
        html = member.get(f"/sessions/{live.session_id}/rolls").get_json()["html"]
        assert html.count("live-row") == 2
        assert 'class="dice success">9<' in html
        assert 'class="dice fail">2<' in html
