"""Solar character sheets: own-character CRUD and the Storyteller's read-only view."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..access import campaign_membership, require_storyteller
from ..extensions import db
from ..forms import CharacterForm
from ..models import CampaignMembership, Character
from ..sheet import collect_character_sheet, editor_data_from_character, editor_data_from_form

bp = Blueprint("characters", __name__)


@bp.route("/characters")
@login_required
def index():
    owned = Character.query.filter_by(owner_id=current_user.id).order_by(Character.updated_at.desc()).all()
    return render_template("characters/list.html", characters=owned)


@bp.route("/characters/new", methods=["GET", "POST"])
@login_required
def new():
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
            return redirect(url_for("characters.detail", character_id=character.id))
    initial_data = (
        editor_data_from_form(request.form)
        if request.method == "POST"
        else {"player_name": current_user.username, "caste": "Dawn"}
    )
    return render_template("characters/form.html", form=form, character=None, sheet_data=initial_data)


@bp.route("/characters/<int:character_id>")
@login_required
def detail(character_id):
    character = Character.query.filter_by(id=character_id, owner_id=current_user.id).first_or_404()
    return render_template("characters/detail.html", character=character)


@bp.route("/campaigns/<int:campaign_id>/characters/<int:character_id>")
@login_required
def campaign_detail(campaign_id, character_id):
    campaign, membership = campaign_membership(campaign_id)
    require_storyteller(membership)
    character = Character.query.join(CampaignMembership).filter(
        CampaignMembership.campaign_id == campaign.id,
        CampaignMembership.character_id == character_id,
    ).first_or_404()
    return render_template("characters/detail.html", character=character, storyteller_view=True, campaign=campaign)


@bp.route("/characters/<int:character_id>/edit", methods=["GET", "POST"])

@login_required
def edit(character_id):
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
            return redirect(url_for("characters.detail", character_id=character.id))
    sheet_data = editor_data_from_form(request.form) if request.method == "POST" else editor_data_from_character(character)
    return render_template("characters/form.html", form=form, character=character, sheet_data=sheet_data)


@bp.route("/characters/<int:character_id>/delete", methods=["POST"])
@login_required
def delete(character_id):
    character = Character.query.filter_by(id=character_id, owner_id=current_user.id).first_or_404()
    name = character.name
    db.session.delete(character)
    db.session.commit()
    current_app.logger.info("Character deleted: character_id=%s owner_id=%s", character_id, current_user.id)
    flash(f"{name} was removed from your character records.", "info")
    return redirect(url_for("characters.index"))
