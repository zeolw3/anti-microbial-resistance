"""AMR Bridge application. Start with: python app.py"""
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup

from blueprints import auth, doctor, guard, lab, patient
from extensions import db
from models import Doctor, LaboratoryUser, Patient
from models_auth import User
from services.database import resolve_database_url

load_dotenv()

# Demo mode = the no-password account chooser. Leave DEMO_MODE unset on a public site.
DEMO_MODE = os.environ.get("DEMO_MODE") == "1"

DISCLAIMER_DEMO = (
    "Hackathon demonstration. All records are synthetic. The role switcher is not real "
    "authentication. Do not enter real patient information."
)
DISCLAIMER_LIVE = (
    "Prototype for a hackathon. Not a medical device and not for clinical decisions. "
    "Do not enter real patient information."
)
ROLES = {
    "patient": ("Patient", Patient),
    "doctor": ("Doctor", Doctor),
    "lab": ("Laboratory Technician", LaboratoryUser),
}
DEV_KEY = "dev-only-not-secret"


def create_app(test_config=None):
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or DEV_KEY,
        SQLALCHEMY_DATABASE_URI=resolve_database_url(),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        CSRF_ENABLED=True,
    )
    if test_config:
        app.config.update(test_config)

    if not (test_config or {}).get("TESTING") and app.config["SECRET_KEY"] == DEV_KEY:
        raise RuntimeError("Set SECRET_KEY to a long random value.")

    db.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(patient.bp)
    app.register_blueprint(doctor.bp)
    app.register_blueprint(lab.bp)
    app.register_blueprint(guard.bp)

    # ---------- security and shared template values ----------

    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    def csrf_field():
        return Markup('<input type="hidden" name="csrf_token" value="{}">').format(csrf_token())

    @app.before_request
    def check_csrf():
        if request.method == "POST" and app.config["CSRF_ENABLED"]:
            sent = request.form.get("csrf_token", "")
            expected = session.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400, "Your form expired. Reload the page and try again.")

    @app.before_request
    def load_user():
        g.user = None
        if request.endpoint == "static":
            return
        if DEMO_MODE and session.get("identity"):
            # Demo chooser: no password, synthetic people only.
            role, _, user_id = session["identity"].partition(":")
            if role in ROLES:
                row = db.session.get(ROLES[role][1], user_id)
                if row:
                    g.user = {"role": role, "role_label": ROLES[role][0],
                              "id": row.id, "name": row.name}
            return
        user_id = session.get("user_id")
        if user_id:
            account = db.session.get(User, user_id)
            if account:
                label, model = ROLES[account.role]
                row = db.session.get(model, account.profile_id)
                if row:
                    g.user = {"role": account.role, "role_label": label,
                              "id": row.id, "name": row.name}

    @app.after_request
    def no_store(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.context_processor
    def shared_values():
        groups = []
        if DEMO_MODE:  # only the demo chooser needs everyone's names
            for role, (label, model) in ROLES.items():
                rows = db.session.scalars(db.select(model).order_by(model.id))
                groups.append({"role": role, "label": label,
                               "people": [{"id": r.id, "name": r.name} for r in rows]})
        return {"current_user": g.get("user"), "demo_identities": groups, "demo_mode": DEMO_MODE,
                "csrf_token": csrf_token, "csrf_field": csrf_field,
                "disclaimer": DISCLAIMER_DEMO if DEMO_MODE else DISCLAIMER_LIVE}

    # ---------- common routes ----------

    @app.get("/")
    def index():
        return render_template("index.html")

    # The two demo routes stay registered so url_for() in templates always works.
    @app.post("/demo/switch")
    def switch_role():
        if not DEMO_MODE:
            abort(404)
        role, _, user_id = request.form.get("identity", "").partition(":")
        if role not in ROLES or db.session.get(ROLES[role][1], user_id) is None:
            flash("Unknown demo identity.", "error")
            return redirect(url_for("index"))
        session.clear()
        session["identity"] = f"{role}:{user_id}"
        return redirect(url_for(f"{role}.dashboard"))

    @app.post("/demo/exit")
    def exit_role():
        if not DEMO_MODE:
            abort(404)
        session.clear()
        return redirect(url_for("index"))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    def error_page(error):
        return render_template("error.html", code=error.code,
                               message=error.description), error.code

    for code in (400, 403, 404, 405, 413):
        app.register_error_handler(code, error_page)

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1",
            port=int(os.environ.get("PORT", 5000)))
