
"""Doctor routes. Every patient request is checked against consent on the server."""
from io import BytesIO

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

from extensions import db
from models import Doctor
from services import database as data
from services.pdf_report import generate_patient_pdf
from services.permissions import CATEGORY_LABELS, log_event, role_required

bp = Blueprint("doctor", __name__, url_prefix="/doctor")

NO_ACCESS = "This patient has not shared any records with you."


def _view_or_403(patient_id):
    view = data.get_doctor_patient_view(patient_id, g.user["id"])
    if view is None:
        abort(403, NO_ACCESS)
    return view


@bp.get("/")
@role_required("doctor")
def dashboard():
    return render_template(
        "doctor/dashboard.html",
        doctor=data.doctor_dict(db.session.get(Doctor, g.user["id"])),
        shared_patients=data.get_doctor_shared_patients(g.user["id"]),
    )


@bp.get("/patient/<patient_id>")
@role_required("doctor")
def patient_detail(patient_id):
    view = _view_or_403(patient_id)
    log_event("doctor", g.user["id"], "view_patient", patient_id=patient_id,
              details=",".join(view["granted_categories"])[:255])
    db.session.commit()
    return render_template("doctor/patient_detail.html",
                           category_labels=CATEGORY_LABELS, **view)


@bp.post("/patient/<patient_id>/note/add")
@role_required("doctor")
def add_clinical_note(patient_id):
    _view_or_403(patient_id)
    try:
        data.save_clinical_note(patient_id, g.user["id"], request.form.get("note_text"))
        flash("Clinical note saved.", "success")
    except data.ValidationError as error:
        flash(str(error), "error")
    return redirect(url_for("doctor.patient_detail", patient_id=patient_id))


@bp.get("/patient/<patient_id>/report.pdf")
@role_required("doctor")
def download_report(patient_id):
    try:
        pdf = generate_patient_pdf(patient_id, g.user["id"])
    except PermissionError:
        abort(403, NO_ACCESS)
    return send_file(BytesIO(pdf), mimetype="application/pdf", as_attachment=True,
                     download_name=f"amr-bridge-{patient_id}.pdf", max_age=0)
