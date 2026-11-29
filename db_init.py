"""Start-up database initialisation: create tables, load demo data once.

Called from create_app() in app.py. Safe to call from every Gunicorn worker:
on PostgreSQL a database-wide advisory lock makes the workers take turns, so
only the first one creates tables / seeds and the others find nothing to do.

All records seeded here are SYNTHETIC demonstration data.
"""
from contextlib import contextmanager

from sqlalchemy import text

from extensions import db
from models import Doctor, LaboratoryUser, Patient

# Arbitrary number that identifies "AMR Bridge start-up" to PostgreSQL.
LOCK_KEY = 7415092633


@contextmanager
def _startup_lock():
    """Hold a PostgreSQL advisory lock while the body runs (no-op on SQLite).

    The lock lives on its own connection. If this process dies, PostgreSQL
    releases the lock automatically when the connection closes.
    """
    if db.engine.dialect.name != "postgresql":
        yield
        return
    with db.engine.connect() as lock_conn:
        lock_conn.execute(text("SELECT pg_advisory_lock(:key)"), {"key": LOCK_KEY})
        try:
            yield
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
            lock_conn.commit()


def database_is_empty():
    """True when no demo identity (patient, doctor or lab user) exists yet."""
    return all(
        db.session.scalar(db.select(model.id).limit(1)) is None
        for model in (Patient, Doctor, LaboratoryUser)
    )


def init_database(app, seed_demo=True):
    """Create missing tables; if the database is empty, load the demo data.

    Must run inside an application context. Returns True only when this call
    seeded the demo data. Existing data is never modified: once any patient,
    doctor or lab user exists, seeding is skipped entirely (so a consent that a
    patient revoked is never restored).
    """
    with _startup_lock():
        db.create_all()  # only creates tables that are missing
        if not seed_demo or not database_is_empty():
            return False
        try:
            from seed import seed  # imported here: seed.py must not import app.py at load time
            seed()
        except Exception:
            db.session.rollback()
            # Keep serving (the health check must still pass) but make the failure obvious.
            app.logger.exception("Demo data seeding failed; the site is running without it.")
            return False
        app.logger.info("Synthetic demo data loaded into an empty database.")
        return True
