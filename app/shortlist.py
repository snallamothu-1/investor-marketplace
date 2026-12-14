"""Shortlist pages: save, remove, notes, list and compare.

Every change is a POST with a CSRF token. A success message is shown only
after the database transaction has committed. If the database is down,
browsing keeps working and shortlist actions show a clear error; nothing
is ever stored in temporary memory instead.
"""

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, url_for,
)

from app.db import MAX_NOTE_LENGTH, ShortlistUnavailable
from app.presentation import compare_columns
from app.scoring import FLIP, RENT
from app.visitor import current_path, safe_next, visitor_id

shortlist = Blueprint("shortlist", __name__, url_prefix="/shortlist")

MAX_COMPARE = 3
UNAVAILABLE = "The shortlist is unavailable right now, so nothing was changed. Please try again shortly."


def store():
    return current_app.extensions["shortlist_store"]


def _log(error):
    cause = error.__cause__
    current_app.logger.warning("Shortlist database problem: %s (%s)", error,
                               type(cause).__name__ if cause else "no cause")


def saved_items():
    """This visitor's saved rows, read once per request.

    Returns a list (possibly empty), or None when the database failed.
    Visitors who have never saved anything get [] without a database call.
    """
    if "shortlist_items" not in g:
        vid = visitor_id()
        if vid is None:
            g.shortlist_items = []
        else:
            try:
                g.shortlist_items = store().items(vid)
            except ShortlistUnavailable as error:
                _log(error)
                g.shortlist_items = None
    return g.shortlist_items


def saved_ids():
    items = saved_items()
    return None if items is None else {row["property_id"] for row in items}


def _known_ids():
    from app.data_loader import load_properties
    return {str(p.get("id")) for p in load_properties(current_app.config["DATA_FILE"]) if p.get("id")}


def _back():
    return redirect(safe_next(request.form.get("next")))


# ----------------------------------------------------------------------
# Changes (POST only; CSRF is checked before every POST in app/__init__.py)
# ----------------------------------------------------------------------

@shortlist.post("/add")
def add():
    property_id = (request.form.get("property_id") or "").strip()
    if property_id not in _known_ids():
        flash("That property isn't in this week's listings, so it was not saved.", "error")
        return _back()
    try:
        created = store().add(visitor_id(create=True), property_id)
    except ShortlistUnavailable as error:
        _log(error)
        flash(UNAVAILABLE, "error")
        return _back()
    flash(f"{property_id} saved to your shortlist." if created
          else f"{property_id} is already in your shortlist.", "success" if created else "info")
    return _back()


@shortlist.post("/remove")
def remove():
    property_id = (request.form.get("property_id") or "").strip()
    vid = visitor_id()
    if vid is None:
        flash("Your shortlist is empty.", "info")
        return _back()
    try:
        removed = store().remove(vid, property_id)
    except ShortlistUnavailable as error:
        _log(error)
        flash(UNAVAILABLE, "error")
        return _back()
    flash(f"{property_id} removed from your shortlist." if removed
          else "That property was not in your shortlist.", "success" if removed else "info")
    return _back()


@shortlist.post("/notes")
def notes():
    property_id = (request.form.get("property_id") or "").strip()
    text = (request.form.get("notes") or "").replace("\r\n", "\n").strip()
    if len(text) > MAX_NOTE_LENGTH:
        flash(f"Notes can be at most {MAX_NOTE_LENGTH:,} characters; yours were {len(text):,}. "
              "Nothing was saved.", "error")
        return _back()
    vid = visitor_id()
    if vid is None:
        flash("Save the property to your shortlist before adding notes.", "error")
        return _back()
    try:
        updated = store().set_notes(vid, property_id, text)
    except ShortlistUnavailable as error:
        _log(error)
        flash(UNAVAILABLE, "error")
        return _back()
    flash(f"Notes saved for {property_id}." if updated
          else "That property is not in your shortlist, so the notes were not saved.",
          "success" if updated else "error")
    return _back()


# ----------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------

def _page_data():
    from app.routes import _load
    properties, analyses, options, photos, filters, warnings = _load()
    return {a.id: a for a in analyses}, photos, filters, warnings


@shortlist.get("")
def view():
    by_id, photos, filters, warnings = _page_data()
    items = saved_items()
    status = 200 if items is not None else 503
    rows = [{"item": item, "analysis": by_id.get(item["property_id"])} for item in (items or [])]
    return render_template(
        "shortlist.html", rows=rows, unavailable=items is None, photos=photos, filters=filters,
        warnings=warnings, max_compare=MAX_COMPARE, max_note=MAX_NOTE_LENGTH,
        back_url=url_for("main.index", **filters.as_args()),
        strategy_links={s: url_for("shortlist.view", **filters.as_args(strategy=s)) for s in (FLIP, RENT)},
    ), status


@shortlist.get("/compare")
def compare():
    by_id, photos, filters, warnings = _page_data()
    back = url_for("shortlist.view", **filters.as_args())
    chosen = list(dict.fromkeys(i.strip() for i in request.args.getlist("compare") if i.strip()))

    ids = saved_ids()
    if ids is None:
        flash(UNAVAILABLE.replace("nothing was changed", "the comparison could not be loaded"), "error")
        return redirect(back)
    if len(chosen) < 2:
        flash("Select two or three saved properties to compare.", "error")
        return redirect(back)
    if len(chosen) > MAX_COMPARE:
        flash(f"You selected {len(chosen)} properties. Compare at most {MAX_COMPARE} at a time.", "error")
        return redirect(back)
    unknown = [i for i in chosen if i not in ids or i not in by_id]
    if unknown:
        flash("Only properties in your shortlist can be compared: " + ", ".join(unknown) + ".", "error")
        return redirect(back)

    analyses = [by_id[i] for i in chosen]
    notes = {row["property_id"]: row["notes"] for row in saved_items()}
    return render_template(
        "compare.html", columns=compare_columns(analyses), notes=notes, photos=photos, filters=filters,
        warnings=warnings, back_url=back,
        strategy_links={s: url_for("shortlist.compare", compare=chosen, **filters.as_args(strategy=s))
                        for s in (FLIP, RENT)},
    )
