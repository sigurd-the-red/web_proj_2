"""Sessions: schedule, notes, the live Session screen, dice rolls and presence."""

from datetime import timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .. import events
from ..access import campaign_membership, require_storyteller
from ..extensions import db
from ..forms import DiceRollForm, SessionForm, SessionNoteForm
from ..models import SessionNote, SessionPresence, SessionRecord
from ..realtime import (
    active_members,
    is_active,
    perform_roll,
    rolls_context,
    serialize_roll,
    touch_presence,
    visible_notes,
)

bp = Blueprint("sessions", __name__)


def _local_to_utc(value):
    if value is None:
        return None
    local_zone = ZoneInfo(current_app.config.get("TIMEZONE", "America/Sao_Paulo"))
    return value.replace(tzinfo=local_zone).astimezone(timezone.utc).replace(tzinfo=None)


@bp.route("/campaigns/<int:campaign_id>/sessions/new", methods=["POST"])
@login_required
def create(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    form = SessionForm()
    if form.validate_on_submit():
        session_record = SessionRecord(
            campaign=campaign,
            created_by_id=current_user.id,
            title=form.title.data.strip(),
            scheduled_at=_local_to_utc(form.scheduled_at.data),
            summary=form.summary.data or "",
        )
        db.session.add(session_record)
        db.session.commit()
        current_app.logger.info("Session created: session_id=%s campaign_id=%s", session_record.id, campaign.id)
        flash("The next session has been added to the chronicle.", "success")
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                flash(error, "warning")
    return redirect(url_for("campaigns.detail", campaign_id=campaign.id))


@bp.route("/sessions/<int:session_id>", methods=["GET", "POST"])
@login_required
def detail(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = campaign_membership(session_record.campaign_id)
    note_form = SessionNoteForm()
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    if note_form.validate_on_submit():
        visibility = note_form.visibility.data
        if not membership.is_storyteller:
            visibility = "party"
        note = SessionNote(
            session=session_record,
            author_id=current_user.id,
            content=note_form.content.data.strip(),
            visibility=visibility,
        )
        db.session.add(note)
        events.bus.publish(events.NOTES, campaign_id=campaign.id, session_id=session_record.id)
        db.session.commit()
        current_app.logger.info("Session note added: session_id=%s user_id=%s", session_record.id, current_user.id)
        if wants_json:  # submitted by the page's script: it refreshes the list itself
            return jsonify({"ok": True})
        flash("Your note has been added.", "success")
        return redirect(url_for("sessions.detail", session_id=session_record.id))
    if wants_json and request.method == "POST":
        problems = [message for messages in note_form.errors.values() for message in messages]
        return jsonify({"error": " ".join(problems) or "The note could not be saved."}), 400

    cursor = events.latest_change_id()  # read before the panels so no change slips between them
    notes = visible_notes(session_record, membership)
    return render_template(
        "sessions/detail.html",
        session_record=session_record,
        campaign=campaign,
        membership=membership,
        note_form=note_form,
        notes=notes,
        cursor=cursor,
        **rolls_context(session_record, request.args.get("rolls_page", type=int)),
    )


@bp.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@login_required
def edit(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = campaign_membership(session_record.campaign_id)
    require_storyteller(membership)
    form = SessionForm(obj=session_record)
    if request.method == "GET" and session_record.scheduled_at:
        utc_value = session_record.scheduled_at.replace(tzinfo=timezone.utc)
        form.scheduled_at.data = utc_value.astimezone(ZoneInfo(current_app.config.get("TIMEZONE", "America/Sao_Paulo"))).replace(tzinfo=None)
    if form.validate_on_submit():
        session_record.title = form.title.data.strip()
        session_record.scheduled_at = _local_to_utc(form.scheduled_at.data)
        session_record.summary = form.summary.data or ""
        db.session.commit()
        current_app.logger.info("Session updated: session_id=%s campaign_id=%s", session_record.id, campaign.id)
        flash("Session updated.", "success")
        return redirect(url_for("sessions.detail", session_id=session_record.id))
    return render_template("sessions/form.html", form=form, session_record=session_record, campaign=campaign)


@bp.route("/sessions/<int:session_id>/delete", methods=["POST"])
@login_required
def delete(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = campaign_membership(session_record.campaign_id)
    require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(session_record)
    db.session.commit()
    current_app.logger.warning("Session deleted: session_id=%s campaign_id=%s user_id=%s", session_id, campaign_id, current_user.id)
    flash("Session and its notes/roll history were deleted.", "info")
    return redirect(url_for("campaigns.detail", campaign_id=campaign_id))


@bp.route("/notes/<int:note_id>/edit", methods=["GET", "POST"])
@login_required
def edit_note(note_id):
    note = db.get_or_404(SessionNote, note_id)
    session_record = note.session
    campaign, membership = campaign_membership(session_record.campaign_id)
    if note.author_id != current_user.id and not membership.is_storyteller:
        abort(403)
    form = SessionNoteForm(obj=note)
    if form.validate_on_submit():
        note.content = form.content.data.strip()
        note.visibility = form.visibility.data if membership.is_storyteller else "party"
        events.bus.publish(events.NOTES, campaign_id=campaign.id, session_id=session_record.id)
        db.session.commit()
        flash("Session note updated.", "success")
        return redirect(url_for("sessions.detail", session_id=session_record.id))
    return render_template("sessions/note_form.html", form=form, note=note, campaign=campaign, session_record=session_record, membership=membership)


@bp.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    note = db.get_or_404(SessionNote, note_id)
    session_id = note.session_id
    campaign, membership = campaign_membership(note.session.campaign_id)
    if note.author_id != current_user.id and not membership.is_storyteller:
        abort(403)
    db.session.delete(note)
    events.bus.publish(events.NOTES, campaign_id=campaign.id, session_id=session_id)
    db.session.commit()
    current_app.logger.info("Session note deleted: note_id=%s user_id=%s", note_id, current_user.id)
    flash("Session note deleted.", "info")
    return redirect(url_for("sessions.detail", session_id=session_id))


@bp.route("/sessions/<int:session_id>/live")
@login_required
def live(session_id):
    """The live Session screen: shows who is present and lets present members roll dice."""
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = campaign_membership(session_record.campaign_id)
    touch_presence(session_record)
    cursor = events.latest_change_id()  # read before the panels so no change slips between them
    active = active_members(session_record, campaign)
    return render_template(
        "sessions/live.html",
        session_record=session_record,
        campaign=campaign,
        membership=membership,
        roll_form=DiceRollForm(),
        active=active,
        cursor=cursor,
        **rolls_context(session_record, request.args.get("rolls_page", type=int)),
    )


@bp.route("/sessions/<int:session_id>/rolls")
@login_required
def rolls(session_id):
    """One page of the roll history as HTML, so the page can switch pages without reloading."""
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign_membership(session_record.campaign_id)
    context = rolls_context(session_record, request.args.get("page", type=int))
    response = jsonify(
        {"html": render_template("sessions/_rolls.html", **context), "page": context["page"], "pages": context["pages"]}
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/sessions/<int:session_id>/live/leave", methods=["POST"])
@login_required
def live_leave(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign_membership(session_record.campaign_id)
    removed = SessionPresence.query.filter_by(session_id=session_record.id, user_id=current_user.id).delete()
    if removed:
        events.bus.publish(events.PRESENCE, campaign_id=session_record.campaign_id, session_id=session_record.id)
    db.session.commit()
    return ("", 204)


@bp.route("/sessions/<int:session_id>/roll", methods=["POST"])
@login_required
def roll(session_id):
    """Roll dice in a Session. Only campaign members currently active in the Session may roll."""
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, _membership = campaign_membership(session_record.campaign_id)
    if not is_active(session_record, current_user.id):
        return jsonify({"error": "Join the Session screen before rolling."}), 403
    form = DiceRollForm()
    if not form.validate_on_submit():
        return jsonify({"error": "Check the dice pool (0–50) and difficulty (1–10)."}), 400
    record = perform_roll(form, campaign, session_record=session_record)
    touch_presence(session_record)
    return jsonify({"roll": serialize_roll(record)})


@bp.route("/sessions/<int:session_id>/status", methods=["POST"])
@login_required
def toggle_status(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = campaign_membership(session_record.campaign_id)
    require_storyteller(membership)
    session_record.status = "completed" if session_record.status == "planned" else "planned"
    db.session.commit()
    current_app.logger.info("Session status changed: session_id=%s status=%s", session_record.id, session_record.status)
    flash("Session status updated.", "success")
    return redirect(url_for("sessions.detail", session_id=session_record.id))
