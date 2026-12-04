"""Helper functions shared by the test modules (``tests/`` is on ``sys.path``, so ``import helpers`` works)."""

from datetime import timedelta
from types import SimpleNamespace

from app.extensions import db
from app.models import Campaign, ChangeEvent, SessionNote, SessionPresence, SessionRecord, User, utcnow

PASSWORD = "radiant-password"


def register(client, username, email=None):
    return client.post(
        "/register",
        data={
            "username": username,
            "email": email or f"{username}@example.com",
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        },
        follow_redirects=True,
    )


def make_session(client, app, name, title="Opening"):
    """Create a campaign (the client's user becomes Storyteller) with one session; return both ids."""
    client.post("/campaigns/new", data={"name": name, "setting_location": "Creation"})
    with app.app_context():
        campaign_id = Campaign.query.filter_by(name=name).one().id
    client.post(f"/campaigns/{campaign_id}/sessions/new", data={"title": title})
    with app.app_context():
        session_id = SessionRecord.query.filter_by(campaign_id=campaign_id, title=title).one().id
    return campaign_id, session_id


def invite_code(app, campaign_id):
    with app.app_context():
        return db.session.get(Campaign, campaign_id).invite_code


def user_id(app, username):
    with app.app_context():
        return User.query.filter_by(username=username).one().id


def build_table(app, name="Test table"):
    teller, player = app.test_client(), app.test_client()
    register(teller, "teller")
    register(player, "player")
    campaign_id, session_id = make_session(teller, app, name)
    code = invite_code(app, campaign_id)
    player.post("/campaigns/join", data={"invite_code": code, "character_id": 0})
    return SimpleNamespace(teller=teller, player=player, campaign_id=campaign_id, session_id=session_id, code=code)


def add_player(app, table, username):
    """Register another user and join them to the table's campaign; return their client."""
    other = app.test_client()
    register(other, username)
    other.post("/campaigns/join", data={"invite_code": table.code, "character_id": 0})
    return other


def make_outsider(app, username="outsider"):
    """A signed-in user who belongs to no campaign."""
    other = app.test_client()
    register(other, username)
    return other


def enter_live(*clients, session_id):
    for client in clients:
        assert client.get(f"/sessions/{session_id}/live").status_code == 200


def event_count(app, topic, campaign_id=None, session_id=None):
    with app.app_context():
        query = ChangeEvent.query.filter_by(topic=topic)
        if campaign_id is not None:
            query = query.filter_by(campaign_id=campaign_id)
        if session_id is not None:
            query = query.filter_by(session_id=session_id)
        return query.count()


def present_usernames(app, session_id):
    with app.app_context():
        rows = (
            db.session.query(User.username)
            .join(SessionPresence, SessionPresence.user_id == User.id)
            .filter(SessionPresence.session_id == session_id)
            .order_by(User.username)
            .all()
        )
        return [row[0] for row in rows]


def age_presence(app, session_id, username, seconds=120):
    """Pretend ``username`` last sent a heartbeat ``seconds`` ago (the presence window is 30 s)."""
    with app.app_context():
        row = SessionPresence.query.filter_by(session_id=session_id, user_id=User.query.filter_by(username=username).one().id).one()
        row.last_seen = utcnow() - timedelta(seconds=seconds)
        db.session.commit()


def last_seen(app, session_id, username):
    with app.app_context():
        uid = User.query.filter_by(username=username).one().id
        return SessionPresence.query.filter_by(session_id=session_id, user_id=uid).one().last_seen


def post_note(client, session_id, content, visibility="party", **kwargs):
    return client.post(f"/sessions/{session_id}", data={"content": content, "visibility": visibility}, **kwargs)


def note_id(app, content):
    with app.app_context():
        return SessionNote.query.filter_by(content=content).one().id


def note_state(app, note_pk):
    """``(content, visibility)`` of a note, or ``None`` if it no longer exists."""
    with app.app_context():
        note = db.session.get(SessionNote, note_pk)
        return None if note is None else (note.content, note.visibility)


def roll(client, session_id, pool=3, difficulty=1, roll_type="standard"):
    return client.post(
        f"/sessions/{session_id}/roll", data={"pool": pool, "difficulty": difficulty, "roll_type": roll_type}
    )


def force_dice(monkeypatch, *faces):
    """Make the next rolls show exactly these d10 faces (``randbelow(10)`` returns face - 1)."""
    import app.realtime as realtime

    values = iter([face - 1 for face in faces])
    monkeypatch.setattr(realtime.secrets, "randbelow", lambda _n: next(values))


def feed(client, campaign_id, **params):
    return client.get(f"/campaigns/{campaign_id}/updates", query_string=params)
