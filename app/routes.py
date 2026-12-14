"""URL routes (the pages of the website).

Each route loads the listings, asks app/scoring.py for the numbers,
and hands ready-made results to a template. Templates only display.
"""

from flask import Blueprint, abort, current_app, render_template, request, url_for

from app.data_loader import load_properties
from app.images import assign_photos, license_summary, load_credits
from app.listing_filters import (
    STRATEGY_LABELS, apply_filters, filter_options, parse_filters, sort_for_browsing,
)
from app.presentation import (
    ASSUMPTION_NOTE, assumption_summary, card_metrics, formula_notes, ranking_subtitle, scenario_bars,
    strategy_order, tone, top_flag,
)
from app.scoring import (
    DEFAULT_FLIP, DEFAULT_RENT, FLIP, RENT, analyze_all, exclusion_reasons, flip_checklist,
    rank_flips, rank_rentals, recommend, rent_checklist, what_if_scenarios,
)

main = Blueprint("main", __name__)


def _load():
    """Listings, their analyses, filter choices and photos: shared by every page."""
    properties = load_properties(current_app.config["DATA_FILE"])
    analyses = analyze_all(properties)
    options = filter_options(properties)
    photos = assign_photos(properties, load_credits(current_app.static_folder))
    filters, warnings = parse_filters(request.args, options["cities"], options["property_types"])
    return properties, analyses, options, photos, filters, warnings


def _ranked(analyses, strategy):
    return rank_flips(analyses) if strategy == FLIP else rank_rentals(analyses)


@main.app_context_processor
def shared_template_values():
    """Values every template can use."""
    from app.shortlist import saved_ids
    from app.visitor import csrf_token, current_path
    return {"STRATEGY_LABELS": STRATEGY_LABELS, "FLIP": FLIP, "RENT": RENT,
            "saved_ids": saved_ids, "csrf_token": csrf_token, "current_path": current_path,
            "card_metrics": card_metrics, "top_flag": top_flag, "tone": tone,
            "exclusion_reasons": exclusion_reasons}


@main.route("/")
def index():
    """Marketplace: top 3 recommendations plus every matching listing."""
    properties, analyses, options, photos, filters, warnings = _load()

    matching = apply_filters(analyses, filters)
    recommendations = recommend(matching, filters.strategy)
    qualifying = len(_ranked(matching, filters.strategy))

    strategy_links = {s: url_for("main.index", **filters.as_args(strategy=s)) for s in STRATEGY_LABELS}
    return render_template(
        "index.html",
        filters=filters,
        warnings=warnings,
        options=options,
        photos=photos,
        recommendations=recommendations,
        qualifying=qualifying,
        listings=sort_for_browsing(matching, filters.strategy),
        total=len(properties),
        subtitle=ranking_subtitle(filters.strategy, DEFAULT_FLIP, DEFAULT_RENT),
        strategy_links=strategy_links,
    )


@main.route("/property/<property_id>")
def property_detail(property_id):
    """Full analysis of one listing."""
    properties, analyses, options, photos, filters, warnings = _load()
    analysis = next((a for a in analyses if a.id == property_id), None)
    if analysis is None:
        abort(404)

    # Rank among ALL listings (not just the filtered ones) for each strategy.
    standing = {}
    for strategy in STRATEGY_LABELS:
        ranked = _ranked(analyses, strategy)
        position = next((i for i, a in enumerate(ranked, start=1) if a is analysis), None)
        standing[strategy] = {"rank": position, "of": len(ranked),
                              "excluded": exclusion_reasons(analysis, strategy)}

    scenarios = what_if_scenarios(analysis)
    strategy_links = {s: url_for("main.property_detail", property_id=property_id, **filters.as_args(strategy=s))
                      for s in STRATEGY_LABELS}
    return render_template(
        "property.html",
        a=analysis,
        p=analysis.property,
        photo=photos.get(analysis.id),
        filters=filters,
        warnings=warnings,
        standing=standing,
        flip_scenarios=scenario_bars([s for s in scenarios if s.strategy == FLIP]),
        rent_scenarios=scenario_bars([s for s in scenarios if s.strategy == RENT]),
        checklists={FLIP: flip_checklist(analysis), RENT: rent_checklist(analysis)},
        strategy_order=strategy_order(filters.strategy),
        assumptions=assumption_summary(analysis.flip_assumptions, analysis.rent_assumptions),
        total=len(properties),
        formulas=formula_notes(analysis.flip_assumptions, analysis.rent_assumptions),
        assumption_note=ASSUMPTION_NOTE,
        back_url=url_for("main.index", **filters.as_args()),
        strategy_links=strategy_links,
    )


@main.route("/credits")
def credits():
    """Photo sources and licenses."""
    credits = load_credits(current_app.static_folder)
    return render_template("credits.html", credits=credits, summary=license_summary(credits),
                           strategy_links=None)


@main.app_errorhandler(404)
def not_found(error):
    return render_template("404.html", strategy_links=None), 404
