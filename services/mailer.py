"""Send email through Resend's HTTP API (no extra dependency).
Without RESEND_API_KEY and MAIL_FROM it only logs the message, so the app
still works in development: copy the link from the server log."""
import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)


def send_email(to, subject, text):
    key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("MAIL_FROM")
    if not key or not sender:
        log.warning("EMAIL NOT SENT (mail not configured). to=%s subject=%s\n%s", to, subject, text)
        return False
    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps({"from": sender, "to": [to], "subject": subject, "text": text}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": "amr-bridge/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return True
    except Exception:
        log.exception("Could not send email to %s", to)
        return False
