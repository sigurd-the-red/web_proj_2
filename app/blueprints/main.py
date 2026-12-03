"""Public reference pages, the signed-in dashboard and request logging."""

from flask import Blueprint, current_app, render_template, request
from flask_login import current_user, login_required

from ..models import CampaignMembership, Character, SessionRecord, utcnow

bp = Blueprint("main", __name__)


@bp.before_app_request
def log_request_start():
    if request.endpoint and not request.endpoint.startswith("static"):
        current_app.logger.debug("Request %s %s", request.method, request.path)


@bp.route("/")
def home():
    return render_template("home.html")


@bp.route("/mechanics")
def mechanics():
    return render_template("mechanics.html")


@bp.route("/map")
def map_page():
    return render_template("map.html")


@bp.route("/dashboard")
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
