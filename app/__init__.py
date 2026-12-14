"""BrickWise application package.

`create_app()` is an "application factory": it builds and returns a
configured Flask app. Tests and the local runner both call it, so every
copy of the app is set up the same way.
"""

from pathlib import Path

from flask import Flask

from app.formatting import format_currency, format_number, format_percent

# Project root = the folder that contains this "app" package.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "properties.json"


def create_app(data_file=None):
    """Create and configure the Flask application."""
    app = Flask(__name__)

    # Where the listings come from. Tests can pass a different file.
    app.config["DATA_FILE"] = Path(data_file) if data_file else DEFAULT_DATA_FILE

    # Make the number formatters available inside HTML templates.
    app.jinja_env.filters["currency"] = format_currency
    app.jinja_env.filters["number"] = format_number
    app.jinja_env.filters["percent"] = format_percent

    from app.scoring import format_rate
    app.jinja_env.filters["rate"] = format_rate

    from app.routes import main
    app.register_blueprint(main)

    return app
