"""End-to-end tests: routes, database, consent and seed data."""
import pytest

pytest.importorskip("flask_sqlalchemy", reason="Run: pip install -r requirements.txt")

from app import create_app                       # noqa: E402
from extensions import db                        # noqa: E402
from models import (AntibioticCourse, ClinicalNote, Consent, LabReport, LabResult,  # noqa: E402
                    PatientNote)
from seed import seed                            # noqa: E402
from services import database as data            # noqa: E402
from services.permissions import has_consent     # noqa: E402


@pytest.fixture
def app(tmp_path):
    application = create_app({
        "TESTING": True, "CSRF_ENABLED": False,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
    })
    with application.app_context():
        seed()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, identity):
    assert client.post("/demo/switch", data={"identity": identity}).status_code == 302


def count(app, model):
    with app.app_context():
        return len(list(db.session.scalars(db.select(model))))


def consent_id(app, category):
    with app.app_context():
        return db.session.scalar(db.select(Consent).where(
            Consent.patient_id == "P001", Consent.category == category,
            Consent.revoked_at.is_(None))).id


def test_contract_routes_exist(app):
    found = {(r.endpoint, r.rule, m) for r in app.url_map.iter_rules()
             for m in r.methods if m in ("GET", "POST")}
    expected = {
        ("patient.dashboard", "/patient/", "GET"),
        ("patient.add_course", "/patient/course/add", "POST"),
        ("patient.add_note", "/patient/note/add", "POST"),
        ("patient.share_record", "/patient/share", "POST"),
        ("patient.revoke_consent", "/patient/share/<int:consent_id>/revoke", "POST"),
        ("doctor.dashboard", "/doctor/", "GET"),
        ("doctor.patient_detail", "/doctor/patient/<patient_id>", "GET"),
        ("doctor.add_clinical_note", "/doctor/patient/<patient_id>/note/add", "POST"),
        ("doctor.download_report", "/doctor/patient/<patient_id>/report.pdf", "GET"),
        ("lab.dashboard", "/lab/", "GET"),
        ("lab.add_report", "/lab/report/add", "POST"),
        ("lab.add_result", "/lab/report/<int:report_id>/result/add", "POST"),
    }
    assert expected <= found


def test_seed_is_idempotent(app):
    models = (AntibioticCourse, PatientNote, Consent, LabReport, LabResult)
    before = [count(app, m) for m in models]
    with app.app_context():
        seed()
    assert [count(app, m) for m in models] == before == [9, 1, 4, 2, 2]


def test_restart_does_not_restore_revoked_consent(app, client):
    login(client, "patient:P001")
    client.post(f"/patient/share/{consent_id(app, 'patient_notes')}/revoke")
    with app.app_context():
        seed()
        assert not has_consent("P001", "DR001", "patient_notes")


def test_seed_story(app):
    with app.app_context():
        asha = {f["code"] for f in data.get_patient_patterns("P001")["flags"]}
        assert asha == {"frequent_courses", "prescription_gap", "watch_reserve",
                        "missing_prescription"}
        assert data.get_patient_patterns("P002")["flags"] == []
        names = {m["antibiotic_name"] for m in data.match_exposure_to_lab("P001")["matches"]}
        assert names == {"ciprofloxacin", "levofloxacin"}
        assert data.get_doctor_shared_patients("DR002") == []
        assert [p["patient"]["id"] for p in data.get_doctor_shared_patients("DR001")] == ["P001"]


@pytest.mark.parametrize("identity, url", [
    ("patient:P001", "/patient/"), ("doctor:DR001", "/doctor/"),
    ("doctor:DR001", "/doctor/patient/P001"), ("lab:LAB001", "/lab/"),
])
def test_pages_render(client, identity, url):
    login(client, identity)
    assert client.get(url).status_code == 200


def test_home_page_without_login(client):
    assert client.get("/").status_code == 200
    assert client.get("/patient/").status_code == 302


@pytest.mark.parametrize("identity, url", [
    ("lab:LAB001", "/patient/"), ("lab:LAB001", "/doctor/patient/P001"),
    ("lab:LAB001", "/doctor/patient/P001/report.pdf"),
    ("patient:P001", "/doctor/"), ("patient:P001", "/lab/"), ("doctor:DR001", "/patient/"),
    ("doctor:DR002", "/doctor/patient/P001"), ("doctor:DR001", "/doctor/patient/P003"),
    ("doctor:DR001", "/doctor/patient/P999"),
    ("doctor:DR002", "/doctor/patient/P001/report.pdf"),
])
def test_forbidden(client, identity, url):
    login(client, identity)
    assert client.get(url).status_code == 403


def test_lab_page_hides_private_data(client):
    login(client, "lab:LAB001")
    page = client.get("/lab/").get_data(as_text=True)
    # The demo role switcher in the header lists identity names; check the page body.
    page = page.split("<main", 1)[1].split("</main>", 1)[0]
    for private in ("Asha", "burning urination", "azithromycin (started",
                    "Synthetic demo entry", "Frequent antibiotic courses"):
        assert private not in page


def test_revoke_blocks_only_that_category(app, client):
    notes_consent = consent_id(app, "patient_notes")
    login(client, "patient:P001")
    client.post(f"/patient/share/{notes_consent}/revoke")
    login(client, "doctor:DR001")
    page = client.get("/doctor/patient/P001").get_data(as_text=True)
    assert "burning urination" not in page and "SYN-UR-001" in page


def test_pattern_only_consent_hides_courses(app, client):
    login(client, "patient:P001")
    client.post("/patient/share", data={"doctor_id": "DR002", "categories": "pattern_analysis"})
    with app.app_context():
        view = data.get_doctor_patient_view("P001", "DR002")
    assert view["courses"] is None and view["exposure_matches"] is None
    assert all(f["evidence"] == [] and f["course_ids"] == [] for f in view["patterns"]["flags"])


def test_patient_cannot_revoke_another_patients_consent(app, client):
    target = consent_id(app, "lab_reports")
    login(client, "patient:P002")
    assert client.post(f"/patient/share/{target}/revoke").status_code == 404
    with app.app_context():
        assert has_consent("P001", "DR001", "lab_reports")


def test_share_with_invalid_category_saves_nothing(app, client):
    login(client, "patient:P003")
    client.post("/patient/share", data={"doctor_id": "DR001",
                                        "categories": ["patient_notes", "everything"]})
    assert count(app, Consent) == 4


def test_add_course_saves_and_ignores_forged_fields(app, client):
    login(client, "patient:P003")
    client.post("/patient/course/add", data={
        "antibiotic_name": "Cefixime", "start_date": "2026-11-01",
        "source": "doctor-entered", "patient_id": "P001"})
    with app.app_context():
        newest = data.get_patient_history("P003")[0]
    assert (newest["antibiotic_name"], newest["source"]) == ("cefixime", "self-reported")
    assert count(app, AntibioticCourse) == 10


@pytest.mark.parametrize("form", [
    {"antibiotic_name": "", "start_date": "2026-11-01"},
    {"antibiotic_name": "cefixime", "start_date": "not-a-date"},
    {"antibiotic_name": "cefixime", "start_date": "2099-01-01"},
    {"antibiotic_name": "cefixime", "start_date": "2026-11-05", "end_date": "2026-11-01"},
])
def test_invalid_course_is_not_saved(app, client, form):
    login(client, "patient:P003")
    client.post("/patient/course/add", data=form)
    assert count(app, AntibioticCourse) == 9


def test_add_patient_note(app, client):
    login(client, "patient:P002")
    client.post("/patient/note/add", data={"note_text": "Synthetic"})
    assert count(app, PatientNote) == 2


def test_clinical_note_needs_consent_and_is_private_to_author(app, client):
    login(client, "doctor:DR002")
    url = "/doctor/patient/P001/note/add"
    assert client.post(url, data={"note_text": "x"}).status_code == 403
    assert count(app, ClinicalNote) == 0
    login(client, "doctor:DR001")
    assert client.post(url, data={"note_text": "Rao only"}).status_code == 302
    with app.app_context():
        assert data.get_clinical_notes("P001", "DR002") == []
        assert len(data.get_clinical_notes("P001", "DR001")) == 1


def test_pdf_download(client):
    login(client, "doctor:DR001")
    response = client.get("/doctor/patient/P001/report.pdf")
    assert response.status_code == 200 and response.data.startswith(b"%PDF")


def test_lab_report_and_result(app, client):
    login(client, "lab:LAB001")
    client.post("/lab/report/add", data={
        "patient_id": "P003", "sample_id": "SYN-NEW", "specimen_type": "urine",
        "collected_on": "2026-11-20"})
    with app.app_context():
        report = next(r for r in data.get_technician_cases("LAB001") if r["sample_id"] == "SYN-NEW")
        assert data.get_patient_lab_reports("P003") == []       # not yet reported
    url = f"/lab/report/{report['id']}/result/add"
    form = {"organism": "E. coli", "antibiotic_name": "Nitrofurantoin",
            "interpretation": "S", "source": "self-reported"}
    client.post(url, data=form)
    client.post(url, data=form)                                  # duplicate is rejected
    with app.app_context():
        saved = data.get_patient_lab_reports("P003")[0]["results"]
    assert [(r["antibiotic_name"], r["source"]) for r in saved] == [("nitrofurantoin", "lab-entered")]


def test_result_for_unknown_report_is_404(client):
    login(client, "lab:LAB001")
    assert client.post("/lab/report/999/result/add", data={}).status_code == 404


def test_csrf_is_required(app):
    app.config["CSRF_ENABLED"] = True
    client = app.test_client()
    assert client.post("/demo/switch", data={"identity": "patient:P001"}).status_code == 400
    client.get("/")
    with client.session_transaction() as session:
        token = session["csrf_token"]
    response = client.post("/demo/switch",
                           data={"identity": "patient:P001", "csrf_token": token})
    assert response.status_code == 302


def test_postgres_url_is_rewritten():
    assert data.resolve_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
