
"""AMR Bridge application. Start with: python app.py"""
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup

from blueprints import doctor, lab, patient
from db_init import init_database
from extensions import db
from models import Doctor, LaboratoryUser, Patient
from services.database import resolve_database_url

load_dotenv()

DISCLAIMER = (
    "Hackathon demonstration. All records are synthetic. The role switcher is not real "
    "authentication. Do not enter real patient information."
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
    template_folder="templates",
    static_folder="static",
)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or DEV_KEY,
        SQLALCHEMY_DATABASE_URI=resolve_database_url(),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=64 * 1024,
        CSRF_ENABLED=True,
    )
    if test_config:
        app.config.update(test_config)

    hosted = app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql")
    if hosted and app.config["SECRET_KEY"] == DEV_KEY:
        raise RuntimeError("Set SECRET_KEY when using PostgreSQL.")

    db.init_app(app)
    app.register_blueprint(patient.bp)
    app.register_blueprint(doctor.bp)
    app.register_blueprint(lab.bp)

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
    def load_demo_user():
        g.user = None
        chosen = session.get("identity")
        if chosen and request.endpoint != "static":
            role, _, user_id = chosen.partition(":")
            if role in ROLES:
                row = db.session.get(ROLES[role][1], user_id)
                if row:
                    g.user = {"role": role, "role_label": ROLES[role][0],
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
        for role, (label, model) in ROLES.items():
            rows = db.session.scalars(db.select(model).order_by(model.id))
            groups.append({"role": role, "label": label,
                           "people": [{"id": r.id, "name": r.name} for r in rows]})
        return {"current_user": g.get("user"), "demo_identities": groups,
                "csrf_token": csrf_token, "csrf_field": csrf_field, "disclaimer": DISCLAIMER}

    # ---------- common routes ----------

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/demo/switch")
    def switch_role():
        role, _, user_id = request.form.get("identity", "").partition(":")
        if role not in ROLES or db.session.get(ROLES[role][1], user_id) is None:
            flash("Unknown demo identity.", "error")
            return redirect(url_for("index"))
        session.clear()
        session["identity"] = f"{role}:{user_id}"
        return redirect(url_for(f"{role}.dashboard"))

    @app.post("/demo/exit")
    def exit_role():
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

    seed_demo = test_config is None and 
os.environ.get("AUTO_SEED_DEMO", "1") != "0"
    with app.app_context():
        init_database(app, seed_demo=seed_demo)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1",
            port=int(os.environ.get("PORT", 5000)))
