"""Create synthetic demo data. Safe to run any number of times: python seed.py

Each group is only created if it does not exist yet, so restarting never
duplicates records and never restores a consent that a patient revoked.
"""
from datetime import date

from extensions import db
from models import (
    AntibioticCourse, Consent, Doctor, LaboratoryUser, LabReport, Patient, PatientNote,
)
from services.database import (
    save_lab_report, save_lab_result, save_patient_course, save_patient_note,
)
from services.permissions import CONSENT_CATEGORIES, grant_consent

PEOPLE = [
    (Patient, {"id": "P001", "name": "Asha", "birth_year": 1992, "sex": "female"}),
    (Patient, {"id": "P002", "name": "Ravi", "birth_year": 1985, "sex": "male"}),
    (Patient, {"id": "P003", "name": "Dev", "birth_year": 2000, "sex": "male"}),
    (Doctor, {"id": "DR001", "name": "Dr. Rao", "specialty": "General medicine"}),
    (Doctor, {"id": "DR002", "name": "Dr. Mehta", "specialty": "Internal medicine"}),
    (LaboratoryUser, {"id": "LAB001", "name": "Technician"}),
]


def course(name, start, end, prescribed=None, doctor_id=None, reason="Synthetic demo entry"):
    """doctor_id given -> doctor-entered, otherwise self-reported."""
    return {
        "antibiotic_name": name, "start_date": start, "end_date": end,
        "prescription_date": prescribed, "doctor_id": doctor_id, "reason": reason,
        "source": "doctor-entered" if doctor_id else "self-reported",
        "prescriber_name": "Dr. Rao" if prescribed else "",
    }


COURSES = {
    # Asha: triggers every default rule.
    "P001": [
        course("azithromycin", date(2026, 6, 10), date(2026, 6, 14), date(2026, 6, 10), "DR001"),
        course("ciprofloxacin", date(2026, 8, 5), date(2026, 8, 11), date(2026, 7, 12)),
        course("amoxicillin", date(2026, 9, 2), date(2026, 9, 8)),
        course("levofloxacin", date(2026, 10, 14), date(2026, 10, 20), date(2026, 10, 13), "DR001"),
    ],
    # Ravi: spread out and all prescribed -> no flags.
    "P002": [
        course("amoxicillin", date(2025, 2, 3), date(2025, 2, 9), date(2025, 2, 3), "DR001"),
        course("doxycycline", date(2025, 9, 15), date(2025, 9, 21), date(2025, 9, 14), "DR001"),
        course("cefalexin", date(2026, 5, 20), date(2026, 5, 26), date(2026, 5, 20), "DR001"),
    ],
    # Dev: has history, shares with nobody.
    "P003": [
        course("amoxicillin", date(2026, 3, 4), date(2026, 3, 10), date(2026, 3, 4)),
        course("nitrofurantoin", date(2026, 8, 18), date(2026, 8, 22)),
    ],
}


def _empty(model, patient_id):
    return db.session.scalar(
        db.select(model).where(model.patient_id == patient_id).limit(1)) is None


def _sample_missing(sample_id):
    return db.session.scalar(
        db.select(LabReport).where(LabReport.sample_id == sample_id)) is None


def seed():
    """Must run inside an application context."""
    for model, values in PEOPLE:
        if db.session.get(model, values["id"]) is None:
            db.session.add(model(**values))
    db.session.commit()

    for patient_id, courses in COURSES.items():
        if _empty(AntibioticCourse, patient_id):
            for values in courses:
                # Seed prescriber names match the doctor named on the record.
                save_patient_course(patient_id, **values)

    if _empty(PatientNote, "P001"):
        save_patient_note("P001", "Synthetic note: burning urination for two days.",
                          date(2026, 10, 27))

    # Any existing row, even a revoked one, means "already seeded".
    if _empty(Consent, "P001"):
        for category in CONSENT_CATEGORIES:
            grant_consent("P001", "DR001", category)

    if _sample_missing("SYN-UR-001"):
        report = save_lab_report(
            "P001", "LAB001", "SYN-UR-001", "urine", date(2026, 10, 28),
            lab_notes="Synthetic urine culture report.")
        for antibiotic in ("ciprofloxacin", "levofloxacin"):
            save_lab_result(report.id, "LAB001", "Escherichia coli", antibiotic, "R")
        report.reported_on = date(2026, 10, 31)
        db.session.commit()

    # An open case so the lab dashboard has something to complete.
    if _sample_missing("SYN-UR-002"):
        save_lab_report("P002", "LAB001", "SYN-UR-002", "urine", date(2026, 11, 27))


if __name__ == "__main__":
    from app import create_app
    
    application = create_app()
    with application.app_context():
        seed()
    print("Synthetic demo data is ready.")
