"""Consent checks and demo role checks. Everything here runs on the server."""
from functools import wraps

from flask import abort, flash, g, redirect, url_for

from extensions import db
from models import AuditLog, Consent, Doctor, Patient, utcnow

CATEGORY_LABELS = {
    "antibiotic_history": "Antibiotic history",
    "patient_notes": "Patient notes",
    "lab_reports": "Laboratory reports",
    "pattern_analysis": "Pattern analysis",
}
CONSENT_CATEGORIES = tuple(CATEGORY_LABELS)


# ---------- audit ----------

def log_event(actor_role, actor_id, action, patient_id=None, category=None,
              outcome="allowed", details=None):
    """Add an audit row to the session. The caller commits."""
    db.session.add(AuditLog(
        actor_role=actor_role, actor_id=actor_id, action=action, patient_id=patient_id,
        category=category, outcome=outcome, details=details,
    ))


# ---------- consent ----------

def _active_consent(patient_id, doctor_id, category):
    return db.session.scalar(db.select(Consent).where(
        Consent.patient_id == patient_id,
        Consent.doctor_id == doctor_id,
        Consent.category == category,
        Consent.revoked_at.is_(None),
    ))


def has_consent(patient_id, doctor_id, category):
    """True only if an unrevoked consent row exists. Private by default."""
    if category not in CONSENT_CATEGORIES:
        return False
    return _active_consent(patient_id, doctor_id, category) is not None


def granted_categories(patient_id, doctor_id):
    return [c for c in CONSENT_CATEGORIES if has_consent(patient_id, doctor_id, c)]


def check_doctor_consent(patient_id, doctor_id, category):
    """Like has_consent, but also records a denied attempt in the audit log."""
    allowed = has_consent(patient_id, doctor_id, category)
    if not allowed:
        known = db.session.get(Patient, patient_id) is not None
        log_event("doctor", doctor_id, "consent_check",
                  patient_id=patient_id if known else None,
                  category=category, outcome="denied")
        db.session.commit()
    return allowed


def grant_consent(patient_id, doctor_id, category):
    """Grant one category. Returns the active Consent row (existing or new)."""
    if category not in CONSENT_CATEGORIES:
        raise ValueError("Unknown consent category.")
    if db.session.get(Patient, patient_id) is None:
        raise ValueError("Unknown patient.")
    if db.session.get(Doctor, doctor_id) is None:
        raise ValueError("Unknown doctor.")

    existing = _active_consent(patient_id, doctor_id, category)
    if existing:
        return existing

    consent = Consent(patient_id=patient_id, doctor_id=doctor_id, category=category)
    db.session.add(consent)
    log_event("patient", patient_id, "grant_consent", patient_id=patient_id,
              category=category, details=f"doctor {doctor_id}")
    db.session.commit()
    return consent


def revoke_consent(consent_id, patient_id):
    """Revoke a consent owned by this patient. Returns False if not theirs / not found."""
    consent = db.session.get(Consent, consent_id)
    if consent is None or consent.patient_id != patient_id:
        return False
    if consent.revoked_at is None:
        consent.revoked_at = utcnow()
        log_event("patient", patient_id, "revoke_consent", patient_id=patient_id,
                  category=consent.category, details=f"doctor {consent.doctor_id}")
        db.session.commit()
    return True


# ---------- demo roles ----------

def role_required(role):
    """Allow a view only when the demo role switcher is set to this role."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Choose a demo identity first.", "error")
                return redirect(url_for("index"))
            if g.user["role"] != role:
                abort(403, "This page is not available to the selected demo role.")
            return view(*args, **kwargs)
        return wrapped
    return decorator
