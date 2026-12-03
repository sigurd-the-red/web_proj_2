"""Campaigns: membership, Storyteller tools, NPCs, roster and the live change feed."""

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from .. import events
from ..access import campaign_membership, populate_character_choices, require_storyteller
from ..extensions import db
from ..forms import CampaignForm, CharacterSelectForm, JoinCampaignForm, NPCForm, SessionForm
from ..models import Campaign, CampaignMembership, ChangeEvent, Character, NPC, SessionRecord
from ..realtime import PANEL_TOPICS, SESSION_PANELS, render_panel, touch_presence

bp = Blueprint("campaigns", __name__)


@bp.route("/campaigns")
@login_required
def index():
    memberships = CampaignMembership.query.filter_by(user_id=current_user.id).all()
    campaign_list = [membership.campaign for membership in memberships]
    campaign_list.sort(key=lambda item: item.created_at, reverse=True)
    join_form = JoinCampaignForm()
    populate_character_choices(join_form)
    return render_template("campaigns/list.html", campaigns=campaign_list, join_form=join_form)


@bp.route("/campaigns/new", methods=["GET", "POST"])
@login_required
def new():
    form = CampaignForm()
    if form.validate_on_submit():
        campaign = Campaign(
            owner_id=current_user.id,
            name=form.name.data.strip(),
            description=form.description.data or "",
            setting_location=form.setting_location.data.strip(),
        )
        db.session.add(campaign)
        db.session.flush()
        membership = CampaignMembership(campaign=campaign, user_id=current_user.id, role="storyteller")
        db.session.add(membership)
        db.session.commit()
        current_app.logger.info("Campaign created: campaign_id=%s owner_id=%s", campaign.id, current_user.id)
        flash("Campaign created. Share its invitation code with your players.", "success")
        return redirect(url_for("campaigns.detail", campaign_id=campaign.id))
    return render_template("campaigns/form.html", form=form, campaign=None)


@bp.route("/campaigns/join", methods=["POST"])
@login_required
def join():
    form = JoinCampaignForm()
    populate_character_choices(form)
    if form.validate_on_submit():
        code = form.invite_code.data.strip().upper()
        campaign = Campaign.query.filter_by(invite_code=code).first()
        if not campaign:
            flash("That invitation code was not found.", "danger")
        elif CampaignMembership.query.filter_by(campaign_id=campaign.id, user_id=current_user.id).first():
            flash("You are already part of that campaign.", "info")
        else:
            character = None
            if form.character_id.data:
                character = Character.query.filter_by(id=form.character_id.data, owner_id=current_user.id).first()
                if character is None:
                    abort(400)
            db.session.add(
                CampaignMembership(campaign=campaign, user_id=current_user.id, character=character, role="player")
            )
            events.bus.publish(events.ROSTER, campaign_id=campaign.id)
            db.session.commit()
            current_app.logger.info("User joined campaign: campaign_id=%s user_id=%s", campaign.id, current_user.id)
            flash(f"You joined {campaign.name}.", "success")
            return redirect(url_for("campaigns.detail", campaign_id=campaign.id))
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                flash(error, "warning")
    return redirect(url_for("campaigns.index"))


@bp.route("/campaigns/<int:campaign_id>")
@login_required
def detail(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    session_form = SessionForm()
    npc_form = NPCForm()
    character_form = CharacterSelectForm()
    owned_characters = Character.query.filter_by(owner_id=current_user.id).order_by(Character.name).all()
    character_form.character_id.choices = [(0, "No character assigned")] + [
        (character.id, f"{character.name} ({character.caste})") for character in owned_characters
    ]
    if membership.character_id:
        character_form.character_id.data = membership.character_id
    cursor = events.latest_change_id()
    return render_template(
        "campaigns/detail.html",
        cursor=cursor,
        campaign=campaign,
        membership=membership,
        session_form=session_form,
        npc_form=npc_form,
        character_form=character_form,
    )


@bp.route("/campaigns/<int:campaign_id>/character", methods=["POST"])
@login_required
def update_character(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    form = CharacterSelectForm()
    owned_characters = Character.query.filter_by(owner_id=current_user.id).order_by(Character.name).all()
    form.character_id.choices = [(0, "No character assigned")] + [
        (character.id, f"{character.name} ({character.caste})") for character in owned_characters
    ]
    if form.validate_on_submit():
        character = None
        if form.character_id.data:
            character = Character.query.filter_by(
                id=form.character_id.data, owner_id=current_user.id
            ).first()
            if character is None:
                abort(400)
        membership.character = character
        events.bus.publish(events.ROSTER, campaign_id=campaign.id)
        db.session.commit()
        current_app.logger.info(
            "Campaign character assignment updated: campaign_id=%s user_id=%s character_id=%s",
            campaign.id, current_user.id, character.id if character else None
        )
        flash("Your campaign character has been updated.", "success")
    else:
        flash("Could not update the campaign character. Please select one of your own sheets.", "warning")
    return redirect(url_for("campaigns.detail", campaign_id=campaign.id))


@bp.route("/campaigns/<int:campaign_id>/edit", methods=["GET", "POST"])
@login_required
def edit(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    form = CampaignForm(obj=campaign)
    if form.validate_on_submit():
        campaign.name = form.name.data.strip()
        campaign.setting_location = form.setting_location.data.strip()
        campaign.description = form.description.data or ""
        db.session.commit()
        current_app.logger.info("Campaign updated: campaign_id=%s", campaign.id)
        flash("Campaign details updated.", "success")
        return redirect(url_for("campaigns.detail", campaign_id=campaign.id))
    return render_template("campaigns/form.html", form=form, campaign=campaign)


@bp.route("/campaigns/<int:campaign_id>/delete", methods=["POST"])
@login_required
def delete(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(campaign)
    db.session.commit()
    current_app.logger.warning("Campaign deleted: campaign_id=%s by_user_id=%s", campaign_id, current_user.id)
    flash("Campaign and its sessions were deleted.", "info")
    return redirect(url_for("campaigns.index"))


@bp.route("/campaigns/<int:campaign_id>/npcs", methods=["POST"])
@login_required
def add_npc(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    form = NPCForm()
    if form.validate_on_submit():
        npc = NPC(
            campaign=campaign,
            name=form.name.data.strip(),
            role=form.role.data or "",
            description=form.description.data or "",
        )
        db.session.add(npc)
        db.session.commit()
        current_app.logger.info("NPC added: npc_id=%s campaign_id=%s", npc.id, campaign.id)
        flash(f"{npc.name} added to the Storyteller's cast.", "success")
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                flash(error, "warning")
    return redirect(url_for("campaigns.detail", campaign_id=campaign.id))


@bp.route("/npcs/<int:npc_id>/edit", methods=["GET", "POST"])
@login_required
def edit_npc(npc_id):
    npc = db.get_or_404(NPC, npc_id)
    campaign, membership = campaign_membership(npc.campaign_id)
    require_storyteller(membership)
    form = NPCForm(obj=npc)
    if form.validate_on_submit():
        npc.name, npc.role, npc.description = form.name.data.strip(), form.role.data or "", form.description.data or ""
        db.session.commit()
        current_app.logger.info("NPC updated: npc_id=%s campaign_id=%s", npc.id, campaign.id)
        flash("NPC record updated.", "success")
        return redirect(url_for("campaigns.detail", campaign_id=campaign.id))
    return render_template("campaigns/npc_form.html", form=form, npc=npc, campaign=campaign)


@bp.route("/npcs/<int:npc_id>/delete", methods=["POST"])
@login_required
def delete_npc(npc_id):
    npc = db.get_or_404(NPC, npc_id)
    campaign, membership = campaign_membership(npc.campaign_id)
    require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(npc)
    db.session.commit()
    current_app.logger.warning("NPC deleted: npc_id=%s campaign_id=%s user_id=%s", npc_id, campaign_id, current_user.id)
    flash("NPC removed from the campaign.", "info")
    return redirect(url_for("campaigns.detail", campaign_id=campaign_id))


@bp.route("/campaigns/<int:campaign_id>/members/<int:user_id>/remove", methods=["POST"])
@login_required
def remove_member(campaign_id, user_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    target = CampaignMembership.query.filter_by(campaign_id=campaign.id, user_id=user_id).first_or_404()
    if target.is_storyteller:
        abort(400)
    db.session.delete(target)
    events.bus.publish(events.ROSTER, campaign_id=campaign.id)
    db.session.commit()
    current_app.logger.warning("Campaign member removed: campaign_id=%s target_user_id=%s actor_user_id=%s", campaign.id, user_id, current_user.id)
    flash("Player removed from the campaign.", "info")
    return redirect(url_for("campaigns.detail", campaign_id=campaign.id))


@bp.route("/campaigns/<int:campaign_id>/leave", methods=["POST"])
@login_required
def leave(campaign_id):
    campaign, membership = campaign_membership(campaign_id)
    if membership.is_storyteller:
        flash("The Storyteller cannot leave their own campaign. Delete or transfer the campaign instead.", "warning")
        return redirect(url_for("campaigns.detail", campaign_id=campaign.id))
    db.session.delete(membership)
    events.bus.publish(events.ROSTER, campaign_id=campaign.id)
    db.session.commit()
    current_app.logger.info("User left campaign: campaign_id=%s user_id=%s", campaign.id, current_user.id)
    flash("You left the campaign.", "info")
    return redirect(url_for("campaigns.index"))


@bp.route("/campaigns/<int:campaign_id>/updates")
@login_required
def updates(campaign_id):
    """Change feed polled by open pages.

    Query: ``panels`` (comma list), ``after`` (last event id the page has seen), ``session``
    (for session panels) and ``heartbeat`` (the live Session screen, which also counts as presence).
    Returns the new cursor plus fresh HTML for each requested panel that is out of date.
    """
    campaign, membership = campaign_membership(campaign_id)
    session_record = None
    session_id = request.args.get("session", type=int)
    if session_id is not None:
        session_record = db.get_or_404(SessionRecord, session_id)
        if session_record.campaign_id != campaign.id:
            abort(404)
    panels = [
        name for name in dict.fromkeys(request.args.get("panels", "").split(","))
        if name in PANEL_TOPICS and (session_record is not None or name not in SESSION_PANELS)
    ]
    if session_record is not None and request.args.get("heartbeat"):
        touch_presence(session_record)

    after = request.args.get("after", type=int)
    latest = events.latest_change_id()
    if after is None or not panels:
        stale = set()
    elif after > latest:  # the feed was reset (e.g. development database recreated): refresh everything
        stale = set(panels)
    else:
        wanted_topics = set().union(*(PANEL_TOPICS[name] for name in panels)) if panels else set()
        query = db.session.query(ChangeEvent.topic).filter(
            ChangeEvent.campaign_id == campaign.id,
            ChangeEvent.id > after,
            ChangeEvent.topic.in_(wanted_topics),
        )
        if session_record is not None:
            query = query.filter(or_(ChangeEvent.session_id.is_(None), ChangeEvent.session_id == session_record.id))
        else:
            query = query.filter(ChangeEvent.session_id.is_(None))
        changed_topics = {row[0] for row in query.distinct()}
        stale = {name for name in panels if PANEL_TOPICS[name] & changed_topics}

    rolls_page = request.args.get("rolls_page", type=int)
    html, counts = {}, {}
    for name in panels:
        if name in stale:
            html[name], count = render_panel(name, campaign, membership, session_record, rolls_page)
            if count is not None:
                counts[name] = count
    response = jsonify({"cursor": latest, "panels": html, "counts": counts})
    response.headers["Cache-Control"] = "no-store"
    return response
