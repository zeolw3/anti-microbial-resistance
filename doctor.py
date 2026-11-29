"""Doctor routes. Every patient request is checked against consent on the backend."""
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for

from models import CONSENT_CATEGORIES
from services import permissions
from services.database import (get_doctor_patient_view, get_doctor_shared_patients, save_clinical_note)
from services.pdf_report import generate_patient_pdf
from services.permissions import current_user, role_required

doctor_bp = Blueprint("doctor", __name__, url_prefix="/doctor")


@doctor_bp.route("/")
@role_required(permissions.ROLE_DOCTOR)
def dashboard():
    doctor = current_user()
    return render_template("doctor/dashboard.html", doctor=doctor,
                           shared_patients=get_doctor_shared_patients(doctor.id))


@doctor_bp.route("/patient/<int:patient_id>")
@role_required(permissions.ROLE_DOCTOR)
def patient_detail(patient_id):
    doctor = current_user()
    view = get_doctor_patient_view(patient_id, doctor.id)
    if view is None:
        abort(403)
    return render_template("doctor/patient_detail.html", doctor=doctor, categories=CONSENT_CATEGORIES, **view)


@doctor_bp.route("/patient/<int:patient_id>/note/add", methods=["POST"])
@role_required(permissions.ROLE_DOCTOR)
def add_clinical_note(patient_id):
    doctor = current_user()
    if not permissions.has_any_consent(patient_id, doctor.id):
        permissions.log_audit("add_clinical_note", "denied", patient_id=patient_id)
        abort(403)
    try:
        save_clinical_note(patient_id, doctor.id, request.form.get("note_text"))
        permissions.log_audit("add_clinical_note", patient_id=patient_id)
        flash("Clinical note saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("doctor.patient_detail", patient_id=patient_id))


@doctor_bp.route("/patient/<int:patient_id>/report.pdf")
@role_required(permissions.ROLE_DOCTOR)
def download_report(patient_id):
    doctor = current_user()
    try:
        pdf_bytes = generate_patient_pdf(patient_id, doctor.id)
    except PermissionError:
        abort(403)
    permissions.log_audit("download_report", patient_id=patient_id)
    return Response(pdf_bytes, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=amr-bridge-patient-{patient_id}.pdf"})
