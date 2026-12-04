"""Session notes: who may read, write, edit and delete them."""

import pytest

from app.models import SessionNote
from helpers import add_player, event_count, make_outsider, note_id, note_state, post_note, user_id


def note_count(app):
    with app.app_context():
        return SessionNote.query.count()


def location(response):
    return response.headers["Location"]


@pytest.fixture()
def second_player(app, table):
    return add_player(app, table, "player2")


# ---- writing -----------------------------------------------------------------------------------

def test_members_can_add_party_notes(app, table):
    for client, text in ((table.teller, "From the GM."), (table.player, "From a player.")):
        response = post_note(client, table.session_id, text)
        assert response.status_code == 302 and location(response).endswith(f"/sessions/{table.session_id}")
        assert note_state(app, note_id(app, text)) == (text, "party")


def test_only_the_storyteller_can_write_private_notes(app, table):
    post_note(table.teller, table.session_id, "GM secret.", visibility="gm")
    post_note(table.player, table.session_id, "Sneaky player note.", visibility="gm")
    assert note_state(app, note_id(app, "GM secret.")) == ("GM secret.", "gm")
    assert note_state(app, note_id(app, "Sneaky player note.")) == ("Sneaky player note.", "party")


def test_note_content_is_trimmed(app, table):
    post_note(table.player, table.session_id, "   padded note   ")
    assert note_state(app, note_id(app, "padded note")) == ("padded note", "party")


@pytest.mark.parametrize("content", ["", "   ", "x" * 10001], ids=["empty", "blank", "too-long"])
def test_invalid_notes_are_rejected(app, table, content):
    response = post_note(table.player, table.session_id, content, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 400 and response.get_json()["error"]
    assert note_count(app) == 0
    # Without the script header the page is simply shown again and nothing is stored.
    assert post_note(table.player, table.session_id, content).status_code == 200
    assert note_count(app) == 0


def test_invalid_visibility_is_rejected(app, table):
    response = post_note(table.teller, table.session_id, "Odd visibility", visibility="everyone")
    assert response.status_code == 200
    assert note_count(app) == 0


def test_outsiders_cannot_read_or_write_notes(app, table):
    post_note(table.teller, table.session_id, "Members only.")
    outsider = make_outsider(app)
    assert outsider.get(f"/sessions/{table.session_id}").status_code == 403
    assert post_note(outsider, table.session_id, "Intrusion").status_code == 403
    assert note_count(app) == 1


def test_anonymous_users_are_sent_to_the_login_page(app, table):
    anonymous = app.test_client()
    for response in (anonymous.get(f"/sessions/{table.session_id}"), post_note(anonymous, table.session_id, "Hi")):
        assert response.status_code == 302 and location(response).startswith("/login")
    assert note_count(app) == 0


def test_removed_members_can_no_longer_post_notes(app, table):
    table.teller.post(f"/campaigns/{table.campaign_id}/members/{user_id(app, 'player')}/remove")
    assert post_note(table.player, table.session_id, "Still here?").status_code == 403
    assert note_count(app) == 0


# ---- reading -----------------------------------------------------------------------------------

def test_private_notes_are_hidden_from_players_on_the_session_page(table):
    post_note(table.teller, table.session_id, "Hidden from the table.", visibility="gm")
    post_note(table.player, table.session_id, "Shared with the table.")
    teller_page = table.teller.get(f"/sessions/{table.session_id}").get_data(as_text=True)
    player_page = table.player.get(f"/sessions/{table.session_id}").get_data(as_text=True)
    assert "Hidden from the table." in teller_page and "Shared with the table." in teller_page
    assert "Shared with the table." in player_page and "Hidden from the table." not in player_page


def test_other_players_cannot_read_private_notes(table, second_player):
    post_note(table.teller, table.session_id, "Plot twist.", visibility="gm")
    assert "Plot twist." not in second_player.get(f"/sessions/{table.session_id}").get_data(as_text=True)


# ---- editing -----------------------------------------------------------------------------------

def test_author_can_edit_their_own_note(app, table):
    post_note(table.player, table.session_id, "Original.")
    pk = note_id(app, "Original.")
    assert table.player.get(f"/notes/{pk}/edit").status_code == 200
    response = table.player.post(f"/notes/{pk}/edit", data={"content": "Revised.", "visibility": "party"})
    assert response.status_code == 302 and location(response).endswith(f"/sessions/{table.session_id}")
    assert note_state(app, pk) == ("Revised.", "party")


def test_player_cannot_make_their_own_note_private_by_editing(app, table):
    post_note(table.player, table.session_id, "Mine.")
    pk = note_id(app, "Mine.")
    table.player.post(f"/notes/{pk}/edit", data={"content": "Mine, edited.", "visibility": "gm"})
    assert note_state(app, pk) == ("Mine, edited.", "party")


def test_storyteller_can_edit_any_note_and_change_visibility(app, table):
    post_note(table.player, table.session_id, "Player says hi.")
    pk = note_id(app, "Player says hi.")
    response = table.teller.post(f"/notes/{pk}/edit", data={"content": "Moderated.", "visibility": "gm"})
    assert response.status_code == 302
    assert note_state(app, pk) == ("Moderated.", "gm")


def test_player_cannot_edit_the_storytellers_notes(app, table):
    post_note(table.teller, table.session_id, "GM text.")
    pk = note_id(app, "GM text.")
    assert table.player.get(f"/notes/{pk}/edit").status_code == 403
    assert table.player.post(f"/notes/{pk}/edit", data={"content": "Hacked.", "visibility": "party"}).status_code == 403
    assert note_state(app, pk) == ("GM text.", "party")


def test_player_cannot_edit_another_players_note(app, table, second_player):
    post_note(table.player, table.session_id, "Player one wrote this.")
    pk = note_id(app, "Player one wrote this.")
    assert second_player.get(f"/notes/{pk}/edit").status_code == 403
    assert second_player.post(f"/notes/{pk}/edit", data={"content": "Mine now.", "visibility": "party"}).status_code == 403
    assert note_state(app, pk) == ("Player one wrote this.", "party")


def test_outsider_cannot_edit_notes(app, table):
    post_note(table.player, table.session_id, "Guarded.")
    pk = note_id(app, "Guarded.")
    outsider = make_outsider(app)
    assert outsider.get(f"/notes/{pk}/edit").status_code == 403
    assert outsider.post(f"/notes/{pk}/edit", data={"content": "Mine.", "visibility": "party"}).status_code == 403
    assert note_state(app, pk) == ("Guarded.", "party")


def test_editing_with_empty_content_keeps_the_note(app, table):
    post_note(table.player, table.session_id, "Keep me.")
    pk = note_id(app, "Keep me.")
    response = table.player.post(f"/notes/{pk}/edit", data={"content": "  ", "visibility": "party"})
    assert response.status_code == 200
    assert note_state(app, pk) == ("Keep me.", "party")


def test_editing_requires_login_and_an_existing_note(app, table):
    post_note(table.player, table.session_id, "Exists.")
    pk = note_id(app, "Exists.")
    anonymous = app.test_client()
    response = anonymous.post(f"/notes/{pk}/edit", data={"content": "x", "visibility": "party"})
    assert response.status_code == 302 and location(response).startswith("/login")
    assert table.teller.get("/notes/99999/edit").status_code == 404


# ---- deleting ----------------------------------------------------------------------------------

def test_author_can_delete_their_own_note(app, table):
    post_note(table.player, table.session_id, "Delete me.")
    pk = note_id(app, "Delete me.")
    response = table.player.post(f"/notes/{pk}/delete")
    assert response.status_code == 302 and location(response).endswith(f"/sessions/{table.session_id}")
    assert note_state(app, pk) is None


def test_storyteller_can_delete_any_note(app, table):
    post_note(table.player, table.session_id, "Off-topic.")
    pk = note_id(app, "Off-topic.")
    assert table.teller.post(f"/notes/{pk}/delete").status_code == 302
    assert note_state(app, pk) is None


def test_player_cannot_delete_the_storytellers_notes(app, table):
    post_note(table.teller, table.session_id, "Canon.")
    pk = note_id(app, "Canon.")
    assert table.player.post(f"/notes/{pk}/delete").status_code == 403
    assert note_state(app, pk) == ("Canon.", "party")


def test_player_cannot_delete_another_players_note(app, table, second_player):
    post_note(table.player, table.session_id, "Precious.")
    pk = note_id(app, "Precious.")
    assert second_player.post(f"/notes/{pk}/delete").status_code == 403
    assert note_state(app, pk) == ("Precious.", "party")


def test_outsider_and_anonymous_cannot_delete_notes(app, table):
    post_note(table.player, table.session_id, "Safe.")
    pk = note_id(app, "Safe.")
    assert make_outsider(app).post(f"/notes/{pk}/delete").status_code == 403
    response = app.test_client().post(f"/notes/{pk}/delete")
    assert response.status_code == 302 and location(response).startswith("/login")
    assert note_state(app, pk) == ("Safe.", "party")


def test_deleting_is_post_only_and_unknown_notes_are_404(app, table):
    post_note(table.player, table.session_id, "Still here.")
    pk = note_id(app, "Still here.")
    assert table.player.get(f"/notes/{pk}/delete").status_code == 405
    assert note_state(app, pk) == ("Still here.", "party")
    assert table.teller.post("/notes/99999/delete").status_code == 404


def test_note_changes_publish_notes_events(app, table):
    before = event_count(app, "notes", session_id=table.session_id)
    post_note(table.player, table.session_id, "Event one.")
    pk = note_id(app, "Event one.")
    table.player.post(f"/notes/{pk}/edit", data={"content": "Event two.", "visibility": "party"})
    table.player.post(f"/notes/{pk}/delete")
    assert event_count(app, "notes", session_id=table.session_id) == before + 3


def test_denied_changes_publish_no_events(app, table):
    post_note(table.teller, table.session_id, "Protected.")
    pk = note_id(app, "Protected.")
    before = event_count(app, "notes")
    table.player.post(f"/notes/{pk}/edit", data={"content": "No.", "visibility": "party"})
    table.player.post(f"/notes/{pk}/delete")
    assert event_count(app, "notes") == before


def test_deleting_a_session_removes_its_notes(app, table):
    post_note(table.player, table.session_id, "Goes with the session.")
    assert table.teller.post(f"/sessions/{table.session_id}/delete").status_code == 302
    assert note_count(app) == 0
