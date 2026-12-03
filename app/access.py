"""Campaign access control shared by the campaign, character and session blueprints."""

from flask import abort
from flask_login import current_user

from .extensions import db
from .models import Campaign, CampaignMembership, Character


def campaign_membership(campaign_id):
    campaign = db.get_or_404(Campaign, campaign_id)
    membership = CampaignMembership.query.filter_by(
        campaign_id=campaign.id, user_id=current_user.id
    ).first()
    if membership is None:
        abort(403)
    return campaign, membership


def require_storyteller(membership):
    if not membership.is_storyteller:
        abort(403)


def populate_character_choices(form):
    characters = Character.query.filter_by(owner_id=current_user.id).order_by(Character.name).all()
    form.character_id.choices = [(0, "Join without a character yet")] + [
        (character.id, f"{character.name} ({character.caste})") for character in characters
    ]
