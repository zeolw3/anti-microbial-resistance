"""Database models. All roles share this one database.

Every record in this project is SYNTHETIC demonstration data.
"""
from datetime import datetime, timezone

from extensions import db

SOURCE_SELF_REPORTED = "self-reported"
SOURCE_DOCTOR_ENTERED = "doctor-entered"
SOURCE_LAB_ENTERED = "lab-entered"
COURSE_SOURCES = (SOURCE_SELF_REPORTED, SOURCE_DOCTOR_ENTERED)

REPORT_ASSIGNED = "assigned"   # sample registered, findings not yet entered
REPORT_REPORTED = "reported"   # findings entered; visible to patient / consented doctor


def utcnow():
    return datetime.now(timezone.utc)


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.String(10), primary_key=True)          # e.g. P001
    name = db.Column(db.String(100), nullable=False)
    birth_year = db.Column(db.Integer)
    sex = db.Column(db.String(20))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    courses = db.relationship("AntibioticCourse", back_populates="patient")
    notes = db.relationship("PatientNote", back_populates="patient")
    lab_reports = db.relationship("LabReport", back_populates="patient")
    consents = db.relationship("Consent", back_populates="patient")
    clinical_notes = db.relationship("ClinicalNote", back_populates="patient")


class Doctor(db.Model):
    __tablename__ = "doctors"

    id = db.Column(db.String(10), primary_key=True)          # e.g. DR001
    name = db.Column(db.String(100), nullable=False)
    specialty = db.Column(db.String(100))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    consents = db.relationship("Consent", back_populates="doctor")
    clinical_notes = db.relationship("ClinicalNote", back_populates="doctor")


class LaboratoryUser(db.Model):
    __tablename__ = "laboratory_users"

    id = db.Column(db.String(10), primary_key=True)          # e.g. LAB001
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    lab_reports = db.relationship("LabReport", back_populates="technician")


class AntibioticCourse(db.Model):
    __tablename__ = "antibiotic_courses"
    __table_args__ = (
        db.CheckConstraint("source IN ('self-reported', 'doctor-entered')", name="ck_course_source"),
        db.CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_course_dates"),
    )

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), nullable=False, index=True)
    antibiotic_name = db.Column(db.String(100), nullable=False)   # generic name, lower case
    brand_name = db.Column(db.String(100))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    dose = db.Column(db.String(100))
    frequency = db.Column(db.String(100))
    reason = db.Column(db.String(255))
    source = db.Column(db.String(20), nullable=False)
    entered_by_doctor_id = db.Column(db.String(10), db.ForeignKey("doctors.id"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    patient = db.relationship("Patient", back_populates="courses")
    entered_by_doctor = db.relationship("Doctor")
    prescription = db.relationship(
        "Prescription", back_populates="course", uselist=False, cascade="all, delete-orphan"
    )


class PatientNote(db.Model):
    __tablename__ = "patient_notes"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), nullable=False, index=True)
    note_date = db.Column(db.Date, nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    patient = db.relationship("Patient", back_populates="notes")


class Prescription(db.Model):
    """The prescription for one course. A course without a row here has none recorded."""

    __tablename__ = "prescriptions"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("antibiotic_courses.id"), nullable=False, unique=True
    )
    prescribed_on = db.Column(db.Date, nullable=False)
    prescriber_name = db.Column(db.String(100))
    doctor_id = db.Column(db.String(10), db.ForeignKey("doctors.id"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    course = db.relationship("AntibioticCourse", back_populates="prescription")
    doctor = db.relationship("Doctor")


class LabReport(db.Model):
    __tablename__ = "lab_reports"
    __table_args__ = (
        db.CheckConstraint("status IN ('assigned', 'reported')", name="ck_report_status"),
        db.CheckConstraint("source = 'lab-entered'", name="ck_report_source"),
    )

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), nullable=False, index=True)
    technician_id = db.Column(
        db.String(10), db.ForeignKey("laboratory_users.id"), nullable=False, index=True
    )
    sample_id = db.Column(db.String(50), nullable=False, unique=True)
    specimen_type = db.Column(db.String(50), nullable=False)
    collected_on = db.Column(db.Date, nullable=False)
    reported_on = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default=REPORT_ASSIGNED)
    lab_notes = db.Column(db.Text)
    source = db.Column(db.String(20), nullable=False, default=SOURCE_LAB_ENTERED)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    patient = db.relationship("Patient", back_populates="lab_reports")
    technician = db.relationship("LaboratoryUser", back_populates="lab_reports")
    results = db.relationship(
        "LabResult", back_populates="report", cascade="all, delete-orphan", order_by="LabResult.id"
    )


class LabResult(db.Model):
    __tablename__ = "lab_results"
    __table_args__ = (
        db.UniqueConstraint("report_id", "organism", "antibiotic_name", name="uq_result"),
        db.CheckConstraint("interpretation IN ('S', 'I', 'R')", name="ck_result_interpretation"),
        db.CheckConstraint("source = 'lab-entered'", name="ck_result_source"),
    )

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("lab_reports.id"), nullable=False, index=True)
    organism = db.Column(db.String(100), nullable=False)
    antibiotic_name = db.Column(db.String(100), nullable=False)   # generic name, lower case
    interpretation = db.Column(db.String(1), nullable=False)      # S, I or R
    mic_value = db.Column(db.String(30))
    source = db.Column(db.String(20), nullable=False, default=SOURCE_LAB_ENTERED)
    entered_by_id = db.Column(db.String(10), db.ForeignKey("laboratory_users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    report = db.relationship("LabReport", back_populates="results")
    entered_by = db.relationship("LaboratoryUser")


class Consent(db.Model):
    """One row = one patient sharing one category with one doctor.

    Revoking sets revoked_at. Rows are never deleted, so history is kept.
    """

    __tablename__ = "consents"
    __table_args__ = (
        db.CheckConstraint(
            "category IN ('antibiotic_history', 'patient_notes', 'lab_reports', 'pattern_analysis')",
            name="ck_consent_category",
        ),
        # The database itself refuses two ACTIVE rows for the same grant.
        db.Index(
            "uq_active_consent", "patient_id", "doctor_id", "category", unique=True,
            sqlite_where=db.text("revoked_at IS NULL"),
            postgresql_where=db.text("revoked_at IS NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.String(10), db.ForeignKey("doctors.id"), nullable=False, index=True)
    category = db.Column(db.String(30), nullable=False)
    granted_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    revoked_at = db.Column(db.DateTime(timezone=True))

    patient = db.relationship("Patient", back_populates="consents")
    doctor = db.relationship("Doctor", back_populates="consents")


class ClinicalNote(db.Model):
    """A doctor's note. Visible only to the doctor who wrote it."""

    __tablename__ = "clinical_notes"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = db.Column(db.String(10), db.ForeignKey("doctors.id"), nullable=False, index=True)
    note_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    patient = db.relationship("Patient", back_populates="clinical_notes")
    doctor = db.relationship("Doctor", back_populates="clinical_notes")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_role = db.Column(db.String(20), nullable=False)    # patient, doctor, lab
    actor_id = db.Column(db.String(10), nullable=False)      # not a foreign key: any role
    action = db.Column(db.String(50), nullable=False)
    patient_id = db.Column(db.String(10), db.ForeignKey("patients.id"), index=True)
    category = db.Column(db.String(30))
    outcome = db.Column(db.String(10), nullable=False, default="allowed")  # allowed / denied
    details = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    patient = db.relationship("Patient")
