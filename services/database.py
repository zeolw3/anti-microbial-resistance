"""Shared data functions.

Functions return plain dictionaries (dates as 'YYYY-MM-DD' text), never ORM
objects, so a template cannot follow a relationship into data it should not see.

IMPORTANT: get_patient_* functions do NOT check consent. They are for the
patient's own pages. Anything shown to a doctor must go through
get_doctor_patient_view(), which does check it.
"""
import os
import re
from datetime import date, datetime, timedelta, timezone

from extensions import db
from models import (
    COURSE_SOURCES, REPORT_ASSIGNED, REPORT_REPORTED, SOURCE_DOCTOR_ENTERED,
    SOURCE_LAB_ENTERED, AntibioticCourse, AuditLog, ClinicalNote, Consent, Doctor,
    LaboratoryUser, LabReport, LabResult, Patient, PatientNote, Prescription,
)
from services.matching import MATCH_DISCLAIMER, find_matches
from services.patterns import (
    PATTERN_NOTE, aware_category, evaluate_patterns, load_rules, normalize_name,
)
from services.permissions import (
    CATEGORY_LABELS, CONSENT_CATEGORIES, granted_categories, log_event,
)

SPECIMEN_TYPES = ("urine", "blood", "sputum", "wound swab", "stool", "other")
INTERPRETATIONS = (("S", "Susceptible"), ("I", "Intermediate"), ("R", "Resistant"))


class ValidationError(ValueError):
    """Bad input. The message is safe to show to the user."""


def resolve_database_url(url=None):
    """DATABASE_URL (PostgreSQL) if set, otherwise a local SQLite file."""
    url = url or os.environ.get("DATABASE_URL") or "sqlite:///amr_bridge.db"
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


# ---------- input cleaning ----------

def latest_allowed_date():
    # UTC+14 is the furthest-ahead time zone, so "today" is never rejected.
    return (datetime.now(timezone.utc) + timedelta(hours=14)).date()


def _text(value, label, max_length, required=False):
    value = (value or "").strip()
    if required and not value:
        raise ValidationError(f"{label} is required.")
    if len(value) > max_length:
        raise ValidationError(f"{label} must be {max_length} characters or fewer.")
    return value or None


def _date(value, label, required=False):
    if isinstance(value, date):
        parsed = value
    else:
        value = (value or "").strip()
        if not value:
            if required:
                raise ValidationError(f"{label} is required.")
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValidationError(f"{label} must be a date (YYYY-MM-DD).")
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise ValidationError(f"{label} is not a real date.") from None
    if parsed.year < 1900 or parsed > latest_allowed_date():
        raise ValidationError(f"{label} cannot be in the future or before 1900.")
    return parsed


def _iso(value):
    return value.isoformat() if value else None


def _stamp(value):
    return value.strftime("%Y-%m-%d %H:%M") + " UTC" if value else None


# ---------- converting rows to dictionaries ----------

def patient_dict(p):
    return {"id": p.id, "name": p.name, "birth_year": p.birth_year, "sex": p.sex}


def doctor_dict(d):
    return {"id": d.id, "name": d.name, "specialty": d.specialty}


def course_dict(c, rules):
    rx = c.prescription
    return {
        "id": c.id,
        "patient_id": c.patient_id,
        "antibiotic_name": c.antibiotic_name,
        "brand_name": c.brand_name,
        "aware_category": aware_category(c.antibiotic_name, rules),
        "start_date": _iso(c.start_date),
        "end_date": _iso(c.end_date),
        "dose": c.dose,
        "frequency": c.frequency,
        "reason": c.reason,
        "source": c.source,
        "entered_by_doctor_id": c.entered_by_doctor_id,
        "prescription": None if rx is None else {
            "id": rx.id,
            "prescribed_on": _iso(rx.prescribed_on),
            "prescriber_name": rx.prescriber_name,
            "doctor_id": rx.doctor_id,
        },
    }


def result_dict(r):
    return {
        "id": r.id, "report_id": r.report_id, "organism": r.organism,
        "antibiotic_name": r.antibiotic_name, "interpretation": r.interpretation,
        "mic_value": r.mic_value, "source": r.source, "entered_by_id": r.entered_by_id,
        "created_at": _stamp(r.created_at),
    }


def report_dict(r):
    return {
        "id": r.id, "patient_id": r.patient_id, "technician_id": r.technician_id,
        "sample_id": r.sample_id, "specimen_type": r.specimen_type,
        "collected_on": _iso(r.collected_on), "reported_on": _iso(r.reported_on),
        "status": r.status, "lab_notes": r.lab_notes, "source": r.source,
        "results": [result_dict(x) for x in r.results],
    }


# ---------- reading (no consent checks: see module note) ----------

def get_patient(patient_id):
    p = db.session.get(Patient, patient_id)
    return patient_dict(p) if p else None


def get_all_doctors():
    return [doctor_dict(d) for d in db.session.scalars(db.select(Doctor).order_by(Doctor.id))]


def get_patient_history(patient_id):
    rules = load_rules()
    rows = db.session.scalars(
        db.select(AntibioticCourse)
        .where(AntibioticCourse.patient_id == patient_id)
        .order_by(AntibioticCourse.start_date.desc(), AntibioticCourse.id.desc())
    )
    return [course_dict(c, rules) for c in rows]


def get_patient_notes(patient_id):
    rows = db.session.scalars(
        db.select(PatientNote)
        .where(PatientNote.patient_id == patient_id)
        .order_by(PatientNote.note_date.desc(), PatientNote.id.desc())
    )
    return [{"id": n.id, "patient_id": n.patient_id, "note_date": _iso(n.note_date),
             "note_text": n.note_text, "created_at": _stamp(n.created_at)} for n in rows]


def get_patient_lab_reports(patient_id):
    """Only reports whose findings have been entered."""
    rows = db.session.scalars(
        db.select(LabReport)
        .where(LabReport.patient_id == patient_id, LabReport.status == REPORT_REPORTED)
        .order_by(LabReport.collected_on.desc(), LabReport.id.desc())
    )
    return [report_dict(r) for r in rows]


def get_technician_cases(technician_id):
    rows = db.session.scalars(
        db.select(LabReport)
        .where(LabReport.technician_id == technician_id)
        .order_by(LabReport.collected_on.desc(), LabReport.id.desc())
    )
    return [report_dict(r) for r in rows]


def get_patient_patterns(patient_id):
    return {"flags": evaluate_patterns(get_patient_history(patient_id)), "note": PATTERN_NOTE}


def match_exposure_to_lab(patient_id):
    return {
        "matches": find_matches(get_patient_history(patient_id),
                                get_patient_lab_reports(patient_id)),
        "disclaimer": MATCH_DISCLAIMER,
    }


def get_patient_consents(patient_id):
    rows = db.session.scalars(
        db.select(Consent).where(Consent.patient_id == patient_id).order_by(Consent.id.desc())
    )
    return [{
        "id": c.id, "doctor_id": c.doctor_id, "doctor_name": c.doctor.name,
        "category": c.category, "category_label": CATEGORY_LABELS[c.category],
        "granted_at": _stamp(c.granted_at), "revoked_at": _stamp(c.revoked_at),
        "active": c.revoked_at is None,
    } for c in rows]


def get_patient_access_log(patient_id, limit=20):
    rows = db.session.scalars(
        db.select(AuditLog).where(AuditLog.patient_id == patient_id)
        .order_by(AuditLog.id.desc()).limit(limit)
    )
    return [{"id": a.id, "actor_role": a.actor_role, "actor_id": a.actor_id,
             "action": a.action, "category": a.category, "outcome": a.outcome,
             "created_at": _stamp(a.created_at)} for a in rows]


def get_clinical_notes(patient_id, doctor_id):
    """Only the notes written by this doctor."""
    rows = db.session.scalars(
        db.select(ClinicalNote)
        .where(ClinicalNote.patient_id == patient_id, ClinicalNote.doctor_id == doctor_id)
        .order_by(ClinicalNote.id.desc())
    )
    return [{"id": n.id, "patient_id": n.patient_id, "doctor_id": n.doctor_id,
             "note_text": n.note_text, "created_at": _stamp(n.created_at)} for n in rows]


# ---------- doctor access (consent enforced) ----------

def get_doctor_shared_patients(doctor_id):
    rows = db.session.scalars(
        db.select(Consent)
        .where(Consent.doctor_id == doctor_id, Consent.revoked_at.is_(None))
        .order_by(Consent.patient_id)
    )
    shared = {}
    for consent in rows:
        entry = shared.setdefault(consent.patient_id, {
            "patient": patient_dict(consent.patient), "categories": set(),
        })
        entry["categories"].add(consent.category)
    result = []
    for entry in shared.values():
        ordered = [c for c in CONSENT_CATEGORIES if c in entry["categories"]]
        result.append({"patient": entry["patient"], "categories": ordered,
                       "category_labels": [CATEGORY_LABELS[c] for c in ordered]})
    return result


def get_doctor_patient_view(patient_id, doctor_id):
    """Everything this doctor may see about this patient, or None if nothing.

    A section is None when NOT shared, and an empty list when shared but empty.
    """
    granted = granted_categories(patient_id, doctor_id)
    if not granted:
        # Records the denial. Same answer for unknown and unshared patients.
        known = db.session.get(Patient, patient_id) is not None
        log_event("doctor", doctor_id, "access_patient",
                  patient_id=patient_id if known else None, outcome="denied")
        db.session.commit()
        return None

    history = "antibiotic_history" in granted
    notes = "patient_notes" in granted
    labs = "lab_reports" in granted
    analysis = "pattern_analysis" in granted

    patterns = None
    if analysis:
        patterns = get_patient_patterns(patient_id)
        if not history:
            # Show that a rule fired, but not the underlying courses.
            for flag in patterns["flags"]:
                flag["course_ids"] = []
                flag["evidence"] = []

    return {
        "patient": get_patient(patient_id),
        "granted_categories": granted,
        "courses": get_patient_history(patient_id) if history else None,
        "notes": get_patient_notes(patient_id) if notes else None,
        "lab_reports": get_patient_lab_reports(patient_id) if labs else None,
        "patterns": patterns,
        # Matching reveals history AND lab data, so it needs all three.
        "exposure_matches": (match_exposure_to_lab(patient_id)
                             if analysis and history and labs else None),
        "clinical_notes": get_clinical_notes(patient_id, doctor_id),
    }


# ---------- saving ----------

def save_patient_course(patient_id, antibiotic_name, start_date, source, end_date=None,
                        dose="", frequency="", reason="", brand_name="",
                        prescription_date=None, prescriber_name="", doctor_id=None):
    if db.session.get(Patient, patient_id) is None:
        raise ValidationError("Unknown patient.")
    if source not in COURSE_SOURCES:
        raise ValidationError("Course source must be self-reported or doctor-entered.")
    if source == SOURCE_DOCTOR_ENTERED:
        if not doctor_id or db.session.get(Doctor, doctor_id) is None:
            raise ValidationError("A doctor-entered course needs a valid doctor.")
    else:
        doctor_id = None

    name = normalize_name(_text(antibiotic_name, "Antibiotic name", 100, required=True))
    start = _date(start_date, "Start date", required=True)
    end = _date(end_date, "End date")
    if end and end < start:
        raise ValidationError("End date cannot be before start date.")
    prescribed_on = _date(prescription_date, "Prescription date")
    prescriber = _text(prescriber_name, "Prescriber name", 100)
    if prescriber and not prescribed_on:
        raise ValidationError("Enter the prescription date as well as the prescriber name.")
    if prescribed_on and prescribed_on > start:
        raise ValidationError("Prescription date cannot be after the course start date.")

    course = AntibioticCourse(
        patient_id=patient_id, antibiotic_name=name,
        brand_name=_text(brand_name, "Brand name", 100),
        start_date=start, end_date=end,
        dose=_text(dose, "Dose", 100), frequency=_text(frequency, "Frequency", 100),
        reason=_text(reason, "Reason", 255), source=source, entered_by_doctor_id=doctor_id,
    )
    if prescribed_on:
        course.prescription = Prescription(
            prescribed_on=prescribed_on, prescriber_name=prescriber, doctor_id=doctor_id,
        )
    db.session.add(course)
    actor_role = "doctor" if doctor_id else "patient"
    log_event(actor_role, doctor_id or patient_id, "add_course", patient_id=patient_id)
    db.session.commit()
    return course


def save_patient_note(patient_id, note_text, note_date=None):
    if db.session.get(Patient, patient_id) is None:
        raise ValidationError("Unknown patient.")
    note = PatientNote(
        patient_id=patient_id,
        note_text=_text(note_text, "Note", 2000, required=True),
        note_date=_date(note_date, "Note date") or date.today(),
    )
    db.session.add(note)
    log_event("patient", patient_id, "add_note", patient_id=patient_id)
    db.session.commit()
    return note


def save_clinical_note(patient_id, doctor_id, note_text):
    """The caller must already have confirmed the doctor has an active consent."""
    if not granted_categories(patient_id, doctor_id):
        raise PermissionError("No active consent.")
    note = ClinicalNote(
        patient_id=patient_id, doctor_id=doctor_id,
        note_text=_text(note_text, "Clinical note", 4000, required=True),
    )
    db.session.add(note)
    log_event("doctor", doctor_id, "add_clinical_note", patient_id=patient_id)
    db.session.commit()
    return note


def save_lab_report(patient_id, technician_id, sample_id, specimen_type, collected_on,
                    reported_on=None, lab_notes=""):
    """Register a new sample, or update an assigned (not yet reported) case.

    Giving reported_on marks the report as reported (e.g. "no growth").
    Otherwise it stays 'assigned' until a result is added.
    """
    if db.session.get(LaboratoryUser, technician_id) is None:
        raise ValidationError("Unknown laboratory user.")
    patient_id = _text(patient_id, "Patient ID", 10, required=True).upper()
    sample_id = _text(sample_id, "Sample ID", 50, required=True).upper()
    specimen = _text(specimen_type, "Specimen type", 50, required=True).lower()
    if specimen not in SPECIMEN_TYPES:
        raise ValidationError("Choose a listed specimen type.")
    collected = _date(collected_on, "Collection date", required=True)
    reported = _date(reported_on, "Report date")
    if reported and reported < collected:
        raise ValidationError("Report date cannot be before collection date.")
    notes = _text(lab_notes, "Laboratory notes", 2000)

    report = db.session.scalar(db.select(LabReport).where(LabReport.sample_id == sample_id))
    if report is not None:
        if (report.technician_id != technician_id or report.patient_id != patient_id
                or report.status != REPORT_ASSIGNED):
            raise ValidationError("That sample ID is already in use.")
        action = "update_lab_report"
    else:
        if db.session.get(Patient, patient_id) is None:
            raise ValidationError("Unknown patient ID.")
        report = LabReport(patient_id=patient_id, technician_id=technician_id,
                           sample_id=sample_id, source=SOURCE_LAB_ENTERED,
                           status=REPORT_ASSIGNED)
        db.session.add(report)
        action = "add_lab_report"

    report.specimen_type = specimen
    report.collected_on = collected
    report.reported_on = reported
    report.lab_notes = notes
    if reported:
        report.status = REPORT_REPORTED
    log_event("lab", technician_id, action, patient_id=patient_id, details=sample_id)
    db.session.commit()
    return report


def get_assigned_report(report_id, technician_id):
    report = db.session.get(LabReport, report_id)
    if report is None or report.technician_id != technician_id:
        return None
    return report


def save_lab_result(report_id, technician_id, organism, antibiotic_name, interpretation,
                    mic_value=""):
    report = get_assigned_report(report_id, technician_id)
    if report is None:
        raise PermissionError("Report not assigned to this technician.")
    organism = " ".join(_text(organism, "Organism", 100, required=True).split())
    name = normalize_name(_text(antibiotic_name, "Antibiotic name", 100, required=True))
    code = (interpretation or "").strip().upper()
    if code not in {c for c, _ in INTERPRETATIONS}:
        raise ValidationError("Interpretation must be S, I or R.")
    mic = _text(mic_value, "MIC value", 30)
    for existing in report.results:
        if existing.organism.lower() == organism.lower() and existing.antibiotic_name == name:
            raise ValidationError("A result for this organism and antibiotic already exists.")

    result = LabResult(organism=organism, antibiotic_name=name, interpretation=code,
                       mic_value=mic, source=SOURCE_LAB_ENTERED, entered_by_id=technician_id)
    report.results.append(result)
    report.status = REPORT_REPORTED
    if report.reported_on is None:
        report.reported_on = max(date.today(), report.collected_on)
    log_event("lab", technician_id, "add_lab_result", patient_id=report.patient_id,
              details=report.sample_id)
    db.session.commit()
    return result
