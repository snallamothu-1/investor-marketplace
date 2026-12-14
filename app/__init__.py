"""BrickWise application package.

`create_app()` is an "application factory": it builds and returns a
configured Flask app. Tests and the local runner both call it, so every
copy of the app is set up the same way.

Settings come from environment variables. Locally they are read from the
project's .env file; on a host such as Vercel they are set in its dashboard.
    SECRET_KEY    signs the session cookie (visitor ID and CSRF token). Required.
                  Keep it the same across restarts and redeployments, or every
                  visitor's cookie becomes invalid and their shortlist is lost.
    DATABASE_URL  PostgreSQL connection string for the shortlist.
    SESSION_COOKIE_SECURE=1  force HTTPS-only cookies outside Vercel (optional).

CSS and images live in public/static/. Vercel's CDN serves the public/ folder
directly (so public/static/css/style.css is /static/css/style.css), and Flask is
pointed at the same folder so the URLs are identical when running locally.
"""

import os
from datetime import timedelta
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask

from app.formatting import format_currency, format_number, format_percent

# Project root = the folder that contains this "app" package.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "properties.json"
STATIC_FOLDER = PROJECT_ROOT / "public" / "static"


def secure_cookies_wanted(environ=os.environ):
    """True when session cookies must only travel over HTTPS.

    Vercel sets VERCEL=1 and VERCEL_ENV (production, preview or development).
    Deployments are HTTPS-only, so cookies are Secure there; `vercel dev` and
    `python run.py` use plain http://localhost, so they are not.
    """
    if environ.get("SESSION_COOKIE_SECURE") == "1":
        return True
    return bool(environ.get("VERCEL")) and environ.get("VERCEL_ENV") != "development"


def create_app(data_file=None, store=None, config=None):
    """Create and configure the Flask application.

    data_file  use a different listings file (tests)
    store      use a different shortlist store (tests use a fake)
    config     extra Flask settings (tests)
    """
    # Variables already set in the environment win over .env (override=False).
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    app = Flask(__name__, static_folder=str(STATIC_FOLDER), static_url_path="/static")
    app.config.update(
        DATA_FILE=Path(data_file) if data_file else DEFAULT_DATA_FILE,
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookies_wanted(),
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY is not set. Add it to .env (see .env.example) "
                           "or to the host's environment variables.")

    from app.db import ShortlistStore
    app.extensions["shortlist_store"] = store or ShortlistStore(os.environ.get("DATABASE_URL"))

    # Make the number formatters available inside HTML templates.
    app.jinja_env.filters["currency"] = format_currency
    app.jinja_env.filters["number"] = format_number
    app.jinja_env.filters["percent"] = format_percent

    from app.scoring import format_rate
    app.jinja_env.filters["rate"] = format_rate

    from app.visitor import check_csrf
    app.before_request(check_csrf)

    from app.routes import main
    from app.shortlist import shortlist
    app.register_blueprint(main)
    app.register_blueprint(shortlist)

    _register_commands(app)
    return app


def _register_commands(app):
    @app.cli.command("init-db")
    def init_db():
        """Create the shortlist table if it is missing (never drops or resets data)."""
        from app.db import SCHEMA_FILE, ShortlistUnavailable
        store = app.extensions["shortlist_store"]
        try:
            columns = store.init_schema()
        except ShortlistUnavailable as error:
            raise click.ClickException(str(error))
        click.echo(f"Schema applied from {SCHEMA_FILE.relative_to(PROJECT_ROOT)}. "
                   f"Table shortlist_items has columns: {', '.join(sorted(columns))}.")
