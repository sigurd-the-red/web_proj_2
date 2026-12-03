"""Observer pattern for live updates.

``EventBus`` is the *subject*: routes call ``bus.publish(topic, ...)`` after changing
something (a roll, a note, a roster change, someone entering/leaving a Session) and
never need to know who is interested. Observers subscribe to topics:

* ``record_change`` persists a ``ChangeEvent`` row, which is what browsers poll
  (see ``updates`` in blueprints/campaigns.py and ``static/js/live_updates.js``,
  where the page's panels are the observers on the client side).
* ``log_change`` writes a debug line, as required by the project's logging rules.

Publishing happens *before* the route commits, so the event row and the change it
describes are stored in the same transaction.
"""

import random
from collections import defaultdict
from datetime import timedelta

from flask import current_app
from sqlalchemy import func

from .extensions import db
from .models import ChangeEvent, utcnow

ROSTER = "roster"      # someone joined / left / was removed / changed their character
NOTES = "notes"        # a session note was added, edited or deleted
ROLLS = "rolls"        # a dice roll was made in a session
PRESENCE = "presence"  # someone entered or left the live Session screen
TOPICS = (ROSTER, NOTES, ROLLS, PRESENCE)

ANY_TOPIC = "*"
EVENT_RETENTION = timedelta(days=1)


class EventBus:
    """Minimal synchronous publish/subscribe hub."""

    def __init__(self):
        self._observers = defaultdict(list)

    def subscribe(self, topic, observer):
        """Register ``observer(topic, campaign_id=..., session_id=...)``; duplicates are ignored."""
        if observer not in self._observers[topic]:
            self._observers[topic].append(observer)

    def unsubscribe(self, topic, observer):
        if observer in self._observers[topic]:
            self._observers[topic].remove(observer)

    def publish(self, topic, *, campaign_id, session_id=None):
        if topic not in TOPICS:
            raise ValueError(f"Unknown event topic: {topic!r}")
        for observer in list(self._observers[topic]) + list(self._observers[ANY_TOPIC]):
            observer(topic, campaign_id=campaign_id, session_id=session_id)


bus = EventBus()


def record_change(topic, *, campaign_id, session_id=None):
    """Observer: append the event to the change feed that open pages poll."""
    db.session.add(ChangeEvent(campaign_id=campaign_id, session_id=session_id, topic=topic))
    if random.random() < 0.04:  # occasional housekeeping so the feed stays small
        ChangeEvent.query.filter(ChangeEvent.created_at < utcnow() - EVENT_RETENTION).delete(
            synchronize_session=False
        )


def log_change(topic, *, campaign_id, session_id=None):
    """Observer: debug trace of every published event."""
    current_app.logger.debug("Event %s campaign_id=%s session_id=%s", topic, campaign_id, session_id)


def register_default_observers():
    """Idempotent, so calling it from every ``create_app`` (e.g. in tests) is safe."""
    bus.subscribe(ANY_TOPIC, record_change)
    bus.subscribe(ANY_TOPIC, log_change)


def latest_change_id():
    """Highest event id so far (0 if none); the cursor pages start polling from."""
    return db.session.query(func.max(ChangeEvent.id)).scalar() or 0
