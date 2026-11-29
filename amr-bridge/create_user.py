"""Create or reset a login for a doctor, lab technician or existing patient.
Run from the folder that holds app.py:
    python create_user.py doctor DR001 rao@example.com
To do this on the hosted database, run it on your laptop with DATABASE_URL and
SECRET_KEY set to the same values Render uses."""
import getpass
import sys

from app import ROLES, app
from extensions import db
from models_auth import User

if len(sys.argv) != 4 or sys.argv[1] not in ROLES:
    sys.exit("Usage: python create_user.py <patient|doctor|lab> <PROFILE_ID> <email>")

role, profile_id, email = sys.argv[1], sys.argv[2], sys.argv[3].strip().lower()
with app.app_context():
    if db.session.get(ROLES[role][1], profile_id) is None:
        sys.exit(f"No {role} with id {profile_id}. Run seed.py first.")
    password = getpass.getpass("Password (at least 10 characters): ")
    if len(password) < 10:
        sys.exit("Password too short.")
    user = db.session.scalar(db.select(User).where(User.email == email)) or User(
        email=email, role=role, profile_id=profile_id)
    user.set_password(password)
    user.email_verified, user.failed_logins, user.locked_until = True, 0, None
    db.session.add(user)
    db.session.commit()
    print(f"Login ready for {email} ({role} {profile_id}).")
