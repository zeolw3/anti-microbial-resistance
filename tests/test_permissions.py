from models import AuditLog, Consent, CONSENT_CATEGORIES, Doctor, Patient
from seed import seed_database
from services import permissions
from services.database import get_doctor_patient_view, get_doctor_shared_patients


def ids(app):
    asha = Patient.query.filter_by(patient_code="P001").first()
    rao = Doctor.query.filter_by(doctor_code="DR001").first()
    mehta = Doctor.query.filter_by(doctor_code="DR002").first()
    return asha, rao, mehta


def test_asha_shared_everything_with_rao_only(app):
    asha, rao, mehta = ids(app)
    for category in CONSENT_CATEGORIES:
        assert permissions.has_consent(asha.id, rao.id, category)
        assert not permissions.has_consent(asha.id, mehta.id, category)
    assert not permissions.has_consent(asha.id, rao.id, "Made-up category")


def test_revoke_and_regrant(app):
    asha, rao, _ = ids(app)
    consent = Consent.query.filter_by(patient_id=asha.id, doctor_id=rao.id, category="Laboratory reports").first()
    permissions.revoke_consent(consent.id, patient_id=asha.id)
    assert not permissions.has_consent(asha.id, rao.id, "Laboratory reports")
    permissions.grant_consent(asha.id, rao.id, "Laboratory reports")
    assert permissions.has_consent(asha.id, rao.id, "Laboratory reports")


def test_patient_cannot_revoke_someone_elses_consent(app):
    asha, rao, _ = ids(app)
    ravi = Patient.query.filter_by(patient_code="P002").first()
    consent = Consent.query.filter_by(patient_id=asha.id, doctor_id=rao.id).first()
    try:
        permissions.revoke_consent(consent.id, patient_id=ravi.id)
        assert False, "should have raised"
    except PermissionError:
        pass


def test_doctor_view_hides_unshared_sections(app):
    asha, rao, mehta = ids(app)
    consent = Consent.query.filter_by(patient_id=asha.id, doctor_id=rao.id, category="Antibiotic history").first()
    permissions.revoke_consent(consent.id)
    view = get_doctor_patient_view(asha.id, rao.id)
    assert view["history"] is None and view["notes"] is not None
    assert get_doctor_patient_view(asha.id, mehta.id) is None


def test_shared_patient_lists(app):
    _, rao, mehta = ids(app)
    assert [i["patient"].patient_code for i in get_doctor_shared_patients(rao.id)] == ["P001"]
    assert get_doctor_shared_patients(mehta.id) == []


def test_seed_is_idempotent(app):
    from models import AntibioticCourse, LabReport, LabResult
    before = (Consent.query.count(), AntibioticCourse.query.count(), LabReport.query.count(), LabResult.query.count())
    seed_database()
    seed_database()
    after = (Consent.query.count(), AntibioticCourse.query.count(), LabReport.query.count(), LabResult.query.count())
    assert before == after


def test_seed_pattern_expectations(app):
    from services.patterns import get_patient_patterns
    asha = Patient.query.filter_by(patient_code="P001").first()
    ravi = Patient.query.filter_by(patient_code="P002").first()
    assert {f["rule_id"] for f in get_patient_patterns(asha.id)["flags"]} >= {"frequent_courses", "watch_reserve"}
    assert get_patient_patterns(ravi.id)["flags"] == []


def test_course_and_result_source_tags(app):
    from models import AntibioticCourse, LabResult
    assert {c.source for c in AntibioticCourse.query.all()} <= {"self-reported", "doctor-entered"}
    assert {r.source for r in LabResult.query.all()} == {"lab-entered"}
