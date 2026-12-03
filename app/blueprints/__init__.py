"""Blueprints that make up the application's HTTP layer.

main        public reference pages (lore, mechanics, map) and the dashboard
auth        register / login / logout
characters  Solar character sheets
campaigns   campaigns, membership, NPCs, roster and the live change feed
sessions    sessions, notes, the live Session screen and dice rolls
"""

from .auth import bp as auth_bp
from .campaigns import bp as campaigns_bp
from .characters import bp as characters_bp
from .main import bp as main_bp
from .sessions import bp as sessions_bp


def register_blueprints(app):
    for blueprint in (main_bp, auth_bp, characters_bp, campaigns_bp, sessions_bp):
        app.register_blueprint(blueprint)
