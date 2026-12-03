"""Account registration, login and logout."""

from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import LoginForm, RegistrationForm
from ..models import User

bp = Blueprint("auth", __name__)


@bp.route("/register", methods=["GET", "POST"])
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


@bp.route("/login", methods=["GET", "POST"])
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


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    current_app.logger.info("User signed out: user_id=%s", current_user.id)
    logout_user()
    flash("You have left Creation. Until next time.", "info")
    return redirect(url_for("main.home"))
