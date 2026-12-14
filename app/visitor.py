"""Anonymous visitor identity and CSRF protection.

Visitor ID
    A random UUID stored in Flask's session cookie. The cookie is signed
    with SECRET_KEY, so a visitor cannot forge someone else's ID. It is
    created only when the visitor first saves a property, and it lasts a
    year. Clearing cookies, using another browser or another device, or
    changing SECRET_KEY starts a new, empty shortlist; there is no account
    to recover the old one.

CSRF token
    A random token also kept in the session. Every form that changes data
    sends it back in a hidden field; a POST without the matching token is
    rejected, so other websites cannot submit forms on a visitor's behalf.
"""

import hmac
import secrets
import uuid
from urllib.parse import urlsplit

from flask import abort, request, session, url_for

VISITOR_KEY = "visitor_id"
CSRF_KEY = "csrf_token"


def visitor_id(create=False):
    """The visitor's ID, or None if they have not saved anything yet.

    With create=True a new random ID is stored in the (permanent) session.
    A malformed value in the cookie is treated as missing.
    """
    raw = session.get(VISITOR_KEY)
    try:
        return str(uuid.UUID(str(raw))) if raw else _new_visitor() if create else None
    except ValueError:
        return _new_visitor() if create else None


def _new_visitor():
    value = str(uuid.uuid4())
    session[VISITOR_KEY] = value
    session.permanent = True
    return value


def csrf_token():
    """The session's CSRF token, created on first use (for templates)."""
    token = session.get(CSRF_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_KEY] = token
    return token


def check_csrf():
    """Reject any state-changing request without the session's token."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    expected = session.get(CSRF_KEY)
    sent = request.form.get(CSRF_KEY, "")
    if not expected or not hmac.compare_digest(str(expected), str(sent)):
        abort(400, description="This form has expired or did not come from BrickWise. "
                               "Please reload the page and try again.")


def safe_next(target, fallback_endpoint="main.index"):
    """Only allow redirects back to a page on this site (prevents open redirects)."""
    target = (target or "").strip()
    parts = urlsplit(target)
    if target.startswith("/") and not target.startswith("//") and "\\" not in target \
            and not parts.scheme and not parts.netloc:
        return target
    return url_for(fallback_endpoint)


def current_path():
    """The current page with its query string, for 'return here after saving'."""
    return request.full_path.rstrip("?") if request.query_string else request.path
