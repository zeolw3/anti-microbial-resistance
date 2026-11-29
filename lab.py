"""Laboratory routes. Technicians only see cases assigned to them.
They have NO access to antibiotic history, patient notes, clinical notes or patterns."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from models import INTERPRETATIONS
from services import permissions
from services.database import (get_lab_cases, get_patient_by_code, save_lab_report, save_lab_result)
from services.permissions import current_user, role_required

lab_bp = Blueprint("lab", __name__, url_prefix="/lab")


@lab_bp.route("/")
@role_required(permissions.ROLE_LAB)
def dashboard():
    lab_user = current_user()
    return render_template("lab/dashboard.html", lab_user=lab_user, cases=get_lab_cases(lab_user.id),
                           interpretations=INTERPRETATIONS)


@lab_bp.route("/report/add", methods=["POST"])
@role_required(permissions.ROLE_LAB)
def add_report():
    lab_user, form = current_user(), request.form
    patient = get_patient_by_code(form.get("patient_code"))
    if patient is None:
        flash("Patient code not found.", "error")
        return redirect(url_for("lab.dashboard"))
    try:
        report = save_lab_report(patient_id=patient.id, lab_user_id=lab_user.id,
                                 sample_id=form.get("sample_id"), specimen_type=form.get("specimen_type"),
                                 collection_date=form.get("collection_date"), organism=form.get("organism"))
        permissions.log_audit("lab_add_report", patient_id=patient.id, detail=report.sample_id)
        flash(f"Sample {report.sample_id} created.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("lab.dashboard"))


@lab_bp.route("/report/<int:report_id>/result/add", methods=["POST"])
@role_required(permissions.ROLE_LAB)
def add_result(report_id):
    lab_user, form = current_user(), request.form
    try:
        save_lab_result(report_id, form.get("antibiotic_name"), form.get("interpretation"),
                        mic=form.get("mic"), lab_user_id=lab_user.id)
        flash("Result saved.", "success")
    except LookupError:
        abort(404)
    except PermissionError:
        permissions.log_audit("lab_add_result", "denied", detail=f"report_id={report_id}")
        abort(403)
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("lab.dashboard"))
