"""Presence on the live Session screen: heartbeat, expiry, reaping, leaving and the active panel."""

from datetime import timedelta

from app.models import SessionRecord, utcnow
from helpers import (
    age_presence,
    enter_live,
    event_count,
    feed,
    last_seen,
    make_outsider,
    present_usernames,
    user_id,
)

FUTURE = 10**9


def active_panel(client, table, session_id=None):
    return feed(
        client, table.campaign_id, panels="active", session=session_id or table.session_id, after=FUTURE
    ).get_json()


def test_opening_the_live_screen_records_presence_and_publishes_an_event(app, table):
    assert present_usernames(app, table.session_id) == []
    enter_live(table.teller, session_id=table.session_id)
    assert present_usernames(app, table.session_id) == ["teller"]
    assert event_count(app, "presence", session_id=table.session_id) == 1
    enter_live(table.player, session_id=table.session_id)
    assert present_usernames(app, table.session_id) == ["player", "teller"]
    assert event_count(app, "presence", session_id=table.session_id) == 2


def test_reloading_inside_the_window_is_quiet(app, table):
    enter_live(table.teller, session_id=table.session_id)
    before = event_count(app, "presence")
    first_seen = last_seen(app, table.session_id, "teller")
    enter_live(table.teller, table.teller, session_id=table.session_id)
    assert event_count(app, "presence") == before
    assert present_usernames(app, table.session_id) == ["teller"]
    assert last_seen(app, table.session_id, "teller") >= first_seen


def test_coming_back_after_the_window_publishes_a_new_entry(app, table):
    enter_live(table.teller, session_id=table.session_id)
    before = event_count(app, "presence")
    age_presence(app, table.session_id, "teller", seconds=120)
    enter_live(table.teller, session_id=table.session_id)
    assert event_count(app, "presence") == before + 1
    assert present_usernames(app, table.session_id) == ["teller"]  # refreshed, not duplicated


def test_members_who_vanished_are_dropped_when_someone_else_enters(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    before = event_count(app, "presence")
    age_presence(app, table.session_id, "player", seconds=120)  # closed laptop: no leave request ever came
    enter_live(table.teller, session_id=table.session_id)
    assert present_usernames(app, table.session_id) == ["teller"]
    assert event_count(app, "presence") == before + 1


def test_expired_presence_is_hidden_from_the_active_panel_even_before_it_is_dropped(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    assert active_panel(table.teller, table)["counts"]["active"] == 2
    age_presence(app, table.session_id, "player", seconds=120)
    payload = active_panel(table.teller, table)
    assert payload["counts"]["active"] == 1
    assert "<strong>player</strong>" not in payload["panels"]["active"]
    assert present_usernames(app, table.session_id) == ["player", "teller"]  # no heartbeat has reaped it yet


def test_presence_just_inside_the_window_still_counts(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    age_presence(app, table.session_id, "player", seconds=20)
    assert active_panel(table.teller, table)["counts"]["active"] == 2


def test_active_panel_shows_roles_and_you_marker(table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    html = active_panel(table.player, table)["panels"]["active"]
    assert "<strong>player (you)</strong>" in html and "<strong>teller</strong>" in html
    assert "Storyteller" in html and "Player" in html


def test_empty_screen_says_nobody_is_here(table):
    payload = active_panel(table.teller, table)
    assert payload["counts"]["active"] == 0
    assert "Nobody is here yet." in payload["panels"]["active"]


def test_removed_members_are_not_listed_as_active(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    table.teller.post(f"/campaigns/{table.campaign_id}/members/{user_id(app, 'player')}/remove")
    payload = active_panel(table.teller, table)
    assert payload["counts"]["active"] == 1
    assert "<strong>player</strong>" not in payload["panels"]["active"]


def test_heartbeat_through_the_feed_extends_presence(app, table):
    enter_live(table.player, session_id=table.session_id)
    age_presence(app, table.session_id, "player", seconds=20)
    response = feed(table.player, table.campaign_id, panels="active", session=table.session_id, heartbeat=1)
    assert response.status_code == 200
    assert last_seen(app, table.session_id, "player") > utcnow() - timedelta(seconds=5)
    assert present_usernames(app, table.session_id) == ["player"]


def test_presence_is_tracked_per_session(app, table):
    table.teller.post(f"/campaigns/{table.campaign_id}/sessions/new", data={"title": "Second"})
    with app.app_context():
        second_id = SessionRecord.query.filter_by(title="Second").one().id
    enter_live(table.teller, session_id=table.session_id)
    assert present_usernames(app, table.session_id) == ["teller"]
    assert present_usernames(app, second_id) == []
    assert active_panel(table.teller, table, session_id=second_id)["counts"]["active"] == 0


def test_leaving_removes_only_the_callers_presence_and_publishes(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    before = event_count(app, "presence")
    response = table.player.post(f"/sessions/{table.session_id}/live/leave")
    assert response.status_code == 204 and response.data == b""
    assert present_usernames(app, table.session_id) == ["teller"]
    assert event_count(app, "presence") == before + 1


def test_leaving_when_not_present_is_harmless_and_silent(app, table):
    enter_live(table.teller, session_id=table.session_id)
    before = event_count(app, "presence")
    assert table.player.post(f"/sessions/{table.session_id}/live/leave").status_code == 204
    assert present_usernames(app, table.session_id) == ["teller"]
    assert event_count(app, "presence") == before


def test_leave_requires_membership_login_and_post(app, table):
    leave = f"/sessions/{table.session_id}/live/leave"
    assert make_outsider(app).post(leave).status_code == 403
    response = app.test_client().post(leave)
    assert response.status_code == 302 and response.headers["Location"].startswith("/login")
    assert table.teller.get(leave).status_code == 405
    assert table.teller.post("/sessions/99999/live/leave").status_code == 404


def test_live_screen_requires_membership_and_login(app, table):
    live = f"/sessions/{table.session_id}/live"
    assert make_outsider(app).get(live).status_code == 403
    response = app.test_client().get(live)
    assert response.status_code == 302 and response.headers["Location"].startswith("/login")
    assert table.teller.get("/sessions/99999/live").status_code == 404
    assert present_usernames(app, table.session_id) == []


def test_removed_member_cannot_enter_the_live_screen(app, table):
    table.teller.post(f"/campaigns/{table.campaign_id}/members/{user_id(app, 'player')}/remove")
    assert table.player.get(f"/sessions/{table.session_id}/live").status_code == 403
    assert present_usernames(app, table.session_id) == []


def test_rejoining_after_leaving_works(app, table):
    enter_live(table.player, session_id=table.session_id)
    table.player.post(f"/sessions/{table.session_id}/live/leave")
    assert present_usernames(app, table.session_id) == []
    enter_live(table.player, session_id=table.session_id)
    assert present_usernames(app, table.session_id) == ["player"]


def test_deleting_the_session_clears_its_presence(app, table):
    enter_live(table.teller, table.player, session_id=table.session_id)
    assert table.teller.post(f"/sessions/{table.session_id}/delete").status_code == 302
    assert present_usernames(app, table.session_id) == []
