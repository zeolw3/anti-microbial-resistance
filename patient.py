"""Patient routes. A patient can only ever see and change their own record."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from models import CONSENT_CATEGORIES, Consent, Doctor, SOURCE_SELF, WHO_CATEGORIES
from services import permissions
from services.database import (get_clinical_notes, get_patient_access_log, get_patient_history,
                               get_patient_lab_reports, get_patient_notes, save_patient_course,
                               save_patient_note)
from services.matching import match_exposure_to_lab
from services.patterns import get_patient_patterns
from services.permissions import current_user, role_required

patient_bp = Blueprint("patient", __name__, url_prefix="/patient")


@patient_bp.route("/")
@role_required(permissions.ROLE_PATIENT)
def dashboard():
    patient = current_user()
    consents = Consent.query.filter_by(patient_id=patient.id).order_by(Consent.granted_at.desc()).all()
    return render_template(
        "patient/dashboard.html",
        patient=patient,
        courses=get_patient_history(patient.id),
        notes=get_patient_notes(patient.id),
        lab_reports=get_patient_lab_reports(patient.id),
        patterns=get_patient_patterns(patient.id),
        exposure_matches=match_exposure_to_lab(patient.id),
        clinical_notes=get_clinical_notes(patient.id),
        consents=consents,
        active_consents=[c for c in consents if c.is_active],
        access_log=get_patient_access_log(patient.id),
        doctors=Doctor.query.order_by(Doctor.name).all(),
        categories=CONSENT_CATEGORIES,
        who_categories=WHO_CATEGORIES,
    )


@patient_bp.route("/course/add", methods=["POST"])
@role_required(permissions.ROLE_PATIENT)
def add_course():
    patient, form = current_user(), request.form
    try:
        save_patient_course(
            patient_id=patient.id,
            antibiotic_name=form.get("antibiotic_name"),
            start_date=form.get("start_date"),
            end_date=form.get("end_date"),
            indication=form.get("indication"),
            who_category=form.get("who_category"),
            prescribed_date=form.get("prescribed_date"),
            prescriber_name=form.get("prescriber_name"),
            source=SOURCE_SELF,  # always self-reported when a patient enters it
        )
        flash("Antibiotic course saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("patient.dashboard"))


@patient_bp.route("/note/add", methods=["POST"])
@role_required(permissions.ROLE_PATIENT)
def add_note():
    patient = current_user()
    try:
        save_patient_note(patient.id, request.form.get("note_text"), request.form.get("note_date"))
        flash("Note saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("patient.dashboard"))


@patient_bp.route("/share", methods=["POST"])
@role_required(permissions.ROLE_PATIENT)
def share_record():
    patient = current_user()
    doctor = Doctor.query.filter_by(doctor_code=request.form.get("doctor_code", "").strip()).first()
    categories = request.form.getlist("categories")
    if doctor is None:
        flash("Choose a doctor to share with.", "error")
    elif not categories:
        flash("Choose at least one category to share.", "error")
    else:
        try:
            for category in categories:
                permissions.grant_consent(patient.id, doctor.id, category)
            flash(f"Shared {len(categories)} categor{'y' if len(categories) == 1 else 'ies'} with {doctor.name}.",
                  "success")
        except ValueError as error:
            flash(str(error), "error")
    return redirect(url_for("patient.dashboard"))


@patient_bp.route("/share/<int:consent_id>/revoke", methods=["POST"])
@role_required(permissions.ROLE_PATIENT)
def revoke_consent(consent_id):
    patient = current_user()
    try:
        consent = permissions.revoke_consent(consent_id, patient_id=patient.id)
        flash(f"Stopped sharing {consent.category} with {consent.doctor.name}.", "success")
    except (LookupError, PermissionError):
        flash("That sharing record was not found.", "error")
    return redirect(url_for("patient.dashboard"))
