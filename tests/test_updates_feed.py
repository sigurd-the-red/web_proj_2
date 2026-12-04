"""GET /campaigns/<id>/updates: cursors, panel selection, scoping, privacy and access control."""

import pytest

from app.extensions import db
from app.models import RollRecord, SessionRecord
from helpers import (
    enter_live,
    feed,
    make_outsider,
    make_session,
    note_id,
    post_note,
    present_usernames,
    roll,
    user_id,
)

FUTURE = 10**9  # a cursor newer than any stored event: the server refreshes every requested panel


def cursor_of(client, campaign_id):
    return feed(client, campaign_id, panels="roster").get_json()["cursor"]


def add_second_session(app, table, title="Second"):
    table.teller.post(f"/campaigns/{table.campaign_id}/sessions/new", data={"title": title})
    with app.app_context():
        return SessionRecord.query.filter_by(campaign_id=table.campaign_id, title=title).one().id


def test_feed_without_a_cursor_reports_nothing_stale(table):
    response = feed(table.teller, table.campaign_id, panels="roster,rolls,notes,active", session=table.session_id)
    payload = response.get_json()
    assert payload["panels"] == {} and payload["counts"] == {}
    assert isinstance(payload["cursor"], int)
    assert response.headers["Cache-Control"] == "no-store"


def test_feed_without_panels_reports_nothing_even_with_a_cursor(table):
    assert feed(table.teller, table.campaign_id, after=0).get_json()["panels"] == {}


def test_unknown_panels_are_ignored(table):
    assert feed(table.teller, table.campaign_id, panels="bogus", after=FUTURE).get_json()["panels"] == {}
    mixed = feed(table.teller, table.campaign_id, panels="bogus,roster,roster", after=FUTURE).get_json()
    assert list(mixed["panels"]) == ["roster"]


def test_session_panels_need_a_session(table):
    payload = feed(table.teller, table.campaign_id, panels="rolls,notes,active", after=FUTURE).get_json()
    assert payload["panels"] == {}
    payload = feed(table.teller, table.campaign_id, panels="roster,rolls", after=FUTURE).get_json()
    assert list(payload["panels"]) == ["roster"]


def test_a_cursor_from_the_future_refreshes_every_requested_panel(table):
    payload = feed(
        table.teller, table.campaign_id, panels="roster,rolls,notes,active", session=table.session_id, after=FUTURE
    ).get_json()
    assert set(payload["panels"]) == {"roster", "rolls", "notes", "active"}
    assert payload["counts"]["roster"] == 2
    assert payload["counts"]["active"] == 0
    assert "counts" in payload and "rolls" not in payload["counts"]


def test_session_must_exist_and_belong_to_the_campaign(app, table):
    other_campaign_id, other_session_id = make_session(table.teller, app, "Another chronicle")
    assert feed(table.teller, table.campaign_id, panels="notes", session=99999).status_code == 404
    assert feed(table.teller, table.campaign_id, panels="notes", session=other_session_id).status_code == 404
    assert feed(table.teller, other_campaign_id, panels="notes", session=other_session_id).status_code == 200


def test_heartbeat_marks_the_caller_present_without_duplicates(app, table):
    assert present_usernames(app, table.session_id) == []
    for _ in range(3):
        response = feed(table.player, table.campaign_id, panels="active", session=table.session_id, heartbeat=1)
        assert response.status_code == 200
    assert present_usernames(app, table.session_id) == ["player"]


def test_polling_without_a_heartbeat_or_a_session_does_not_mark_presence(app, table):
    feed(table.player, table.campaign_id, panels="active", session=table.session_id)
    feed(table.player, table.campaign_id, panels="roster", heartbeat=1)
    assert present_usernames(app, table.session_id) == []


def test_rolls_are_scoped_to_their_session(app, table):
    second_id = add_second_session(app, table)
    enter_live(table.teller, session_id=table.session_id)
    cursor = cursor_of(table.teller, table.campaign_id)
    assert roll(table.teller, table.session_id).status_code == 200
    first = feed(table.teller, table.campaign_id, panels="rolls", session=table.session_id, after=cursor).get_json()
    second = feed(table.teller, table.campaign_id, panels="rolls", session=second_id, after=cursor).get_json()
    assert list(first["panels"]) == ["rolls"]
    assert second["panels"] == {}


def test_events_are_scoped_to_their_campaign(app, table):
    _other_campaign_id, other_session_id = make_session(table.teller, app, "Other chronicle")
    enter_live(table.teller, session_id=other_session_id)
    cursor = cursor_of(table.teller, table.campaign_id)
    assert roll(table.teller, other_session_id).status_code == 200
    quiet = feed(table.teller, table.campaign_id, panels="roster,rolls,notes", session=table.session_id, after=cursor)
    assert quiet.get_json()["panels"] == {}


def test_a_panel_is_only_stale_for_its_own_topic(table):
    cursor = cursor_of(table.teller, table.campaign_id)
    post_note(table.teller, table.session_id, "Only notes changed.")
    payload = feed(
        table.teller, table.campaign_id, panels="roster,rolls,notes,active", session=table.session_id, after=cursor
    ).get_json()
    assert list(payload["panels"]) == ["notes"]
    assert payload["cursor"] > cursor
    # Having seen the new cursor, the page is quiet again.
    again = feed(
        table.teller, table.campaign_id, panels="roster,rolls,notes,active", session=table.session_id, after=payload["cursor"]
    ).get_json()
    assert again["panels"] == {}


def test_roster_panel_follows_players_leaving(table):
    cursor = cursor_of(table.teller, table.campaign_id)
    assert table.player.post(f"/campaigns/{table.campaign_id}/leave").status_code == 302
    payload = feed(table.teller, table.campaign_id, panels="roster", after=cursor).get_json()
    assert payload["counts"]["roster"] == 1
    assert "<strong>player</strong>" not in payload["panels"]["roster"]
    assert "<strong>teller</strong>" in payload["panels"]["roster"]


def test_active_panel_follows_the_live_screen(app, table):
    cursor = cursor_of(table.teller, table.campaign_id)
    enter_live(table.teller, table.player, session_id=table.session_id)
    payload = feed(table.teller, table.campaign_id, panels="active", session=table.session_id, after=cursor).get_json()
    assert payload["counts"]["active"] == 2
    assert "<strong>teller (you)</strong>" in payload["panels"]["active"]
    assert "<strong>player</strong>" in payload["panels"]["active"]


def test_private_notes_reach_the_storyteller_but_not_players(table):
    post_note(table.teller, table.session_id, "Only the GM knows.", visibility="gm")
    post_note(table.teller, table.session_id, "Everyone may read this.", visibility="party")
    params = {"panels": "notes", "session": table.session_id, "after": 0}
    teller_html = feed(table.teller, table.campaign_id, **params).get_json()["panels"]["notes"]
    player_html = feed(table.player, table.campaign_id, **params).get_json()["panels"]["notes"]
    assert "Only the GM knows." in teller_html and "Everyone may read this." in teller_html
    assert "Everyone may read this." in player_html and "Only the GM knows." not in player_html


def test_note_edits_and_deletions_refresh_the_notes_panel(app, table):
    post_note(table.player, table.session_id, "First draft.")
    pk = note_id(app, "First draft.")
    cursor = cursor_of(table.teller, table.campaign_id)
    table.player.post(f"/notes/{pk}/edit", data={"content": "Second draft.", "visibility": "party"})
    edited = feed(table.teller, table.campaign_id, panels="notes", session=table.session_id, after=cursor).get_json()
    assert "Second draft." in edited["panels"]["notes"]
    table.player.post(f"/notes/{pk}/delete")
    deleted = feed(table.teller, table.campaign_id, panels="notes", session=table.session_id, after=edited["cursor"]).get_json()
    assert "Second draft." not in deleted["panels"]["notes"]
    assert "No notes are visible yet." in deleted["panels"]["notes"]


@pytest.mark.parametrize("who", ["outsider", "anonymous"])
def test_feed_requires_login_and_membership(app, table, who):
    if who == "outsider":
        client, expected = make_outsider(app), 403
    else:
        client, expected = app.test_client(), 302
    response = feed(client, table.campaign_id, panels="roster", after=0)
    assert response.status_code == expected
    if who == "anonymous":
        assert response.headers["Location"].startswith("/login")


def test_removed_members_lose_access_to_the_feed(app, table):
    assert feed(table.player, table.campaign_id, panels="roster").status_code == 200
    table.teller.post(f"/campaigns/{table.campaign_id}/members/{user_id(app, 'player')}/remove")
    assert feed(table.player, table.campaign_id, panels="roster").status_code == 403


def test_unknown_campaign_is_404(table):
    assert feed(table.teller, 99999, panels="roster").status_code == 404


def test_feed_is_get_only(table):
    assert table.teller.post(f"/campaigns/{table.campaign_id}/updates").status_code == 405


def test_rolls_page_parameter_is_honoured(app, table):
    with app.app_context():
        for _ in range(25):
            db.session.add(
                RollRecord(
                    campaign_id=table.campaign_id, session_id=table.session_id, pool=1, difficulty=1,
                    roll_type="standard", dice=[7], successes=1, succeeded=True,
                )
            )
        db.session.commit()
    base = {"panels": "rolls", "session": table.session_id, "after": FUTURE}
    assert 'data-page="2"' in feed(table.teller, table.campaign_id, **base).get_json()["panels"]["rolls"]
    assert 'data-page="1"' in feed(table.teller, table.campaign_id, **base, rolls_page=1).get_json()["panels"]["rolls"]
