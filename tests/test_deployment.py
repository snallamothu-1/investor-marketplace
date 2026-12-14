"""Checks for the Vercel deployment setup (entrypoint, static files, settings).

These run locally; they cannot prove how Vercel itself behaves, only that the
project is laid out the way Vercel's Flask documentation requires.
"""

import re
from pathlib import Path

import psycopg2
from flask import Flask

from app import STATIC_FOLDER, create_app, secure_cookies_wanted
from app.db import ShortlistStore
from app.images import CREDITS_FILE, load_credits

ROOT = Path(__file__).resolve().parent.parent


def test_wsgi_entrypoint_exports_a_flask_app_with_debug_off():
    import wsgi
    assert isinstance(wsgi.app, Flask)
    assert wsgi.app.debug is False
    assert "app.run" not in (ROOT / "wsgi.py").read_text(encoding="utf-8").replace("app.run()", "")


def test_python_version_is_pinned_to_3_13():
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.13"


def test_static_files_live_in_vercels_public_folder():
    assert STATIC_FOLDER == ROOT / "public" / "static"
    assert not (ROOT / "app" / "static").exists()
    assert (STATIC_FOLDER / "css" / "style.css").is_file()
    assert (STATIC_FOLDER / "img" / "placeholder.svg").is_file()


def test_every_static_url_in_templates_points_to_a_public_file():
    names = set()
    for template in (ROOT / "app" / "templates").glob("*.html"):
        names |= set(re.findall(r"url_for\('static', filename='([^']+)'\)", template.read_text(encoding="utf-8")))
    assert names, "templates should reference static files"
    for name in names:
        assert (STATIC_FOLDER / name).is_file(), name


def test_local_flask_serves_the_same_static_urls(client):
    css = client.get("/static/css/style.css")
    assert css.status_code == 200 and "text/css" in css.content_type
    photo = load_credits()[0]["file"]
    image = client.get(f"/static/img/properties/{photo}")
    assert image.status_code == 200 and image.content_type == "image/jpeg"
    assert client.get("/static/img/properties/credits.json").status_code == 404  # moved to data/


def test_credits_are_read_from_data_not_public():
    assert CREDITS_FILE == ROOT / "data" / "image_credits.json"
    credits = load_credits()
    assert len(credits) == 30
    for credit in credits:
        assert (STATIC_FOLDER / "img" / "properties" / credit["file"]).is_file()


def test_vercelignore_keeps_secrets_out_and_runtime_files_in():
    rules = (ROOT / ".vercelignore").read_text(encoding="utf-8").split()
    assert ".env" in rules and "venv/" in rules
    for needed in ("app/", "data/", "public/", "db/", "wsgi.py", "requirements.txt"):
        assert needed not in rules


def test_secure_cookie_rule():
    assert secure_cookies_wanted({"VERCEL": "1", "VERCEL_ENV": "production"}) is True
    assert secure_cookies_wanted({"VERCEL": "1", "VERCEL_ENV": "preview"}) is True
    assert secure_cookies_wanted({"VERCEL": "1"}) is True
    assert secure_cookies_wanted({"VERCEL": "1", "VERCEL_ENV": "development"}) is False  # vercel dev, http
    assert secure_cookies_wanted({}) is False                                            # python run.py, http
    assert secure_cookies_wanted({"SESSION_COOKIE_SECURE": "1"}) is True


def test_secure_cookie_set_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    from tests.fakes import FakeStore
    app = create_app(store=FakeStore())
    assert app.config["SESSION_COOKIE_SECURE"] is True
    client = app.test_client()
    page = client.get("/property/P021", base_url="https://example.test").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    response = client.post("/shortlist/add", data={"property_id": "P021", "csrf_token": token},
                           base_url="https://example.test")
    cookie = response.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie


def test_creating_the_app_and_browsing_never_touch_the_database(monkeypatch):
    """No schema creation at startup or on page requests: a visitor with no
    shortlist cookie never causes a database connection."""
    def refuse(*args, **kwargs):
        raise AssertionError("database contacted")
    monkeypatch.setattr(psycopg2, "connect", refuse)
    app = create_app(store=ShortlistStore("postgresql://user:pw@unused.invalid/db"))
    client = app.test_client()
    for url in ("/", "/property/P021", "/credits", "/static/css/style.css"):
        assert client.get(url).status_code == 200, url


def test_schema_is_only_applied_by_the_cli_command():
    users = [p.relative_to(ROOT).as_posix() for p in (ROOT / "app").glob("*.py")
             if "init_schema(" in p.read_text(encoding="utf-8")]
    assert sorted(users) == ["app/__init__.py", "app/db.py"]  # the init-db command and its definition
    assert "init_schema" not in (ROOT / "wsgi.py").read_text(encoding="utf-8")
