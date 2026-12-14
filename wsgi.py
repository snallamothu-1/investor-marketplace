"""Production entrypoint (used by Vercel).

Vercel looks for a Flask instance named `app` in a root file such as wsgi.py
and serves it itself, so this file never calls app.run() and debug mode stays
off. For local development keep using:  python run.py

Settings (SECRET_KEY, DATABASE_URL) come from the host's environment variables.
Creating the app does not touch the database: the shortlist table is created
only by the explicit `flask --app run init-db` command.
"""

from app import create_app

app = create_app()
