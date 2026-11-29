"""Patient routes. The patient ID always comes from the demo session, never the form."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from models import SOURCE_SELF_REPORTED
from services import database as data
from services.patterns import load_rules
from services.permissions import (
    CATEGORY_LABELS, CONSENT_CATEGORIES, grant_consent, revoke_consent, role_required,
)

bp = Blueprint("patient", __name__, url_prefix="/patient")


def _back():
    return redirect(url_for("patient.dashboard"))


@bp.get("/")
@role_required("patient")
def dashboard():
    pid = g.user["id"]
    rules = load_rules()
    return render_template(
        "patient/dashboard.html",
        patient=data.get_patient(pid),
        courses=data.get_patient_history(pid),
        notes=data.get_patient_notes(pid),
        lab_reports=data.get_patient_lab_reports(pid),
        patterns=data.get_patient_patterns(pid),
        exposure_matches=data.match_exposure_to_lab(pid),
        consents=data.get_patient_consents(pid),
        access_log=data.get_patient_access_log(pid),
        doctors=data.get_all_doctors(),
        consent_categories=[{"key": k, "label": v} for k, v in CATEGORY_LABELS.items()],
        antibiotic_names=sorted(n for names in rules["aware"].values() for n in names),
    )


@bp.post("/course/add")
@role_required("patient")
def add_course():
    form = request.form
    try:
        data.save_patient_course(
            g.user["id"],
            antibiotic_name=form.get("antibiotic_name"),
            start_date=form.get("start_date"),
            source=SOURCE_SELF_REPORTED,          # fixed by the server
            end_date=form.get("end_date"),
            brand_name=form.get("brand_name"),
            dose=form.get("dose"),
            frequency=form.get("frequency"),
            reason=form.get("reason"),
            prescription_date=form.get("prescription_date"),
            prescriber_name=form.get("prescriber_name"),
        )
        flash("Antibiotic course saved.", "success")
    except data.ValidationError as error:
        flash(str(error), "error")
    return _back()


@bp.post("/note/add")
@role_required("patient")
def add_note():
    try:
        data.save_patient_note(g.user["id"], request.form.get("note_text"),
                               request.form.get("note_date"))
        flash("Note saved.", "success")
    except data.ValidationError as error:
        flash(str(error), "error")
    return _back()


@bp.post("/share")
@role_required("patient")
def share_record():
    doctor_id = request.form.get("doctor_id", "")
    categories = request.form.getlist("categories")
    if doctor_id not in {d["id"] for d in data.get_all_doctors()}:
        flash("Choose a doctor.", "error")
    elif not categories or any(c not in CONSENT_CATEGORIES for c in categories):
        # All or nothing: one bad value means nothing is shared.
        flash("Choose at least one valid category to share.", "error")
    else:
        for category in categories:
            grant_consent(g.user["id"], doctor_id, category)
        flash("Sharing updated.", "success")
    return _back()


# The function is named revoke_consent_view so it does not hide the service
# function; endpoint= keeps the contract name "patient.revoke_consent".
@bp.post("/share/<int:consent_id>/revoke", endpoint="revoke_consent")
@role_required("patient")
def revoke_consent_view(consent_id):
    if not revoke_consent(consent_id, g.user["id"]):
        abort(404)
    flash("Access revoked.", "success")
    return _back()

