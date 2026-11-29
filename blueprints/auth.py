"""Register, log in, verify email, reset password, log out."""
import os
import re
import secrets
import time
from datetime import timedelta

from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for,
)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from models import Doctor, LaboratoryUser, Patient   # ASSUMPTION: Patient(id=..., name=...) is enough to create a row
from models_auth import User, utcnow
from services.mailer import send_email
from services.permissions import log_event

bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10
MAX_PASSWORD = 128
MAX_FAILS = 5
LOCK_MINUTES = 15
VERIFY_HOURS = 48
RESET_HOURS = 1
_DUMMY_HASH = generate_password_hash("not-a-real-password")  # equalises timing for unknown emails
ROLE_NAMES = {"patient": "patient", "doctor": "doctor", "lab": "laboratory"}
PASSWORD_RULE = f"Use a password of {MIN_PASSWORD} to {MAX_PASSWORD} characters."

# Team access: the seeded demo people, reachable only with the TEAM_ACCESS_KEY secret.
TEAM_PROFILES = {"patient": "P001", "doctor": "DR001", "lab": "LAB001"}
_TEAM_MODELS = {"patient": Patient, "doctor": Doctor, "lab": LaboratoryUser}
TEAM_MAX_TRIES = 10
TEAM_WINDOW_SECONDS = 15 * 60
_team_attempts = {}   # client ip -> recent attempt times (one process; fine for this prototype)


# ---------- helpers ----------

def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def _token(kind, user):
    # includes the end of the password hash, so a reset link dies once it is used
    return _serializer().dumps({"u": user.id, "h": user.password_hash[-12:]}, salt=f"amr-{kind}")


def _user_from_token(kind, token, max_age_hours):
    try:
        data = _serializer().loads(token, salt=f"amr-{kind}", max_age=max_age_hours * 3600)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("u"))
    if user is None or data.get("h") != user.password_hash[-12:]:
        return None
    return user


def _link(endpoint, token):
    base = os.environ.get("PUBLIC_URL", "").rstrip("/")
    if base:
        return base + url_for(endpoint, token=token)
    return url_for(endpoint, token=token, _external=True)


def _send_verification(user):
    link = _link("auth.verify", _token("verify", user))
    send_email(user.email, "Verify your AMR Bridge email",
               f"Open this link to verify your email (valid {VERIFY_HOURS} hours):\n{link}\n\n"
               "If you did not create this account, ignore this message.")


def _next_patient_id():
    n = db.session.scalar(db.select(db.func.count()).select_from(Patient)) + 1
    while db.session.get(Patient, f"P{n:03d}") is not None:
        n += 1
    return f"P{n:03d}"


def _require_verified():
    return os.environ.get("REQUIRE_VERIFIED_EMAIL", "1") == "1"


# ---------- routes ----------

@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        problem = None
        if not name or len(name) > 100:
            problem = "Enter your name (up to 100 characters)."
        elif not EMAIL_RE.match(email) or len(email) > 254:
            problem = "Enter a valid email address."
        elif not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            problem = PASSWORD_RULE
        elif not request.form.get("consent"):
            problem = "Please accept the privacy notice."
        if problem:
            flash(problem, "error")
            return render_template("auth/register.html"), 400

        if db.session.scalar(db.select(User).where(User.email == email)) is None:
            patient = Patient(id=_next_patient_id(), name=name)
            db.session.add(patient)
            db.session.flush()
            user = User(email=email, role="patient", profile_id=patient.id)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            _send_verification(user)
        # same reply whether or not the email already exists, so emails cannot be probed
        flash("If that email can be used, a verification link has been sent.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


@bp.get("/verify/<token>")
def verify(token):
    user = _user_from_token("verify", token, VERIFY_HOURS)
    if user is None:
        flash("That verification link is invalid or has expired.", "error")
        return redirect(url_for("auth.login"))
    user.email_verified = True
    db.session.commit()
    flash("Email verified. You can log in now.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")[:MAX_PASSWORD]
        chosen_role = request.form.get("role", "")
        user = db.session.scalar(db.select(User).where(User.email == email))
        generic = "Wrong email or password."

        if user is None:
            check_password_hash(_DUMMY_HASH, password)
            flash(generic, "error")
            return render_template("auth/login.html"), 401

        if user.locked_until and user.locked_until > utcnow():
            flash("Too many attempts. Try again in a few minutes.", "error")
            return render_template("auth/login.html"), 429

        if not user.check_password(password):
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILS:
                user.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
                user.failed_logins = 0
            db.session.commit()
            flash(generic, "error")
            return render_template("auth/login.html"), 401

        if _require_verified() and not user.email_verified:
            flash("Verify your email first. Check your inbox for the link.", "error")
            return render_template("auth/login.html"), 403

        # The password was right. If they picked the wrong interface, say so and do not log in.
        if chosen_role in ROLE_NAMES and chosen_role != user.role:
            flash(f"This is a {ROLE_NAMES[user.role]} account. Choose "
                  f"{ROLE_NAMES[user.role].capitalize()} above and log in again.", "error")
            return render_template("auth/login.html"), 403

        user.failed_logins, user.locked_until = 0, None
        db.session.commit()
        session.clear()                       # new session on login (prevents fixation)
        session["user_id"] = user.id
        return redirect(url_for(f"{user.role}.dashboard"))
    return render_template("auth/login.html")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = db.session.scalar(db.select(User).where(User.email == email))
        if user:
            link = _link("auth.reset", _token("reset", user))
            send_email(user.email, "Reset your AMR Bridge password",
                       f"Open this link to choose a new password (valid {RESET_HOURS} hour):\n{link}\n\n"
                       "If you did not ask for this, ignore this message.")
        flash("If that email has an account, a reset link has been sent.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html")


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    user = _user_from_token("reset", token, RESET_HOURS)
    if user is None:
        flash("That reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot"))
    if request.method == "POST":
        password = request.form.get("password", "")
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            flash(PASSWORD_RULE, "error")
            return render_template("auth/reset.html", token=token), 400
        user.set_password(password)
        user.email_verified = True            # they proved they own the inbox
        user.failed_logins, user.locked_until = 0, None
        db.session.commit()
        flash("Password updated. Log in with the new password.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", token=token)


@bp.get("/privacy")
def privacy():
    return render_template("auth/privacy.html")


# ---------- team access (for the people who built the app) ----------

def _team_key():
    """The secret, or None when team access is switched off (unset or too short)."""
    key = os.environ.get("TEAM_ACCESS_KEY", "")
    return key if len(key) >= 16 else None


def _team_client():
    forwarded = request.headers.get("X-Forwarded-For", "")
    ip = forwarded.split(",")[-1].strip() if forwarded else (request.remote_addr or "?")
    now = time.time()
    recent = [t for t in _team_attempts.get(ip, []) if now - t < TEAM_WINDOW_SECONDS]
    _team_attempts[ip] = recent
    return ip, len(recent) >= TEAM_MAX_TRIES


@bp.route("/team", methods=["GET", "POST"])
def team():
    key = _team_key()
    if key is None:
        abort(404)                      # does not exist unless TEAM_ACCESS_KEY is set
    if request.method == "GET":
        return render_template("auth/team.html")

    ip, blocked = _team_client()
    if blocked:
        flash("Too many attempts. Try again in a few minutes.", "error")
        return render_template("auth/team.html"), 429
    _team_attempts[ip].append(time.time())

    role = request.form.get("role", "")
    sent = request.form.get("key", "")[:MAX_PASSWORD]
    if role not in TEAM_PROFILES or not secrets.compare_digest(sent.encode(), key.encode()):
        flash("That key or role is not valid.", "error")
        return render_template("auth/team.html"), 403

    profile_id = TEAM_PROFILES[role]
    if db.session.get(_TEAM_MODELS[role], profile_id) is None:
        flash(f"Demo profile {profile_id} does not exist yet. Let the seed run first.", "error")
        return render_template("auth/team.html"), 400

    email = f"team-{role}@amr-bridge.invalid"
    user = db.session.scalar(db.select(User).where(User.email == email))
    if user is None:
        user = User(email=email, role=role, profile_id=profile_id, email_verified=True)
        user.set_password(secrets.token_urlsafe(32))    # nobody knows it; only the key gets in
        db.session.add(user)
    log_event(role, profile_id, "team_login", details="team access key")
    db.session.commit()

    _team_attempts[ip] = []
    session.clear()
    session["user_id"] = user.id
    return redirect(url_for(f"{role}.dashboard"))
