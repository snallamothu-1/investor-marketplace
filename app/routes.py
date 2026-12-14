"""URL routes (the pages of the website)."""

from flask import Blueprint, current_app, render_template

from app.data_loader import load_properties

main = Blueprint("main", __name__)


@main.route("/")
def index():
    """Homepage: show every listing from the dataset."""
    properties = load_properties(current_app.config["DATA_FILE"])
    return render_template("index.html", properties=properties)
