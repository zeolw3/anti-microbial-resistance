# AMR Bridge - API and Data Contract

Follow this file exactly. If something you need is missing, ask the backend owner.
You should **not** edit `app.py`, `extensions.py`, `models.py`, `blueprints/`,
`services/`, `seed.py` or the database structure.

All data is synthetic. The role switcher is **not** authentication.

## 1. Who owns which files

| Developer | Files you may create or edit |
|---|---|
| Patient dashboard | `templates/patient/*`, `static/css/patient.css`, `static/js/patient.js` |
| Doctor dashboard | `templates/doctor/*`, `static/css/doctor.css`, `static/js/doctor.js` |
| Lab dashboard | `templates/lab/*`, `static/css/lab.css`, `static/js/lab.js` |
| Backend (lead) | everything else |

The templates already there are working placeholders. Replace their contents,
but keep the file names:
`patient/dashboard.html`, `doctor/dashboard.html`, `doctor/patient_detail.html`, `lab/dashboard.html`.

## 2. Template rules

```jinja
{% extends "base.html" %}
{% block title %}Patient - AMR Bridge{% endblock %}
{% block head_extra %}<link rel="stylesheet" href="{{ url_for('static', filename='css/patient.css') }}">{% endblock %}
{% block content %} ... {% endblock %}
{% block scripts %}<script src="{{ url_for('static', filename='js/patient.js') }}"></script>{% endblock %}
```

* **Every POST form must contain `{{ csrf_field() }}`**, otherwise the server returns 400.
  From JavaScript, send the same `csrf_token` form field (use `FormData(form)`).
* Forms are ordinary form posts (`application/x-www-form-urlencoded` or multipart). There is no JSON API.
* Build every URL with `url_for()`.
* Never use `|safe` on any data value.
* `base.html` already shows flash messages (`success`, `error`) and the synthetic-data disclaimer.
* Dates are strings `YYYY-MM-DD`. Timestamps are strings `YYYY-MM-DD HH:MM UTC`. Empty values are `None`.
* Shared CSS classes: `card`, `grid`, `btn`, `btn--secondary`, `btn--block`, `form`, `check`,
  `inline-row`, `table-wrap`, `table`, `badge`, `badge--review`, `badge--info`, `muted`.
* CSS variables: `--white --bg --text --muted --teal --teal-light --green --blue --blue-light --red --border --radius --space --font`.
* `<form data-confirm="Are you sure?">` asks for confirmation.

### Available in every template

| Name | Value |
|---|---|
| `current_user` | `None` or `{role, role_label, id, name}`; role is `patient`, `doctor` or `lab` |
| `demo_identities` | list of `{role, label, people: [{id, name}]}` |
| `csrf_field()` | hidden CSRF input |
| `csrf_token()` | token string |
| `disclaimer` | synthetic-data text |

## 3. Routes

Failure behaviour for all dashboard routes: no identity selected -> 302 to `/` with a message;
wrong role -> 403; missing/wrong CSRF token on POST -> 400.

Successful and invalid form posts both answer with **302** back to the page.
Read the flash message to tell them apart. Invalid input saves nothing.
Typed values are not preserved after an error, so use HTML `required` / `maxlength`.

### Common (backend)

| Endpoint | Method and URL | Fields | Result |
|---|---|---|---|
| `index` | GET `/` | - | Home page |
| `switch_role` | POST `/demo/switch` | `identity` = `patient:P001`, `doctor:DR001`, `lab:LAB001`, ... | 302 to that dashboard |
| `exit_role` | POST `/demo/exit` | - | 302 to `/` |
| `health` | GET `/health` | - | `{"status": "ok"}` |

### Patient (the patient is always the selected identity; no `patient_id` field)

| Endpoint | Method and URL | Result / errors |
|---|---|---|
| `patient.dashboard` | GET `/patient/` | 200 |
| `patient.add_course` | POST `/patient/course/add` | 302 to dashboard |
| `patient.add_note` | POST `/patient/note/add` | 302 to dashboard |
| `patient.share_record` | POST `/patient/share` | 302 to dashboard |
| `patient.revoke_consent` | POST `/patient/share/<consent_id>/revoke` | 302; 404 if not this patient's consent. `url_for('patient.revoke_consent', consent_id=c.id)` |

**`patient.add_course` fields** (source is always set to `self-reported` by the server)

| Field | Required | Rules |
|---|---|---|
| `antibiotic_name` | yes | generic name, max 100; stored lower case, aliases applied |
| `start_date` | yes | date, not in the future, year 1900 or later |
| `end_date` | no | not before `start_date`, not in the future |
| `brand_name` | no | max 100 |
| `dose` | no | max 100 |
| `frequency` | no | max 100 |
| `reason` | no | max 255 |
| `prescription_date` | no | not after `start_date`; blank = no prescription recorded |
| `prescriber_name` | no | max 100; needs `prescription_date` |

**`patient.add_note` fields:** `note_text` (required, max 2000), `note_date` (optional, default today).

**`patient.share_record` fields:** `doctor_id` (required), `categories` (one or more checkboxes,
all with `name="categories"`; values `antibiotic_history`, `patient_notes`, `lab_reports`,
`pattern_analysis`). One invalid value means nothing is shared. Re-sharing does not duplicate.

**`patient.revoke_consent` fields:** only the CSRF field. One consent = one doctor + one category.

### Doctor

| Endpoint | Method and URL | Result / errors |
|---|---|---|
| `doctor.dashboard` | GET `/doctor/` | 200 |
| `doctor.patient_detail` | GET `/doctor/patient/<patient_id>` | 200; 403 if no active consent (also for unknown IDs) |
| `doctor.add_clinical_note` | POST `/doctor/patient/<patient_id>/note/add` | field `note_text` (required, max 4000); 302 to detail page; 403 if no active consent |
| `doctor.download_report` | GET `/doctor/patient/<patient_id>/report.pdf` | PDF attachment; 403 if no active consent |

### Laboratory

| Endpoint | Method and URL | Result / errors |
|---|---|---|
| `lab.dashboard` | GET `/lab/` | 200 |
| `lab.add_report` | POST `/lab/report/add` | 302 to dashboard |
| `lab.add_result` | POST `/lab/report/<report_id>/result/add` | 302; 404 if the report is not assigned to this technician. `url_for('lab.add_result', report_id=r.id)` |

**`lab.add_report` fields**

| Field | Required | Rules |
|---|---|---|
| `patient_id` | yes | from the sample requisition, e.g. `P001` |
| `sample_id` | yes | max 50, unique, stored upper case |
| `specimen_type` | yes | `urine`, `blood`, `sputum`, `wound swab`, `stool`, `other` |
| `collected_on` | yes | date, not in the future |
| `reported_on` | no | not before `collected_on`; giving it marks the report `reported` |
| `lab_notes` | no | max 2000 |

A new `sample_id` registers a case assigned to you. Reusing the ID of **your own, still `assigned`**
case with the same patient replaces its specimen type, dates and notes (send them all;
a blank field is cleared). Any other reuse is rejected.

**`lab.add_result` fields:** `organism` (required, max 100), `antibiotic_name` (required, max 100),
`interpretation` (required: `S`, `I`, `R`), `mic_value` (optional text, max 30).
The same organism + antibiotic cannot be added twice. Adding a result marks the report `reported`
and fills `reported_on` with today if empty. Source is always `lab-entered`.

## 4. Data each dashboard receives

### `patient/dashboard.html`
`patient`, `courses` [Course], `notes` [Note], `lab_reports` [Report, reported only],
`patterns` Patterns, `exposure_matches` Matches, `consents` [Consent], `access_log` [Log, newest 20],
`doctors` [Doctor], `consent_categories` [`{key, label}`], `antibiotic_names` [str]

### `doctor/dashboard.html`
`doctor` Doctor, `shared_patients` [`{patient: Patient, categories: [key], category_labels: [str]}`]

### `doctor/patient_detail.html`

| Variable | Present when consent includes | Otherwise |
|---|---|---|
| `patient` (Patient) | any category | page is 403 |
| `granted_categories` [key] | any | |
| `category_labels` {key: label} | any | |
| `courses` [Course] | `antibiotic_history` | `none` |
| `notes` [Note] | `patient_notes` | `none` |
| `lab_reports` [Report, reported only] | `lab_reports` | `none` |
| `patterns` Patterns | `pattern_analysis` (without `antibiotic_history`, each flag's `course_ids` and `evidence` are empty) | `none` |
| `exposure_matches` Matches | `pattern_analysis` **and** `antibiotic_history` **and** `lab_reports` | `none` |
| `clinical_notes` [ClinicalNote] | any; only notes written by this doctor | |

Test `{% if courses is none %}` for "not shared". An empty list means "shared, nothing recorded".

### `lab/dashboard.html`
`technician` `{id, name}`, `cases` [Report, assigned to this technician, both statuses],
`specimen_types` [str], `interpretations` [`{code, label}`], `antibiotic_names` [str].
No patient names, history, notes, clinical notes or patterns are passed.

### Shapes

| Shape | Keys |
|---|---|
| Patient | `id, name, birth_year, sex` |
| Doctor | `id, name, specialty` |
| Course | `id, patient_id, antibiotic_name, brand_name, aware_category` (`Access`, `Watch`, `Reserve`, `Unclassified`)`, start_date, end_date, dose, frequency, reason, source, entered_by_doctor_id, prescription` (`None` or `{id, prescribed_on, prescriber_name, doctor_id}`) |
| Note | `id, patient_id, note_date, note_text, created_at` |
| Report | `id, patient_id, technician_id, sample_id, specimen_type, collected_on, reported_on, status` (`assigned`, `reported`)`, lab_notes, source, results` [Result] |
| Result | `id, report_id, organism, antibiotic_name, interpretation, mic_value, source, entered_by_id, created_at` |
| ClinicalNote | `id, patient_id, doctor_id, note_text, created_at` |
| Consent | `id, doctor_id, doctor_name, category, category_label, granted_at, revoked_at, active` |
| Log | `id, actor_role, actor_id, action, category, outcome, created_at` |
| Patterns | `{flags: [{code, severity` (`review`, `info`)`, title, message, course_ids, evidence}], note}` |
| Matches | `{matches: [{antibiotic_name, organism, interpretation, report_id, sample_id, collected_on, exposures: [{course_id, start_date, end_date, source, timing}]}], disclaimer}` |

Show `patterns.note` and `exposure_matches.disclaimer` wherever you show flags or matches.
Do not word anything as "caused", "resistant because of" or "misuse".

## 5. Roles and consent

Records are private by default. Checks run on the server on every request.

| Information | Patient (own) | Doctor | Lab |
|---|---|---|---|
| Name, birth year, sex | yes | with any active consent | no (patient ID only)* |
| Courses and prescriptions | read, add | `antibiotic_history` | no |
| Patient notes | read, add | `patient_notes` | no |
| Lab reports and results | read (reported) | `lab_reports` | assigned cases: read, add |
| Pattern flags | read | `pattern_analysis` | no |
| Exposure matches | read | all three above | no |
| Clinical notes | no | author only, while any consent is active | no |
| Consents | read, grant, revoke | categories granted to them | no |
| Access log | read | no | no |
| PDF report | no route | consented sections + own clinical notes | no |

\* The demo role switcher lists all demo names on every page. That is a demo convenience,
not part of any record view.

Revoking applies from the next request. PDFs already downloaded cannot be recalled.

## 6. Database fields

PK = primary key, FK = foreign key, `*` = required.

| Table (model) | Fields |
|---|---|
| `patients` (Patient) | `id`* PK str(10), `name`* str(100), `birth_year` int, `sex` str(20), `created_at`* datetime |
| `doctors` (Doctor) | `id`* PK str(10), `name`* str(100), `specialty` str(100), `created_at`* datetime |
| `laboratory_users` (LaboratoryUser) | `id`* PK str(10), `name`* str(100), `created_at`* datetime |
| `antibiotic_courses` (AntibioticCourse) | `id`* PK int, `patient_id`* FK patients, `antibiotic_name`* str(100), `brand_name` str(100), `start_date`* date, `end_date` date, `dose` str(100), `frequency` str(100), `reason` str(255), `source`* str(20) `self-reported`/`doctor-entered`, `entered_by_doctor_id` FK doctors, `created_at`* datetime |
| `patient_notes` (PatientNote) | `id`* PK int, `patient_id`* FK patients, `note_date`* date, `note_text`* text, `created_at`* datetime |
| `prescriptions` (Prescription) | `id`* PK int, `course_id`* FK antibiotic_courses (unique), `prescribed_on`* date, `prescriber_name` str(100), `doctor_id` FK doctors, `created_at`* datetime |
| `lab_reports` (LabReport) | `id`* PK int, `patient_id`* FK patients, `technician_id`* FK laboratory_users, `sample_id`* str(50) unique, `specimen_type`* str(50), `collected_on`* date, `reported_on` date, `status`* str(20), `lab_notes` text, `source`* = `lab-entered`, `created_at`* datetime |
| `lab_results` (LabResult) | `id`* PK int, `report_id`* FK lab_reports, `organism`* str(100), `antibiotic_name`* str(100), `interpretation`* str(1), `mic_value` str(30), `source`* = `lab-entered`, `entered_by_id`* FK laboratory_users, `created_at`* datetime; unique (`report_id`, `organism`, `antibiotic_name`) |
| `consents` (Consent) | `id`* PK int, `patient_id`* FK patients, `doctor_id`* FK doctors, `category`* str(30), `granted_at`* datetime, `revoked_at` datetime (empty = active); one active row per patient+doctor+category |
| `clinical_notes` (ClinicalNote) | `id`* PK int, `patient_id`* FK patients, `doctor_id`* FK doctors, `note_text`* text, `created_at`* datetime |
| `audit_logs` (AuditLog) | `id`* PK int, `actor_role`* str(20), `actor_id`* str(10), `action`* str(50), `patient_id` FK patients, `category` str(30), `outcome`* `allowed`/`denied`, `details` str(255), `created_at`* datetime |

## 7. Shared Python functions (backend use)

| Function | File | Consent checked? |
|---|---|---|
| `get_patient_history(patient_id)` | services/database.py | no |
| `get_patient_notes(patient_id)` | services/database.py | no |
| `get_patient_lab_reports(patient_id)` | services/database.py | no |
| `get_patient_patterns(patient_id)` | services/database.py | no |
| `match_exposure_to_lab(patient_id)` | services/database.py | no |
| `get_doctor_shared_patients(doctor_id)` | services/database.py | lists active consents only |
| `get_doctor_patient_view(patient_id, doctor_id)` | services/database.py | **yes - use for anything a doctor sees** |
| `save_patient_course(patient_id, antibiotic_name, start_date, source, ...)` | services/database.py | no |
| `save_lab_report(patient_id, technician_id, sample_id, specimen_type, collected_on, ...)` | services/database.py | assignment |
| `save_lab_result(report_id, technician_id, organism, antibiotic_name, interpretation, mic_value)` | services/database.py | assignment |
| `has_consent(patient_id, doctor_id, category)` | services/permissions.py | the check |
| `check_doctor_consent(patient_id, doctor_id, category)` | services/permissions.py | check + logs denial |
| `grant_consent(patient_id, doctor_id, category)` / `revoke_consent(consent_id, patient_id)` | services/permissions.py | ownership on revoke |
| `generate_patient_pdf(patient_id, doctor_id)` | services/pdf_report.py | **yes** |

## 8. Pattern rules (`config/rules.yaml`)

| Code | Default | Severity |
|---|---|---|
| `frequent_courses` | 3 or more course start dates no more than 90 days apart | review |
| `prescription_gap` | course **start date** more than 14 days after its **prescription date** | review |
| `watch_reserve` | 3 or more Watch/Reserve course start dates no more than 365 days apart | review |
| `missing_prescription` | no prescription recorded | info |

Windows are checked across the whole recorded history, not only the period up to today.
Matching lists a recorded course beside an `R` result for the **same generic name** only,
including courses started after sample collection (labelled in `timing`).

## 9. Demo data

| ID | Who | Seeded state |
|---|---|---|
| P001 | Asha | 4 courses, 1 note, all categories shared with DR001, report SYN-UR-001 (E. coli; ciprofloxacin R, levofloxacin R) |
| P002 | Ravi | 3 spread-out prescribed courses, no flags, not shared, open case SYN-UR-002 |
| P003 | Dev | 2 courses, not shared |
| DR001 / DR002 | Dr. Rao / Dr. Mehta | DR002 starts with no shared patients |
| LAB001 | Technician | assigned both sample cases |
