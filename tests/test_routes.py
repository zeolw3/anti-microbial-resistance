from models import AntibioticCourse, ClinicalNote, Consent, LabReport, LaboratoryUser, Patient
from extensions import db
from tests.conftest import login


def test_contract_endpoints_exist(app):
    names = {rule.endpoint for rule in app.url_map.iter_rules()}
    assert {"patient.dashboard", "patient.add_course", "patient.add_note", "patient.share_record",
            "patient.revoke_consent", "doctor.dashboard", "doctor.patient_detail",
            "doctor.add_clinical_note", "doctor.download_report", "lab.dashboard", "lab.add_report",
            "lab.add_result", "index", "switch_role", "clear_role"} <= names


def test_pages_need_a_demo_identity(client):
    assert client.get("/patient/").status_code == 302
    assert client.get("/").status_code == 200


def test_wrong_role_is_forbidden(client):
    login(client, "lab:LAB001")
    assert client.get("/doctor/").status_code == 403
    assert client.get("/patient/").status_code == 403
    assert client.get("/doctor/patient/1").status_code == 403


def test_patient_add_course_is_saved_as_self_reported(client):
    login(client, "patient:P003")
    response = client.post("/patient/course/add", data={"antibiotic_name": "Azithromycin", "start_date": "2026-10-01"})
    assert response.status_code == 302
    course = AntibioticCourse.query.filter_by(antibiotic_name="azithromycin").one()
    assert course.source == "self-reported" and course.who_category == "Watch"


def test_patient_bad_date_is_not_saved(client):
    login(client, "patient:P003")
    client.post("/patient/course/add", data={"antibiotic_name": "x", "start_date": "not-a-date"})
    assert AntibioticCourse.query.filter_by(antibiotic_name="x").count() == 0


def test_share_then_doctor_can_view_and_revoke_hides(client):
    login(client, "patient:P002")
    ravi = Patient.query.filter_by(patient_code="P002").first()
    client.post("/patient/share", data={"doctor_code": "DR002", "categories": ["Antibiotic history"]})
    login(client, "doctor:DR002")
    page = client.get(f"/doctor/patient/{ravi.id}")
    assert page.status_code == 200 and b"cephalexin" in page.data
    login(client, "patient:P002")
    consent = Consent.query.filter_by(patient_id=ravi.id, is_active=True).one()
    client.post(f"/patient/share/{consent.id}/revoke")
    login(client, "doctor:DR002")
    assert client.get(f"/doctor/patient/{ravi.id}").status_code == 403


def test_doctor_without_consent_is_blocked_everywhere(client):
    asha = Patient.query.filter_by(patient_code="P001").first()
    login(client, "doctor:DR002")
    assert client.get(f"/doctor/patient/{asha.id}").status_code == 403
    assert client.get(f"/doctor/patient/{asha.id}/report.pdf").status_code == 403
    assert client.post(f"/doctor/patient/{asha.id}/note/add", data={"note_text": "hi"}).status_code == 403
    assert ClinicalNote.query.count() == 0


def test_lab_category_hidden_when_not_shared(client):
    asha = Patient.query.filter_by(patient_code="P001").first()
    login(client, "patient:P001")
    consent = Consent.query.filter_by(patient_id=asha.id, category="Laboratory reports", is_active=True).one()
    client.post(f"/patient/share/{consent.id}/revoke")
    login(client, "doctor:DR001")
    page = client.get(f"/doctor/patient/{asha.id}")
    assert page.status_code == 200 and b"SYN-URI-0001" not in page.data


def test_doctor_pdf_and_clinical_note(client):
    asha = Patient.query.filter_by(patient_code="P001").first()
    login(client, "doctor:DR001")
    pdf = client.get(f"/doctor/patient/{asha.id}/report.pdf")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")
    client.post(f"/doctor/patient/{asha.id}/note/add", data={"note_text": "Review in two weeks."})
    assert ClinicalNote.query.count() == 1


def test_lab_flow_and_isolation(client):
    login(client, "lab:LAB001")
    page = client.get("/lab/")
    assert page.status_code == 200 and b"SYN-URI-0001" in page.data
    assert b"amoxicillin" not in page.data and b"azithromycin" not in page.data  # no antibiotic history
    client.post("/lab/report/add", data={"patient_code": "P003", "sample_id": "SYN-URI-0002",
                                         "specimen_type": "Urine culture", "collection_date": "2026-10-02"})
    report = LabReport.query.filter_by(sample_id="SYN-URI-0002").one()
    client.post(f"/lab/report/{report.id}/result/add", data={"antibiotic_name": "nitrofurantoin", "interpretation": "S"})
    assert report.results[0].source == "lab-entered"
    # another technician cannot touch it
    other = LaboratoryUser(lab_code="LAB002", name="Other", lab_name="Other lab")
    db.session.add(other)
    db.session.commit()
    login(client, "lab:LAB002")
    assert client.post(f"/lab/report/{report.id}/result/add",
                       data={"antibiotic_name": "ciprofloxacin", "interpretation": "R"}).status_code == 403
