# AMR Bridge

Biotechnology hackathon prototype connecting patient antibiotic history, laboratory
findings and doctor review, with patient-controlled sharing.

> **Synthetic data only.** The role switcher is a demonstration, **not authentication**:
> anyone who can open the site can act as any demo identity. Not a medical device.
> Never enter real patient information.

## Local startup (Python 3.11 or newer)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python seed.py                     # safe to run repeatedly
python app.py                      # http://127.0.0.1:5000
pytest -rs                         # tests/test_app.py must run, not be skipped
```

Without `DATABASE_URL`, data goes to `instance/amr_bridge.db`.
To reset the demo, stop the app, delete that file and run `python seed.py`.

## PostgreSQL

Set `DATABASE_URL=postgresql://user:password@host:5432/dbname` and a long random `SECRET_KEY`.

Tables are created with `create_all()`. It adds missing tables but does **not** change
existing ones. There are no migrations: after a model change, reset the database.

## Structure

```
app.py            app setup, demo role switcher, CSRF, errors
extensions.py     database object
models.py         11 tables
seed.py           synthetic demo data
blueprints/       patient.py, doctor.py, lab.py (routes)
services/         permissions.py, database.py, patterns.py, matching.py, pdf_report.py
templates/        base.html, index.html, error.html, patient/, doctor/, lab/
static/           css/app.css, js/app.js
config/rules.yaml pattern thresholds, aliases, AWaRe list
tests/            pytest
```

## Team workflow

Read `API_CONTRACT.md` first. Commit this foundation to `main` before anyone branches.
Then each person uses a branch (`patient-ui`, `doctor-ui`, `lab-ui`) and edits only
their own files (contract section 1).

## Deployment

`Procfile` and `render.yaml` are prepared but untested. Do not deploy yet.
