# Changes to app.py (and base.html)

Everything else in your app.py stays. Your blueprints read `g.user`, so keep its shape.

## 1. Imports
```python
from blueprints import auth, doctor, lab, patient      # add auth (and guard once it works)
from models_auth import User                             # so create_all() makes the users table
```

## 2. Always require a real SECRET_KEY
Replace the `hosted and ... == DEV_KEY` check with:
```python
    if not (test_config or {}).get("TESTING") and app.config["SECRET_KEY"] == DEV_KEY:
        raise RuntimeError("Set SECRET_KEY to a long random value.")
```
Generate one: `python -c "import secrets; print(secrets.token_hex(32))"`

## 3. Register the blueprint
```python
    app.register_blueprint(auth.bp)
```

## 4. Replace `load_demo_user` with this
```python
    @app.before_request
    def load_user():
        g.user = None
        user_id = session.get("user_id")
        if user_id and request.endpoint != "static":
            account = db.session.get(User, user_id)
            if account:
                label, model = ROLES[account.role]
                row = db.session.get(model, account.profile_id)
                if row:
                    g.user = {"role": account.role, "role_label": label,
                              "id": row.id, "name": row.name}
```

## 5. Stop leaking every user's name to every visitor
Replace the context processor with:
```python
    DEMO_MODE = os.environ.get("DEMO_MODE") == "1"

    @app.context_processor
    def shared_values():
        groups = []
        if DEMO_MODE:                     # only the demo chooser needs these names
            for role, (label, model) in ROLES.items():
                rows = db.session.scalars(db.select(model).order_by(model.id))
                groups.append({"role": role, "label": label,
                               "people": [{"id": r.id, "name": r.name} for r in rows]})
        return {"current_user": g.get("user"), "demo_identities": groups, "demo_mode": DEMO_MODE,
                "csrf_token": csrf_token, "csrf_field": csrf_field,
                "disclaimer": DISCLAIMER_DEMO if DEMO_MODE else DISCLAIMER_LIVE}
```
and define near the top:
```python
DISCLAIMER_DEMO = DISCLAIMER   # your existing text
DISCLAIMER_LIVE = ("Prototype for a hackathon. Not a medical device and not for clinical "
                   "decisions. Do not enter real patient information.")
```

## 6. Turn the role switcher off (keep the routes so url_for() in templates still works)
At the top of BOTH `switch_role()` and `exit_role()`:
```python
        if not DEMO_MODE:
            abort(404)
```
Leave `DEMO_MODE` unset on Render. In index.html / base.html wrap the "pick an account" block in
`{% if demo_mode %}...{% endif %}` and show Log in / Register links otherwise:
```jinja
{% if current_user %}
  <form method="post" action="{{ url_for('auth.logout') }}">{{ csrf_field() }}<button>Log out</button></form>
{% else %}
  <a href="{{ url_for('auth.login') }}">Log in</a> · <a href="{{ url_for('auth.register') }}">Register</a>
{% endif %}
<a href="{{ url_for('auth.privacy') }}">Privacy</a>
```

## 7. Render environment variables
SECRET_KEY, DATABASE_URL (Render PostgreSQL), SESSION_COOKIE_SECURE=1, PUBLIC_URL=https://anti-microbial-resistance-t.onrender.com,
PYTHON_VERSION=3.12.8 (or similar), and for real email RESEND_API_KEY + MAIL_FROM.
Do not set DEMO_MODE.

## 8. Still needs a human look (I have not seen these files)
- services/permissions.py: make sure no route trusts session["identity"] or a form/URL field for who the user is,
  and that every doctor view checks the patient's consent in the database on each request.
- models.py: Patient may have required columns, so adjust `Patient(id=..., name=...)` in blueprints/auth.py.
- base.html: I assumed `{% block content %}`; rename in templates/auth/*.html if yours differs.
