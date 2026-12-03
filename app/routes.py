"""HTTP routes and application workflows for Exalted Chronicle."""

import secrets
from urllib.parse import urlparse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_, func
from sqlalchemy.exc import IntegrityError

from . import events
from .extensions import db
from .forms import (
    CampaignForm,
    CharacterForm,
    CharacterSelectForm,
    DiceRollForm,
    JoinCampaignForm,
    LoginForm,
    NPCForm,
    RegistrationForm,
    SessionForm,
    SessionNoteForm,
)
from .models import (
    utcnow,
    Campaign,
    CampaignMembership,
    ChangeEvent,
    Character,
    NPC,
    RollRecord,
    SessionNote,
    SessionPresence,
    SessionRecord,
    User,
)

main = Blueprint("main", __name__)

ATTRIBUTE_GROUPS = {
    "physical": ["strength", "dexterity", "stamina"],
    "social": ["charisma", "manipulation", "appearance"],
    "mental": ["perception", "intelligence", "wits"],
}
ABILITY_GROUPS = {
    "Dawn": ["archery", "brawl", "martial-arts", "thrown", "melee"],
    "Zenith": ["endurance", "performance", "presence", "resistance", "survival"],
    "Twilight": ["craft", "investigation", "lore", "medicine", "occult"],
    "Night": ["athletics", "awareness", "dodge", "larceny", "stealth"],
    "Eclipse": ["bureaucracy", "linguistics", "ride", "sail", "socialize"],
}
ALL_ABILITIES = [ability for group in ABILITY_GROUPS.values() for ability in group]
VIRTUES = ["compassion", "conviction", "temperance", "valor"]


def _local_to_utc(value):
    if value is None:
        return None
    local_zone = ZoneInfo(current_app.config.get("TIMEZONE", "America/Sao_Paulo"))
    return value.replace(tzinfo=local_zone).astimezone(timezone.utc).replace(tzinfo=None)


def _int_value(formdata, key, default, minimum, maximum, errors):
    raw = formdata.get(key, str(default))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        errors.append(f"{key.replace('-', ' ').title()} must be a whole number.")
        return default
    if not minimum <= value <= maximum:
        errors.append(f"{key.replace('-', ' ').title()} must be between {minimum} and {maximum}.")
        return max(minimum, min(maximum, value))
    return value


def collect_character_sheet(formdata, caste):
    """Read the dynamic dot fields and enforce the supplied builder's point budgets."""
    errors = []
    priorities = {}
    attributes = {}
    abilities = {}
    specialties = {}
    virtues = {}

    for category in ATTRIBUTE_GROUPS:
        key = f"{category}-priority"
        priorities[category] = _int_value(formdata, key, 0, 0, 8, errors)
        if priorities[category] not in (4, 6, 8):
            errors.append(f"Choose a {category} priority of 8, 6, or 4 points.")
        spent = 0
        for attribute in ATTRIBUTE_GROUPS[category]:
            value = _int_value(formdata, attribute, 1, 1, 5, errors)
            attributes[attribute] = value
            spent += value - 1
        if spent > priorities[category]:
            errors.append(
                f"{category.title()} Attributes spend {spent} points, exceeding the {priorities[category]}-point priority."
            )

    if len(set(priorities.values())) != 3 or any(value == 0 for value in priorities.values()):
        errors.append("Physical, Social, and Mental priorities must be 8, 6, and 4, each used once.")

    favored = ABILITY_GROUPS.get(caste, [])
    ability_spent = 0
    for ability in ALL_ABILITIES:
        minimum = 1 if ability in favored else 0
        value = _int_value(formdata, ability, minimum, 0, 5, errors)
        if value < minimum:
            errors.append(f"{ability.replace('-', ' ').title()} is favored by {caste} and starts at 1 dot.")
            value = minimum
        abilities[ability] = value
        ability_spent += value - minimum
        specialty = (formdata.get(f"{ability}-specialty", "") or "").strip()
        if specialty:
            specialties[ability] = specialty[:80]
    if ability_spent > 20:
        errors.append(f"Abilities spend {ability_spent} points; the maximum is 20.")

    for virtue in VIRTUES:
        virtues[virtue] = _int_value(formdata, virtue, 1, 1, 5, errors)

    core = {
        "willpower": _int_value(formdata, "willpower", 5, 1, 10, errors),
        "essence": _int_value(formdata, "essence", 2, 1, 5, errors),
    }
    sheet = {
        "priorities": priorities,
        "attributes": attributes,
        "abilities": abilities,
        "specialties": specialties,
        "virtues": virtues,
        "core": core,
        "personal_motes": (formdata.get("personal_motes", formdata.get("personal-motes", "")) or "")[:40],
        "peripheral_motes": (formdata.get("peripheral_motes", formdata.get("peripheral-motes", "")) or "")[:40],
        "backgrounds": (formdata.get("backgrounds", "") or "")[:4000],
    }
    return sheet, errors


def editor_data_from_character(character):
    if character is None:
        return {}
    data = dict(character.sheet or {})
    data.update(
        {
            "name": character.name,
            "player_name": current_user.username,
            "caste": character.caste,
            "concept": character.concept,
            "nature": character.nature,
            "anima": character.anima,
        }
    )
    return data


def editor_data_from_form(formdata):
    """Preserve submitted values if server-side character validation fails."""
    caste = formdata.get("caste", "Dawn")
    sheet, _ = collect_character_sheet(formdata, caste)
    data = dict(sheet)
    data.update(
        {
            "name": formdata.get("name", ""),
            "player_name": current_user.username,
            "caste": caste,
            "concept": formdata.get("concept", ""),
            "nature": formdata.get("nature", ""),
            "anima": formdata.get("anima", ""),
        }
    )
    return data


def _campaign_membership(campaign_id):
    campaign = db.get_or_404(Campaign, campaign_id)
    membership = CampaignMembership.query.filter_by(
        campaign_id=campaign.id, user_id=current_user.id
    ).first()
    if membership is None:
        abort(403)
    return campaign, membership


def _require_storyteller(membership):
    if not membership.is_storyteller:
        abort(403)


def _populate_character_choices(form):
    characters = Character.query.filter_by(owner_id=current_user.id).order_by(Character.name).all()
    form.character_id.choices = [(0, "Join without a character yet")] + [
        (character.id, f"{character.name} ({character.caste})") for character in characters
    ]


@main.before_app_request
def log_request_start():
    if request.endpoint and not request.endpoint.startswith("static"):
        current_app.logger.debug("Request %s %s", request.method, request.path)


@main.route("/")
def home():
    return render_template("home.html")


@main.route("/mechanics")
def mechanics():
    return render_template("mechanics.html")


@main.route("/map")
def map_page():
    return render_template("map.html")


@main.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = RegistrationForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        email = form.email.data.strip().lower()
        existing = User.query.filter(or_(func.lower(User.username) == username.lower(), User.email == email)).first()
        if existing:
            flash("That username or email is already registered.", "warning")
        else:
            user = User(username=username, email=email)
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            current_app.logger.info("Account created: user_id=%s", user.id)
            login_user(user)
            flash("Your legend begins. Welcome to Creation.", "success")
            return redirect(url_for("main.dashboard"))
    return render_template("auth/register.html", form=form)


@main.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        identity = form.identity.data.strip()
        user = User.query.filter(
            or_(func.lower(User.username) == identity.lower(), User.email == identity.lower())
        ).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            current_app.logger.info("User signed in: user_id=%s", user.id)
            next_page = request.args.get("next")
            # Only allow local paths as redirect targets.
            if next_page:
                parsed = urlparse(next_page)
                if parsed.scheme == "" and parsed.netloc == "" and parsed.path.startswith("/") and not parsed.path.startswith("//") and "\\" not in next_page:
                    return redirect(next_page)
            return redirect(url_for("main.dashboard"))
        current_app.logger.warning("Failed login attempt for identity=%s", identity[:120])
        flash("The credentials were not recognized.", "danger")
    return render_template("auth/login.html", form=form)


@main.route("/logout", methods=["POST"])
@login_required
def logout():
    current_app.logger.info("User signed out: user_id=%s", current_user.id)
    logout_user()
    flash("You have left Creation. Until next time.", "info")
    return redirect(url_for("main.home"))


@main.route("/dashboard")
@login_required
def dashboard():
    character_count = Character.query.filter_by(owner_id=current_user.id).count()
    characters = Character.query.filter_by(owner_id=current_user.id).order_by(Character.updated_at.desc()).limit(5).all()
    memberships = CampaignMembership.query.filter_by(user_id=current_user.id).all()
    campaigns = [membership.campaign for membership in memberships]
    campaigns.sort(key=lambda item: item.created_at, reverse=True)
    upcoming_sessions = (
        SessionRecord.query.join(CampaignMembership, SessionRecord.campaign_id == CampaignMembership.campaign_id)
        .filter(CampaignMembership.user_id == current_user.id, SessionRecord.status == "planned", SessionRecord.scheduled_at >= utcnow())
        .order_by(SessionRecord.scheduled_at.asc().nullslast())
        .limit(5)
        .all()
    )
    upcoming_session_count = (SessionRecord.query.join(CampaignMembership, SessionRecord.campaign_id == CampaignMembership.campaign_id)
        .filter(CampaignMembership.user_id == current_user.id, SessionRecord.status == "planned", SessionRecord.scheduled_at >= utcnow()).count())
    return render_template(
        "dashboard.html", characters=characters, character_count=character_count, campaigns=campaigns, upcoming_sessions=upcoming_sessions, upcoming_session_count=upcoming_session_count
    )


@main.route("/characters")
@login_required
def characters():
    owned = Character.query.filter_by(owner_id=current_user.id).order_by(Character.updated_at.desc()).all()
    return render_template("characters/list.html", characters=owned)


@main.route("/characters/new", methods=["GET", "POST"])
@login_required
def new_character():
    form = CharacterForm()
    if form.validate_on_submit():
        sheet_data_input = request.form.to_dict()
        sheet_data_input.update({"personal_motes": form.personal_motes.data or "", "peripheral_motes": form.peripheral_motes.data or "", "backgrounds": form.backgrounds.data or ""})
        sheet, errors = collect_character_sheet(sheet_data_input, form.caste.data)
        if errors:
            for error in errors:
                flash(error, "warning")
        else:
            character = Character(
                owner_id=current_user.id,
                name=form.name.data.strip(),
                player_name=current_user.username,  # always the creator; never taken from the form
                caste=form.caste.data,
                concept=form.concept.data or "",
                nature=form.nature.data or "",
                anima=form.anima.data or "",
                sheet=sheet,
            )
            db.session.add(character)
            db.session.commit()
            current_app.logger.info("Character created: character_id=%s owner_id=%s", character.id, current_user.id)
            flash(f"{character.name} has been inscribed in the records.", "success")
            return redirect(url_for("main.character_detail", character_id=character.id))
    initial_data = (
        editor_data_from_form(request.form)
        if request.method == "POST"
        else {"player_name": current_user.username, "caste": "Dawn"}
    )
    return render_template("characters/form.html", form=form, character=None, sheet_data=initial_data)


@main.route("/characters/<int:character_id>")
@login_required
def character_detail(character_id):
    character = Character.query.filter_by(id=character_id, owner_id=current_user.id).first_or_404()
    return render_template("characters/detail.html", character=character)


@main.route("/campaigns/<int:campaign_id>/characters/<int:character_id>")
@login_required
def campaign_character_detail(campaign_id, character_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
    character = Character.query.join(CampaignMembership).filter(
        CampaignMembership.campaign_id == campaign.id,
        CampaignMembership.character_id == character_id,
    ).first_or_404()
    return render_template("characters/detail.html", character=character, storyteller_view=True, campaign=campaign)


@main.route("/characters/<int:character_id>/edit", methods=["GET", "POST"])

@login_required
def edit_character(character_id):
    character = Character.query.filter_by(id=character_id, owner_id=current_user.id).first_or_404()
    form = CharacterForm(obj=character)
    if form.validate_on_submit():
        sheet_data_input = request.form.to_dict()
        sheet_data_input.update({"personal_motes": form.personal_motes.data or "", "peripheral_motes": form.peripheral_motes.data or "", "backgrounds": form.backgrounds.data or ""})
        sheet, errors = collect_character_sheet(sheet_data_input, form.caste.data)
        if errors:
            for error in errors:
                flash(error, "warning")
        else:
            character.name = form.name.data.strip()
            character.player_name = current_user.username  # always the owner; never taken from the form
            character.caste = form.caste.data
            character.concept = form.concept.data or ""
            character.nature = form.nature.data or ""
            character.anima = form.anima.data or ""
            character.sheet = sheet
            db.session.commit()
            current_app.logger.info("Character updated: character_id=%s owner_id=%s", character.id, current_user.id)
            flash("Character sheet updated.", "success")
            return redirect(url_for("main.character_detail", character_id=character.id))
    sheet_data = editor_data_from_form(request.form) if request.method == "POST" else editor_data_from_character(character)
    return render_template("characters/form.html", form=form, character=character, sheet_data=sheet_data)


@main.route("/characters/<int:character_id>/delete", methods=["POST"])
@login_required
def delete_character(character_id):
    character = Character.query.filter_by(id=character_id, owner_id=current_user.id).first_or_404()
    name = character.name
    db.session.delete(character)
    db.session.commit()
    current_app.logger.info("Character deleted: character_id=%s owner_id=%s", character_id, current_user.id)
    flash(f"{name} was removed from your character records.", "info")
    return redirect(url_for("main.characters"))


@main.route("/campaigns")
@login_required
def campaigns():
    memberships = CampaignMembership.query.filter_by(user_id=current_user.id).all()
    campaign_list = [membership.campaign for membership in memberships]
    campaign_list.sort(key=lambda item: item.created_at, reverse=True)
    join_form = JoinCampaignForm()
    _populate_character_choices(join_form)
    return render_template("campaigns/list.html", campaigns=campaign_list, join_form=join_form)


@main.route("/campaigns/new", methods=["GET", "POST"])
@login_required
def new_campaign():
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
        return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))
    return render_template("campaigns/form.html", form=form, campaign=None)


@main.route("/campaigns/join", methods=["POST"])
@login_required
def join_campaign():
    form = JoinCampaignForm()
    _populate_character_choices(form)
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
            return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                flash(error, "warning")
    return redirect(url_for("main.campaigns"))


@main.route("/campaigns/<int:campaign_id>")
@login_required
def campaign_detail(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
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


@main.route("/campaigns/<int:campaign_id>/character", methods=["POST"])
@login_required
def update_campaign_character(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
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
    return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))


@main.route("/campaigns/<int:campaign_id>/edit", methods=["GET", "POST"])
@login_required
def edit_campaign(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
    form = CampaignForm(obj=campaign)
    if form.validate_on_submit():
        campaign.name = form.name.data.strip()
        campaign.setting_location = form.setting_location.data.strip()
        campaign.description = form.description.data or ""
        db.session.commit()
        current_app.logger.info("Campaign updated: campaign_id=%s", campaign.id)
        flash("Campaign details updated.", "success")
        return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))
    return render_template("campaigns/form.html", form=form, campaign=campaign)


@main.route("/campaigns/<int:campaign_id>/delete", methods=["POST"])
@login_required
def delete_campaign(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(campaign)
    db.session.commit()
    current_app.logger.warning("Campaign deleted: campaign_id=%s by_user_id=%s", campaign_id, current_user.id)
    flash("Campaign and its sessions were deleted.", "info")
    return redirect(url_for("main.campaigns"))


@main.route("/campaigns/<int:campaign_id>/sessions/new", methods=["POST"])
@login_required
def new_session(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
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
    return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))


@main.route("/sessions/<int:session_id>", methods=["GET", "POST"])
@login_required
def session_detail(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = _campaign_membership(session_record.campaign_id)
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
        return redirect(url_for("main.session_detail", session_id=session_record.id))
    if wants_json and request.method == "POST":
        problems = [message for messages in note_form.errors.values() for message in messages]
        return jsonify({"error": " ".join(problems) or "The note could not be saved."}), 400

    cursor = events.latest_change_id()  # read before the panels so no change slips between them
    visible_notes = _visible_notes(session_record, membership)
    return render_template(
        "sessions/detail.html",
        session_record=session_record,
        campaign=campaign,
        membership=membership,
        note_form=note_form,
        notes=visible_notes,
        cursor=cursor,
        **_rolls_context(session_record, request.args.get("rolls_page", type=int)),
    )


@main.route("/campaigns/<int:campaign_id>/npcs", methods=["POST"])
@login_required
def add_npc(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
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
    return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))


@main.route("/npcs/<int:npc_id>/edit", methods=["GET", "POST"])
@login_required
def edit_npc(npc_id):
    npc = db.get_or_404(NPC, npc_id)
    campaign, membership = _campaign_membership(npc.campaign_id)
    _require_storyteller(membership)
    form = NPCForm(obj=npc)
    if form.validate_on_submit():
        npc.name, npc.role, npc.description = form.name.data.strip(), form.role.data or "", form.description.data or ""
        db.session.commit()
        current_app.logger.info("NPC updated: npc_id=%s campaign_id=%s", npc.id, campaign.id)
        flash("NPC record updated.", "success")
        return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))
    return render_template("campaigns/npc_form.html", form=form, npc=npc, campaign=campaign)


@main.route("/npcs/<int:npc_id>/delete", methods=["POST"])
@login_required
def delete_npc(npc_id):
    npc = db.get_or_404(NPC, npc_id)
    campaign, membership = _campaign_membership(npc.campaign_id)
    _require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(npc)
    db.session.commit()
    current_app.logger.warning("NPC deleted: npc_id=%s campaign_id=%s user_id=%s", npc_id, campaign_id, current_user.id)
    flash("NPC removed from the campaign.", "info")
    return redirect(url_for("main.campaign_detail", campaign_id=campaign_id))


@main.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@login_required
def edit_session(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = _campaign_membership(session_record.campaign_id)
    _require_storyteller(membership)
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
        return redirect(url_for("main.session_detail", session_id=session_record.id))
    return render_template("sessions/form.html", form=form, session_record=session_record, campaign=campaign)


@main.route("/sessions/<int:session_id>/delete", methods=["POST"])
@login_required
def delete_session(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = _campaign_membership(session_record.campaign_id)
    _require_storyteller(membership)
    campaign_id = campaign.id
    db.session.delete(session_record)
    db.session.commit()
    current_app.logger.warning("Session deleted: session_id=%s campaign_id=%s user_id=%s", session_id, campaign_id, current_user.id)
    flash("Session and its notes/roll history were deleted.", "info")
    return redirect(url_for("main.campaign_detail", campaign_id=campaign_id))


@main.route("/notes/<int:note_id>/edit", methods=["GET", "POST"])
@login_required
def edit_note(note_id):
    note = db.get_or_404(SessionNote, note_id)
    session_record = note.session
    campaign, membership = _campaign_membership(session_record.campaign_id)
    if note.author_id != current_user.id and not membership.is_storyteller:
        abort(403)
    form = SessionNoteForm(obj=note)
    if form.validate_on_submit():
        note.content = form.content.data.strip()
        note.visibility = form.visibility.data if membership.is_storyteller else "party"
        events.bus.publish(events.NOTES, campaign_id=campaign.id, session_id=session_record.id)
        db.session.commit()
        flash("Session note updated.", "success")
        return redirect(url_for("main.session_detail", session_id=session_record.id))
    return render_template("sessions/note_form.html", form=form, note=note, campaign=campaign, session_record=session_record, membership=membership)


@main.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    note = db.get_or_404(SessionNote, note_id)
    session_id = note.session_id
    campaign, membership = _campaign_membership(note.session.campaign_id)
    if note.author_id != current_user.id and not membership.is_storyteller:
        abort(403)
    db.session.delete(note)
    events.bus.publish(events.NOTES, campaign_id=campaign.id, session_id=session_id)
    db.session.commit()
    current_app.logger.info("Session note deleted: note_id=%s user_id=%s", note_id, current_user.id)
    flash("Session note deleted.", "info")
    return redirect(url_for("main.session_detail", session_id=session_id))


@main.route("/campaigns/<int:campaign_id>/members/<int:user_id>/remove", methods=["POST"])
@login_required
def remove_campaign_member(campaign_id, user_id):
    campaign, membership = _campaign_membership(campaign_id)
    _require_storyteller(membership)
    target = CampaignMembership.query.filter_by(campaign_id=campaign.id, user_id=user_id).first_or_404()
    if target.is_storyteller:
        abort(400)
    db.session.delete(target)
    events.bus.publish(events.ROSTER, campaign_id=campaign.id)
    db.session.commit()
    current_app.logger.warning("Campaign member removed: campaign_id=%s target_user_id=%s actor_user_id=%s", campaign.id, user_id, current_user.id)
    flash("Player removed from the campaign.", "info")
    return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))


@main.route("/campaigns/<int:campaign_id>/leave", methods=["POST"])
@login_required
def leave_campaign(campaign_id):
    campaign, membership = _campaign_membership(campaign_id)
    if membership.is_storyteller:
        flash("The Storyteller cannot leave their own campaign. Delete or transfer the campaign instead.", "warning")
        return redirect(url_for("main.campaign_detail", campaign_id=campaign.id))
    db.session.delete(membership)
    events.bus.publish(events.ROSTER, campaign_id=campaign.id)
    db.session.commit()
    current_app.logger.info("User left campaign: campaign_id=%s user_id=%s", campaign.id, current_user.id)
    flash("You left the campaign.", "info")
    return redirect(url_for("main.campaigns"))


def _perform_roll(form, campaign, session_record=None):
    """Roll d10s using the success and botch rules documented on the supplied mechanics page."""
    pool = form.pool.data
    difficulty = form.difficulty.data
    roll_type = form.roll_type.data
    dice = [secrets.randbelow(10) + 1 for _ in range(pool)]
    successes = sum(1 if die == 10 and roll_type == "damage" else 2 if die == 10 else 1 for die in dice if die >= 7)
    is_botch = successes == 0 and 1 in dice
    succeeded = successes >= difficulty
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


def _touch_presence(session_record):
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


def _is_active(session_record, user_id):
    cutoff = utcnow() - PRESENCE_WINDOW
    return (
        SessionPresence.query.filter(
            SessionPresence.session_id == session_record.id,
            SessionPresence.user_id == user_id,
            SessionPresence.last_seen >= cutoff,
        ).first()
        is not None
    )


def _serialize_roll(roll):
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


def _active_members(session_record, campaign):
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


def _page_window(page, pages):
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


def _rolls_context(session_record, page=None):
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
    return {"rolls": rolls, "page": page, "pages": pages, "page_links": _page_window(page, pages)}


def _visible_notes(session_record, membership):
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


def _render_panel(name, campaign, membership, session_record, rolls_page=None):
    """Return ``(html, count)`` for a panel; ``count`` feeds badges such as "Active users 3"."""
    if name == "roster":
        count = len(campaign.memberships)
        return render_template("campaigns/_roster.html", campaign=campaign, membership=membership), count
    if name == "active":
        active = _active_members(session_record, campaign)
        return render_template("sessions/_active.html", active=active), len(active)
    if name == "rolls":
        return render_template("sessions/_rolls.html", **_rolls_context(session_record, rolls_page)), None
    if name == "notes":
        notes = _visible_notes(session_record, membership)
        return render_template("sessions/_notes.html", notes=notes, membership=membership), None
    return None, None


@main.route("/campaigns/<int:campaign_id>/updates")
@login_required
def campaign_updates(campaign_id):
    """Change feed polled by open pages.

    Query: ``panels`` (comma list), ``after`` (last event id the page has seen), ``session``
    (for session panels) and ``heartbeat`` (the live Session screen, which also counts as presence).
    Returns the new cursor plus fresh HTML for each requested panel that is out of date.
    """
    campaign, membership = _campaign_membership(campaign_id)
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
        _touch_presence(session_record)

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
            html[name], count = _render_panel(name, campaign, membership, session_record, rolls_page)
            if count is not None:
                counts[name] = count
    response = jsonify({"cursor": latest, "panels": html, "counts": counts})
    response.headers["Cache-Control"] = "no-store"
    return response


@main.route("/sessions/<int:session_id>/live")
@login_required
def session_live(session_id):
    """The live Session screen: shows who is present and lets present members roll dice."""
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = _campaign_membership(session_record.campaign_id)
    _touch_presence(session_record)
    cursor = events.latest_change_id()  # read before the panels so no change slips between them
    active = _active_members(session_record, campaign)
    return render_template(
        "sessions/live.html",
        session_record=session_record,
        campaign=campaign,
        membership=membership,
        roll_form=DiceRollForm(),
        active=active,
        cursor=cursor,
        **_rolls_context(session_record, request.args.get("rolls_page", type=int)),
    )


@main.route("/sessions/<int:session_id>/rolls")
@login_required
def session_rolls(session_id):
    """One page of the roll history as HTML, so the page can switch pages without reloading."""
    session_record = db.get_or_404(SessionRecord, session_id)
    _campaign_membership(session_record.campaign_id)
    context = _rolls_context(session_record, request.args.get("page", type=int))
    response = jsonify(
        {"html": render_template("sessions/_rolls.html", **context), "page": context["page"], "pages": context["pages"]}
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@main.route("/sessions/<int:session_id>/live/leave", methods=["POST"])
@login_required
def session_live_leave(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    _campaign_membership(session_record.campaign_id)
    removed = SessionPresence.query.filter_by(session_id=session_record.id, user_id=current_user.id).delete()
    if removed:
        events.bus.publish(events.PRESENCE, campaign_id=session_record.campaign_id, session_id=session_record.id)
    db.session.commit()
    return ("", 204)


@main.route("/sessions/<int:session_id>/roll", methods=["POST"])
@login_required
def session_roll(session_id):
    """Roll dice in a Session. Only campaign members currently active in the Session may roll."""
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, _membership = _campaign_membership(session_record.campaign_id)
    if not _is_active(session_record, current_user.id):
        return jsonify({"error": "Join the Session screen before rolling."}), 403
    form = DiceRollForm()
    if not form.validate_on_submit():
        return jsonify({"error": "Check the dice pool (0–50) and difficulty (1–10)."}), 400
    record = _perform_roll(form, campaign, session_record=session_record)
    _touch_presence(session_record)
    return jsonify({"roll": _serialize_roll(record)})


@main.route("/sessions/<int:session_id>/status", methods=["POST"])
@login_required
def toggle_session_status(session_id):
    session_record = db.get_or_404(SessionRecord, session_id)
    campaign, membership = _campaign_membership(session_record.campaign_id)
    _require_storyteller(membership)
    session_record.status = "completed" if session_record.status == "planned" else "planned"
    db.session.commit()
    current_app.logger.info("Session status changed: session_id=%s status=%s", session_record.id, session_record.status)
    flash("Session status updated.", "success")
    return redirect(url_for("main.session_detail", session_id=session_record.id))
