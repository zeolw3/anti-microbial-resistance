"""Laboratory routes. Only sample/case data: no history, notes or pattern analysis."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from extensions import db
from models import LaboratoryUser
from services import database as data
from services.patterns import load_rules
from services.permissions import role_required

bp = Blueprint("lab", __name__, url_prefix="/lab")


def _back():
    return redirect(url_for("lab.dashboard"))


@bp.get("/")
@role_required("lab")
def dashboard():
    technician = db.session.get(LaboratoryUser, g.user["id"])
    rules = load_rules()
    return render_template(
        "lab/dashboard.html",
        technician={"id": technician.id, "name": technician.name},
        cases=data.get_technician_cases(technician.id),
        specimen_types=data.SPECIMEN_TYPES,
        interpretations=[{"code": c, "label": label} for c, label in data.INTERPRETATIONS],
        antibiotic_names=sorted(n for names in rules["aware"].values() for n in names),
    )


@bp.post("/report/add")
@role_required("lab")
def add_report():
    form = request.form
    try:
        data.save_lab_report(
            patient_id=form.get("patient_id"),
            technician_id=g.user["id"],
            sample_id=form.get("sample_id"),
            specimen_type=form.get("specimen_type"),
            collected_on=form.get("collected_on"),
            reported_on=form.get("reported_on"),
            lab_notes=form.get("lab_notes"),
        )
        flash("Laboratory report saved.", "success")
    except data.ValidationError as error:
        flash(str(error), "error")
    return _back()


@bp.post("/report/<int:report_id>/result/add")
@role_required("lab")
def add_result(report_id):
    form = request.form
    try:
        data.save_lab_result(
            report_id, g.user["id"],
            organism=form.get("organism"),
            antibiotic_name=form.get("antibiotic_name"),
            interpretation=form.get("interpretation"),
            mic_value=form.get("mic_value"),
        )
        flash("Result saved.", "success")
    except PermissionError:
        abort(404)
    except data.ValidationError as error:
        flash(str(error), "error")
    return _back()
