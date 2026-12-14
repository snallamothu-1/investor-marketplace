"""Marketplace filters: read them from the URL, check them, apply them.

Filters arrive as text in the URL query string, for example
    /?strategy=rent&city=Dallas&max_price=200000
Anything a visitor types can be wrong, so every value is checked. A bad
value is ignored and a plain-English warning is shown instead; it never
crashes the page.

This module does no financial maths: returns come from app/scoring.py.
"""

import math
from dataclasses import dataclass, replace

from app.scoring import FLIP, RENT

STRATEGY_LABELS = {FLIP: "Fix & Flip", RENT: "Buy & Rent"}


@dataclass(frozen=True)
class Filters:
    strategy: str = FLIP
    city: str = ""
    property_type: str = ""
    max_price: float | None = None
    max_repairs: float | None = None
    min_return: float | None = None   # a percentage: 20 means 20%

    @property
    def is_filtered(self):
        """True when anything other than the strategy narrows the list."""
        return any([self.city, self.property_type, self.max_price is not None,
                    self.max_repairs is not None, self.min_return is not None])

    def as_args(self, **changes):
        """The filters as URL arguments, skipping empty ones.

        Used to keep filters when switching strategy, opening a listing
        or going back to the marketplace.
        """
        f = replace(self, **changes)
        args = {"strategy": f.strategy, "city": f.city, "type": f.property_type,
                "max_price": _plain(f.max_price), "max_repairs": _plain(f.max_repairs),
                "min_return": _plain(f.min_return)}
        return {k: v for k, v in args.items() if v not in ("", None)}

    def form_value(self, name):
        """Text to pre-fill a form field with ('' when the filter is off)."""
        return _plain(getattr(self, name)) or ""


def _plain(number):
    """200000.0 -> '200000', 12.5 -> '12.5', None -> None (keeps URLs tidy)."""
    if number is None:
        return None
    return str(int(number)) if float(number).is_integer() else str(number)


def _parse_number(raw, label, warnings, allow_negative=False):
    """Turn '$200,000' or '15%' into a float; None (plus a warning) if unusable."""
    text = (raw or "").strip().replace("$", "").replace(",", "").replace("%", "").strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        warnings.append(f"{label} \"{raw}\" is not a number, so it was ignored.")
        return None
    if not math.isfinite(value):
        warnings.append(f"{label} \"{raw}\" is not a usable number, so it was ignored.")
        return None
    if value < 0 and not allow_negative:
        warnings.append(f"{label} cannot be negative, so it was ignored.")
        return None
    return value


def _parse_choice(raw, label, choices, warnings):
    """Match a dropdown value to a known option (ignoring case)."""
    text = (raw or "").strip()
    if not text:
        return ""
    for choice in choices:
        if choice.lower() == text.lower():
            return choice
    warnings.append(f"{label} \"{raw}\" is not in this week's listings, so it was ignored.")
    return ""


def parse_filters(args, cities, property_types):
    """Read filters from request arguments. Returns (Filters, warnings)."""
    warnings = []

    strategy = (args.get("strategy") or FLIP).strip().lower()
    if strategy not in STRATEGY_LABELS:
        warnings.append(f"Strategy \"{args.get('strategy')}\" is unknown, so Fix & Flip is shown.")
        strategy = FLIP

    filters = Filters(
        strategy=strategy,
        city=_parse_choice(args.get("city"), "City", cities, warnings),
        property_type=_parse_choice(args.get("type"), "Property type", property_types, warnings),
        max_price=_parse_number(args.get("max_price"), "Maximum price", warnings),
        max_repairs=_parse_number(args.get("max_repairs"), "Maximum repair budget", warnings),
        min_return=_parse_number(args.get("min_return"), "Minimum return", warnings, allow_negative=True),
    )
    return filters, warnings


def filter_options(properties):
    """Dropdown choices, taken from the data rather than typed by hand."""
    def distinct(key):
        return sorted({str(p[key]).strip() for p in properties if p.get(key)})
    return {"cities": distinct("city"), "property_types": distinct("property_type")}


def strategy_return(analysis, strategy):
    """The headline return for a strategy as a fraction, or None if unavailable."""
    if strategy == FLIP:
        return analysis.flip.return_on_cost if analysis.flip else None
    return analysis.rent.net_yield if analysis.rent else None


def _number(prop, key):
    value = prop.get(key)
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def matches(analysis, f):
    """Does one listing pass every active filter?

    A listing whose figure is missing cannot be shown to meet a numeric
    limit, so it is left out whenever that limit is set.
    """
    p = analysis.property
    if f.city and str(p.get("city", "")).strip().lower() != f.city.lower():
        return False
    if f.property_type and str(p.get("property_type", "")).strip().lower() != f.property_type.lower():
        return False
    for key, limit in (("list_price", f.max_price), ("repair_estimate", f.max_repairs)):
        if limit is not None:
            value = _number(p, key)
            if value is None or value > limit:
                return False
    if f.min_return is not None:
        value = strategy_return(analysis, f.strategy)
        # The tolerance stops float noise (0.29 * 100 = 28.999999999999996)
        # from rejecting a listing that meets the minimum exactly.
        if value is None or value * 100 < f.min_return - 1e-9:
            return False
    return True


def apply_filters(analyses, f):
    return [a for a in analyses if matches(a, f)]


def sort_for_browsing(analyses, strategy):
    """Best return first; listings without a return go last; ID breaks ties."""
    def key(a):
        value = strategy_return(a, strategy)
        return (value is None, -(value or 0), a.id)
    return sorted(analyses, key=key)
