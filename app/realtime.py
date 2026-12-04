"""Live-session support: dice rolls, presence heartbeat, roll pagination and live panels.

Used by the ``sessions`` blueprint (the live screen) and by the ``campaigns`` blueprint
(the change feed that open pages poll).
"""

import secrets
from datetime import timedelta, timezone

from flask import abort, current_app, render_template
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from . import events
from .extensions import db
from .models import RollRecord, SessionPresence, User, utcnow


def perform_roll(form, campaign, session_record=None):
    """Roll d10s; ``difficulty`` is the number each die is compared with.

    A die above the difficulty is a success (green), equal to it is a tie (yellow) and
    below it is a failure (red). Only dice above the difficulty count as successes.
    """
    pool = form.pool.data
    difficulty = form.difficulty.data
    roll_type = form.roll_type.data
    dice = [secrets.randbelow(10) + 1 for _ in range(pool)]
    successes = sum(1 if die == 10 and roll_type == "damage" else 2 if die == 10 else 1 for die in dice if die > difficulty)
    is_botch = successes == 0 and 1 in dice
    succeeded = successes > 0
    record = RollRecord(
        campaign=campaign,
        session=session_record,
        user_id=current_user.id,
        pool=pool,
        difficulty=difficulty,
        roll_type=roll_type,
        dice=dice,
        successes=successes,
        is_botch=is_botch,
        succeeded=succeeded,
    )
    db.session.add(record)
    if session_record is not None:
        events.bus.publish(events.ROLLS, campaign_id=campaign.id, session_id=session_record.id)
    db.session.commit()
    current_app.logger.info(
        "Dice roll: roll_id=%s campaign_id=%s user_id=%s pool=%s successes=%s botch=%s",
        record.id, campaign.id, current_user.id, pool, successes, is_botch
    )
    return record


PRESENCE_WINDOW = timedelta(seconds=30)


def touch_presence(session_record):
    """Mark the current user as active on this Session (creates or refreshes the row).

    Publishes a ``presence`` event when somebody enters the Session screen, and also when
    other members are found to have silently gone away (closed laptop, lost connection),
    so every open screen drops them from the list.
    """
    for _attempt in range(2):
        now = utcnow()
        cutoff = now - PRESENCE_WINDOW
        reaped = SessionPresence.query.filter(
            SessionPresence.session_id == session_record.id,
            SessionPresence.last_seen < cutoff,
            SessionPresence.user_id != current_user.id,
        ).delete(synchronize_session=False)
        presence = SessionPresence.query.filter_by(session_id=session_record.id, user_id=current_user.id).first()
        entered = presence is None or presence.last_seen < cutoff
        if presence is None:
            presence = SessionPresence(session_id=session_record.id, user_id=current_user.id)
            db.session.add(presence)
        presence.last_seen = now
        if reaped or entered:
            events.bus.publish(events.PRESENCE, campaign_id=session_record.campaign_id, session_id=session_record.id)
        try:
            db.session.commit()
            return presence
        except IntegrityError:
            db.session.rollback()
    abort(500)


def is_active(session_record, user_id):
    cutoff = utcnow() - PRESENCE_WINDOW
    return (
        SessionPresence.query.filter(
            SessionPresence.session_id == session_record.id,
            SessionPresence.user_id == user_id,
            SessionPresence.last_seen >= cutoff,
        ).first()
        is not None
    )


def serialize_roll(roll):
    return {
        "id": roll.id,
        "username": roll.user.username if roll.user else "Former member",
        "pool": roll.pool,
        "difficulty": roll.difficulty,
        "roll_type": roll.roll_type,
        "dice": roll.dice,
        "successes": roll.successes,
        "is_botch": roll.is_botch,
        "succeeded": roll.succeeded,
        "created_at": roll.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


def active_members(session_record, campaign):
    """Campaign members whose Session screen has sent a heartbeat recently."""
    cutoff = utcnow() - PRESENCE_WINDOW
    presences = (
        SessionPresence.query.join(User, User.id == SessionPresence.user_id)
        .filter(SessionPresence.session_id == session_record.id, SessionPresence.last_seen >= cutoff)
        .order_by(User.username)
        .all()
    )
    memberships = {m.user_id: m for m in campaign.memberships}
    active = []
    for presence in presences:
        member = memberships.get(presence.user_id)
        if member is None:  # no longer part of the campaign
            continue
        active.append(
            {
                "user_id": presence.user_id,
                "username": presence.user.username,
                "role": member.role,
                "character": member.character.name if member.character else None,
            }
        )
    return active


ROLLS_PER_PAGE = 20


def page_window(page, pages):
    """Page numbers to show, highest first: last, ..., page+2 .. page-2, ..., 1.

    ``None`` stands for a run of hidden pages (rendered as an ellipsis). A gap that hides a
    single page shows that page instead, since an ellipsis would save no space.
    """
    shown = {1, pages} | {n for n in range(page - 2, page + 3) if 1 <= n <= pages}
    ordered = sorted(shown, reverse=True)
    window = []
    for index, number in enumerate(ordered):
        if index:
            gap = ordered[index - 1] - number
            if gap == 2:
                window.append(number + 1)
            elif gap > 2:
                window.append(None)
        window.append(number)
    return window


def rolls_context(session_record, page=None):
    """One page of the session's roll history.

    Pages are chronological (page 1 holds the first ``ROLLS_PER_PAGE`` rolls), so a full page
    never changes once the next one starts. ``page=None`` means the newest page. Inside a
    page the newest roll comes first.
    """
    base = RollRecord.query.filter_by(session_id=session_record.id)
    pages = max(1, -(-base.count() // ROLLS_PER_PAGE))
    page = pages if page is None else min(max(page, 1), pages)
    rolls = (
        base.order_by(RollRecord.created_at.asc(), RollRecord.id.asc())
        .offset((page - 1) * ROLLS_PER_PAGE)
        .limit(ROLLS_PER_PAGE)
        .all()
    )
    rolls.reverse()
    return {"rolls": rolls, "page": page, "pages": pages, "page_links": page_window(page, pages)}


def visible_notes(session_record, membership):
    return [
        note for note in session_record.notes
        if note.visibility == "party" or membership.is_storyteller or note.author_id == current_user.id
    ]


# Live panels: which events make each panel stale. Panels are the "observers" of the
# change feed; the browser asks for panels by name and gets fresh HTML for those that changed.
PANEL_TOPICS = {
    "roster": {events.ROSTER},
    "active": {events.PRESENCE, events.ROSTER},
    "rolls": {events.ROLLS},
    "notes": {events.NOTES},
}
SESSION_PANELS = {"active", "rolls", "notes"}


def render_panel(name, campaign, membership, session_record, rolls_page=None):
    """Return ``(html, count)`` for a panel; ``count`` feeds badges such as "Active users 3"."""
    if name == "roster":
        count = len(campaign.memberships)
        return render_template("campaigns/_roster.html", campaign=campaign, membership=membership), count
    if name == "active":
        active = active_members(session_record, campaign)
        return render_template("sessions/_active.html", active=active), len(active)
    if name == "rolls":
        return render_template("sessions/_rolls.html", **rolls_context(session_record, rolls_page)), None
    if name == "notes":
        notes = visible_notes(session_record, membership)
        return render_template("sessions/_notes.html", notes=notes, membership=membership), None
    return None, None
