"""Turns scoring results into labels and display values for the templates.

No investment maths happens here: every number comes from app/scoring.py.
This module only decides wording, which number goes where, and whether
it should look positive (green), negative (red) or neutral.
"""

from dataclasses import dataclass

from app.formatting import format_currency
from app.scoring import BREAK_EVEN, FLIP, HIGH, LOSS, PROFIT, RENT, profit_status
from app.scoring import format_rate as _rate

POSITIVE, NEGATIVE, NEUTRAL = "positive", "negative", "neutral"


@dataclass(frozen=True)
class Metric:
    label: str
    text: str
    tone: str = NEUTRAL


def tone(amount):
    """Green for a profit, red for a loss, neutral for break-even or missing."""
    if amount is None:
        return NEUTRAL
    return {PROFIT: POSITIVE, LOSS: NEGATIVE, BREAK_EVEN: NEUTRAL}[profit_status(amount)]


def percent(fraction):
    return "—" if fraction is None else f"{fraction * 100:.1f}%"


def ranking_subtitle(strategy, flip_a, rent_a):
    if strategy == FLIP:
        return (f"Ranked by estimated return on cash invested over {flip_a.holding_months} months "
                f"(not annualized), after {_rate(flip_a.selling_cost_rate)} selling costs and "
                f"{format_currency(flip_a.monthly_holding_cost)}/month holding costs")
    return (f"Ranked by annual net rental yield on total cost, after {_rate(rent_a.vacancy_rate)} vacancy "
            f"and {_rate(rent_a.operating_expense_rate)} operating expenses")


def card_metrics(analysis, strategy):
    """(primary, secondary, tertiary) metrics for a property card."""
    if strategy == FLIP:
        f = analysis.flip
        months = analysis.flip_assumptions.holding_months
        if f is None:
            return (Metric(f"{months}-mo return", "—"), Metric("Est. profit", "—"),
                    Metric("Break-even resale", "—"))
        return (Metric(f"{months}-mo return", percent(f.return_on_cost), tone(f.net_profit)),
                Metric("Est. profit", format_currency(f.net_profit), tone(f.net_profit)),
                Metric("Break-even resale", format_currency(f.break_even_resale)))
    r = analysis.rent
    if r is None:
        return (Metric("Net yield / yr", "—"), Metric("Annual NOI", "—"), Metric("Monthly rent", "—"))
    return (Metric("Net yield / yr", percent(r.net_yield), tone(r.noi)),
            Metric("Annual NOI", format_currency(r.noi), tone(r.noi)),
            Metric("Monthly rent", format_currency(r.monthly_rent)))


def top_flag(analysis, strategy):
    """The most serious risk flag for a strategy, or None."""
    flags = sorted(analysis.risks_for(strategy), key=lambda r: r.severity != HIGH)
    return flags[0] if flags else None


def scenario_bars(scenarios):
    """Bar width (0-100) for each scenario, scaled to the largest amount."""
    largest = max((abs(s.value) for s in scenarios), default=0)
    return [(s, 0 if largest == 0 else abs(s.value) / largest * 100) for s in scenarios]


def formula_notes(flip_a, rent_a):
    """The formulas behind every number, written with the live assumptions."""
    fa, ra = flip_a, rent_a
    return {
        FLIP: [
            ("Acquisition costs", f"List price × {_rate(fa.acquisition_cost_rate)}"),
            ("Holding costs", f"{fa.holding_months} months × {format_currency(fa.monthly_holding_cost)}"),
            ("Total project cost", "List price + acquisition + repairs + holding (cash in before sale)"),
            ("Selling costs", f"Resale value (ARV) × {_rate(fa.selling_cost_rate)}"),
            ("Net profit", "ARV − selling costs − total project cost (before income tax)"),
            ("Return on cost", f"Net profit ÷ total project cost, over {fa.holding_months} months (not annualized)"),
            ("Break-even resale", f"Total project cost ÷ (1 − {_rate(fa.selling_cost_rate)})"),
            ("Stress tests", f"Repairs +{_rate(fa.repair_overrun_rate)}, resale −{_rate(fa.resale_drop_rate)}, and both"),
        ],
        RENT: [
            ("Annual gross rent", "Monthly rent × 12"),
            ("Vacancy loss", f"Gross rent × {_rate(ra.vacancy_rate)}"),
            ("Operating expenses", f"Collected rent × {_rate(ra.operating_expense_rate)} (tax, insurance, upkeep)"),
            ("Net operating income", "Collected rent − operating expenses"),
            ("Gross yield", "Annual gross rent ÷ list price"),
            ("Total investment", f"List price + {_rate(ra.acquisition_cost_rate)} acquisition + repairs"),
            ("Net yield", "NOI ÷ total investment (annual)"),
        ],
    }


ASSUMPTION_NOTE = "All-cash purchase: no mortgage, no interest, and returns are before income tax."


def strategy_order(selected):
    """The selected strategy first, then the other one."""
    return [selected] + [s for s in (FLIP, RENT) if s != selected]


def assumption_summary(flip_a, rent_a):
    """One short line per strategy, always visible on the property page."""
    return {
        FLIP: (f"{_rate(flip_a.acquisition_cost_rate)} acquisition · {flip_a.holding_months} months × "
               f"{format_currency(flip_a.monthly_holding_cost)} holding · {_rate(flip_a.selling_cost_rate)} "
               f"selling costs · return not annualized"),
        RENT: (f"{_rate(rent_a.acquisition_cost_rate)} acquisition · {_rate(rent_a.vacancy_rate)} vacancy · "
               f"{_rate(rent_a.operating_expense_rate)} operating expenses of collected rent · annual figures"),
    }


# ----------------------------------------------------------------------
# Side-by-side comparison (values come straight from the scoring results)
# ----------------------------------------------------------------------

def _money(value):
    return format_currency(value) if value is not None else "—"


def compare_columns(analyses):
    """One column per property: grouped rows of (label, Metric, is_best).

    "Best" marks the strongest value in a row when two or more properties
    are compared and they differ (lowest for costs, highest for returns).
    """
    def row_values(get):
        return [get(a) for a in analyses]

    # (group title, label, getter, formatter, tone getter, best direction or None)
    flip = lambda a: a.flip
    rent = lambda a: a.rent
    spec = [
        ("Listing", "List price", lambda a: a.property.get("list_price"), _money, None, "low"),
        ("Listing", "Repair estimate", lambda a: a.property.get("repair_estimate"), _money, None, "low"),
        ("Listing", "Resale value (ARV)", lambda a: a.property.get("arv_estimate"), _money, None, None),
        ("Listing", "Monthly rent estimate", lambda a: a.property.get("rent_estimate_monthly"), _money, None, None),
        ("Fix & Flip · 6-month, not annualized", "Return on cost (6 mo)",
         lambda a: flip(a) and flip(a).return_on_cost, percent, lambda a: flip(a) and flip(a).net_profit, "high"),
        ("Fix & Flip · 6-month, not annualized", "Net profit",
         lambda a: flip(a) and flip(a).net_profit, _money, lambda a: flip(a) and flip(a).net_profit, "high"),
        ("Fix & Flip · 6-month, not annualized", "Profit if repairs +20% and resale −10%",
         lambda a: flip(a) and flip(a).profit_both_stressed, _money,
         lambda a: flip(a) and flip(a).profit_both_stressed, "high"),
        ("Fix & Flip · 6-month, not annualized", "Break-even resale",
         lambda a: flip(a) and flip(a).break_even_resale, _money, None, None),
        ("Buy & Rent · annual", "Net yield on cost (per year)",
         lambda a: rent(a) and rent(a).net_yield, percent, lambda a: rent(a) and rent(a).noi, "high"),
        ("Buy & Rent · annual", "NOI (per year)",
         lambda a: rent(a) and rent(a).noi, _money, lambda a: rent(a) and rent(a).noi, "high"),
        ("Buy & Rent · annual", "Gross yield on price (per year)",
         lambda a: rent(a) and rent(a).gross_yield, percent, None, None),
    ]

    columns = [{"analysis": a, "groups": []} for a in analyses]
    for group, label, get, fmt, tone_of, direction in spec:
        values = [v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
                  for v in row_values(get)]
        present = [v for v in values if v is not None]
        best = None
        if direction and len(present) >= 2 and len(set(present)) > 1:
            best = min(present) if direction == "low" else max(present)
        for column, analysis, value in zip(columns, analyses, values):
            metric = Metric(label, fmt(value), tone(tone_of(analysis)) if tone_of else NEUTRAL)
            if not column["groups"] or column["groups"][-1]["title"] != group:
                column["groups"].append({"title": group, "rows": []})
            column["groups"][-1]["rows"].append((metric, value is not None and value == best))
    return columns
