"""Investment calculations, risk flags and explainable ranking for BrickWise.

This module is plain Python: it does not use Flask, a database or any
external service, so every number can be tested on its own.

Money is kept as unrounded floats through every calculation. Rounding
happens only when a number is turned into text for an explanation.

------------------------------------------------------------------------
FIX AND FLIP  (all-cash purchase; percentages shown are the defaults)
------------------------------------------------------------------------
  acquisition costs   = list price x 2%
  holding costs       = 6 months x $1,000
  total project cost  = list price + acquisition + repairs + holding
                        (the cash Maya puts in before the sale)
  selling costs       = resale value (ARV) x 6%   (paid out of the sale)
  net profit          = ARV - selling costs - total project cost
                        (before income taxes)
  return on cost      = net profit / total project cost
                        This is the return on the cash invested before
                        the sale, earned over the whole holding period
                        (6 months by default). It is NOT annualized: a
                        20% return over 6 months is not "20% a year".
  break-even resale   = total project cost / (1 - 6%)
                        (the sale price at which profit is exactly $0)

  Stress scenarios recompute the same formulas with:
    repairs +20%            -> repairs x 1.20
    resale value -10%       -> ARV x 0.90 (selling costs shrink with it)
    both together

------------------------------------------------------------------------
BUY AND RENT  (all-cash purchase; percentages shown are the defaults)
------------------------------------------------------------------------
  annual gross rent     = monthly rent x 12
  vacancy loss          = annual gross rent x 5%
  effective rent        = annual gross rent - vacancy loss  (rent collected)
  operating expenses    = effective rent x 35%
  net operating income  = effective rent - operating expenses   (NOI)
  gross yield           = annual gross rent / list price
  total investment      = list price + acquisition (2%) + repairs
  net yield             = NOI / total investment

------------------------------------------------------------------------
RECOMMENDATIONS
------------------------------------------------------------------------
  A listing can be recommended only if it is not Pending, its inputs are
  valid, and the strategy makes money (flip net profit or rental NOI of
  at least $0.50). Amounts are shown in whole dollars, so a result between
  -$0.50 and +$0.50 is described as breaking even, not as a profit or a
  loss, and it is not recommended.
  Flips are ranked by return on cost, then combined-stress profit, then
  net profit. Rentals are ranked by net yield, then NOI. Property ID
  (A to Z) breaks any remaining tie. Up to three are returned.

  Each analysis stores the assumptions it was calculated with, and every
  explanation and risk message reads them from there, so the text always
  matches the numbers, including when custom assumptions are used.
"""

import math
from dataclasses import dataclass, field

from app.formatting import format_currency

FLIP = "flip"
RENT = "rent"
BOTH = "both"

HIGH = "high"
MEDIUM = "medium"
_SEVERITY_ORDER = {HIGH: 0, MEDIUM: 1}


# ----------------------------------------------------------------------
# Assumptions: one place to change them
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class FlipAssumptions:
    acquisition_cost_rate: float = 0.02    # closing costs, % of purchase price
    selling_cost_rate: float = 0.06        # agent fees and closing, % of resale value
    holding_months: int = 6
    monthly_holding_cost: float = 1_000.0  # taxes, insurance, utilities, loan-free
    repair_overrun_rate: float = 0.20      # stress: repairs cost 20% more
    resale_drop_rate: float = 0.10         # stress: sells for 10% less


@dataclass(frozen=True)
class RentAssumptions:
    acquisition_cost_rate: float = 0.02
    vacancy_rate: float = 0.05
    operating_expense_rate: float = 0.35   # % of rent actually collected
    rent_drop_rate: float = 0.10           # used to explain rent sensitivity


@dataclass(frozen=True)
class RiskThresholds:
    # Monthly rent above 2% of price is double the common "1% rule"
    # screening benchmark, which is rare enough to deserve a second look.
    high_rent_to_price: float = 0.02
    # Monthly rent per square foot above $2.00. Most listings in this
    # dataset rent for roughly $0.50 to $1.80 per square foot.
    high_rent_per_sqft: float = 2.00


DEFAULT_FLIP = FlipAssumptions()
DEFAULT_RENT = RentAssumptions()
DEFAULT_THRESHOLDS = RiskThresholds()

# Money is displayed in whole dollars, so anything closer to zero than
# 50 cents would display as "$0": treat it as breaking even.
BREAK_EVEN_TOLERANCE = 0.50

PROFIT, BREAK_EVEN, LOSS = "profit", "break_even", "loss"


def profit_status(amount):
    """Classify a profit (or NOI) as PROFIT, BREAK_EVEN or LOSS."""
    if amount >= BREAK_EVEN_TOLERANCE:
        return PROFIT
    if amount <= -BREAK_EVEN_TOLERANCE:
        return LOSS
    return BREAK_EVEN


# ----------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class FlipResult:
    purchase_price: float
    arv: float
    repairs: float
    acquisition_costs: float
    holding_costs: float
    total_project_cost: float
    selling_costs: float
    net_profit: float
    return_on_cost: float        # profit / cash invested before sale; NOT annualized
    break_even_resale: float
    profit_repairs_up: float
    profit_resale_down: float
    profit_both_stressed: float


@dataclass(frozen=True)
class RentResult:
    purchase_price: float
    repairs: float
    monthly_rent: float
    annual_gross_rent: float
    vacancy_loss: float
    effective_rent: float
    operating_expenses: float
    noi: float
    gross_yield: float
    acquisition_costs: float
    total_investment: float
    net_yield: float
    noi_rent_down: float
    net_yield_rent_down: float


@dataclass(frozen=True)
class RiskFlag:
    code: str        # short machine-readable name, e.g. "pending"
    strategy: str    # FLIP, RENT or BOTH: which strategy the risk affects
    severity: str    # HIGH (blocks recommendation) or MEDIUM (verify first)
    message: str     # plain-English explanation built from the numbers


@dataclass
class PropertyAnalysis:
    property: dict
    flip: FlipResult | None
    rent: RentResult | None
    flip_errors: list[str]
    rent_errors: list[str]
    risks: list[RiskFlag] = field(default_factory=list)
    flip_assumptions: FlipAssumptions = DEFAULT_FLIP
    rent_assumptions: RentAssumptions = DEFAULT_RENT
    thresholds: RiskThresholds = DEFAULT_THRESHOLDS

    @property
    def id(self):
        return str(self.property.get("id") or "")

    @property
    def is_pending(self):
        return str(self.property.get("status") or "").strip().lower() == "pending"

    def risks_for(self, strategy):
        return [r for r in self.risks if r.strategy in (strategy, BOTH)]


@dataclass(frozen=True)
class Recommendation:
    rank: int
    analysis: PropertyAnalysis
    strategy: str
    why_selected: str
    expected_return: str
    main_risk: str
    verify: list[str]


# ----------------------------------------------------------------------
# Input validation
# ----------------------------------------------------------------------

def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _check(prop, key, label, allow_zero=False):
    """Return an error message for one field, or None if it is usable."""
    if key not in prop or prop[key] is None or prop[key] == "":
        return f"{label} is missing"
    value = prop[key]
    if not _is_number(value):
        return f"{label} is not a number ({value!r})"
    if value < 0 or (value == 0 and not allow_zero):
        return f"{label} must be {'zero or more' if allow_zero else 'greater than zero'} ({value})"
    return None


def flip_input_errors(prop):
    checks = [
        _check(prop, "list_price", "List price"),
        _check(prop, "arv_estimate", "ARV estimate"),
        _check(prop, "repair_estimate", "Repair estimate", allow_zero=True),
    ]
    return [c for c in checks if c]


def rent_input_errors(prop):
    checks = [
        _check(prop, "list_price", "List price"),
        _check(prop, "rent_estimate_monthly", "Monthly rent estimate"),
        _check(prop, "repair_estimate", "Repair estimate", allow_zero=True),
    ]
    return [c for c in checks if c]


# ----------------------------------------------------------------------
# Calculations
# ----------------------------------------------------------------------

def flip_profit(price, arv, repairs, a=DEFAULT_FLIP):
    """Net profit before income taxes for one set of inputs."""
    project_cost = price * (1 + a.acquisition_cost_rate) + repairs + a.holding_months * a.monthly_holding_cost
    return arv * (1 - a.selling_cost_rate) - project_cost


def calculate_flip(price, arv, repairs, a=DEFAULT_FLIP):
    acquisition = price * a.acquisition_cost_rate
    holding = a.holding_months * a.monthly_holding_cost
    total_cost = price + acquisition + repairs + holding
    selling = arv * a.selling_cost_rate
    profit = arv - selling - total_cost

    higher_repairs = repairs * (1 + a.repair_overrun_rate)
    lower_arv = arv * (1 - a.resale_drop_rate)

    return FlipResult(
        purchase_price=price,
        arv=arv,
        repairs=repairs,
        acquisition_costs=acquisition,
        holding_costs=holding,
        total_project_cost=total_cost,
        selling_costs=selling,
        net_profit=profit,
        return_on_cost=profit / total_cost,
        break_even_resale=total_cost / (1 - a.selling_cost_rate),
        profit_repairs_up=flip_profit(price, arv, higher_repairs, a),
        profit_resale_down=flip_profit(price, lower_arv, repairs, a),
        profit_both_stressed=flip_profit(price, lower_arv, higher_repairs, a),
    )


def calculate_rent(price, monthly_rent, repairs, a=DEFAULT_RENT):
    gross = monthly_rent * 12
    vacancy = gross * a.vacancy_rate
    effective = gross - vacancy
    expenses = effective * a.operating_expense_rate
    noi = effective - expenses
    acquisition = price * a.acquisition_cost_rate
    total_investment = price + acquisition + repairs
    net_yield = noi / total_investment

    return RentResult(
        purchase_price=price,
        repairs=repairs,
        monthly_rent=monthly_rent,
        annual_gross_rent=gross,
        vacancy_loss=vacancy,
        effective_rent=effective,
        operating_expenses=expenses,
        noi=noi,
        gross_yield=gross / price,
        acquisition_costs=acquisition,
        total_investment=total_investment,
        net_yield=net_yield,
        # NOI is proportional to rent, so a 10% rent drop is a 10% NOI drop.
        noi_rent_down=noi * (1 - a.rent_drop_rate),
        net_yield_rent_down=net_yield * (1 - a.rent_drop_rate),
    )


# ----------------------------------------------------------------------
# Risk analysis
# ----------------------------------------------------------------------

def _pct(value):
    """A calculated result, one decimal: 0.51651 -> '51.7%'."""
    return f"{value * 100:.1f}%"


def _rate(value):
    """An assumption or threshold, no trailing zeros: 0.35 -> '35%', 0.015 -> '1.5%'."""
    return f"{value * 100:.2f}".rstrip("0").rstrip(".") + "%"


format_rate = _rate  # public name, used by the page templates' helpers


def find_risks(prop, flip, rent, flip_errors, rent_errors, t=DEFAULT_THRESHOLDS, flip_a=DEFAULT_FLIP):
    risks = []
    up, down = f"{_rate(flip_a.repair_overrun_rate)}", f"{_rate(flip_a.resale_drop_rate)}"

    if str(prop.get("status") or "").strip().lower() == "pending":
        risks.append(RiskFlag("pending", BOTH, HIGH,
                              "Listing is Pending: another offer is likely accepted, so it may not be available."))

    for strategy, errors in ((FLIP, flip_errors), (RENT, rent_errors)):
        for error in errors:
            risks.append(RiskFlag("invalid_input", strategy, HIGH, f"{error}; {strategy} returns cannot be calculated."))

    if flip:
        status = profit_status(flip.net_profit)
        if status == LOSS:
            risks.append(RiskFlag("negative_return", FLIP, HIGH,
                                  f"Flip loses money: {format_currency(flip.net_profit)} after costs. "
                                  f"Project cost ({format_currency(flip.total_project_cost)}) plus "
                                  f"{_rate(flip_a.selling_cost_rate)} selling costs exceed "
                                  f"the {format_currency(flip.arv)} resale value."))
        elif status == BREAK_EVEN:
            risks.append(RiskFlag("break_even", FLIP, HIGH,
                                  f"Flip only breaks even: the {format_currency(flip.arv)} resale value just covers "
                                  f"the {format_currency(flip.total_project_cost)} project cost plus "
                                  f"{_rate(flip_a.selling_cost_rate)} selling costs, leaving no profit for the risk."))
        elif profit_status(flip.profit_both_stressed) == LOSS:
            failing = []
            if profit_status(flip.profit_repairs_up) == LOSS:
                failing.append(f"repairs +{up} ({format_currency(flip.profit_repairs_up)})")
            if profit_status(flip.profit_resale_down) == LOSS:
                failing.append(f"resale -{down} ({format_currency(flip.profit_resale_down)})")
            failing.append(f"both together ({format_currency(flip.profit_both_stressed)})")
            risks.append(RiskFlag("stress_unprofitable", FLIP, MEDIUM,
                                  "Profit disappears under stress: " + ", ".join(failing) + "."))

    if rent:
        status = profit_status(rent.noi)
        if status == LOSS:
            risks.append(RiskFlag("negative_return", RENT, HIGH,
                                  f"Rental loses money: operating expenses exceed collected rent "
                                  f"(NOI {format_currency(rent.noi)} a year)."))
        elif status == BREAK_EVEN:
            risks.append(RiskFlag("break_even", RENT, HIGH,
                                  "Rental only breaks even: collected rent just covers operating expenses "
                                  "(NOI about $0 a year)."))

        ratio = rent.monthly_rent / rent.purchase_price
        if ratio > t.high_rent_to_price:
            risks.append(RiskFlag("high_rent", RENT, MEDIUM,
                                  f"Monthly rent estimate is {ratio:.2%} of the price, above the "
                                  f"{_rate(t.high_rent_to_price)} threshold; it may be optimistic."))

        sqft = prop.get("sqft")
        if _is_number(sqft) and sqft > 0:
            per_sqft = rent.monthly_rent / sqft
            if per_sqft > t.high_rent_per_sqft:
                risks.append(RiskFlag("high_rent", RENT, MEDIUM,
                                      f"Rent estimate is ${per_sqft:.2f} per sq ft per month, above the "
                                      f"${t.high_rent_per_sqft:.2f} threshold for a {sqft:,} sq ft home; "
                                      f"it may be optimistic or the size may be wrong."))
    return risks


# ----------------------------------------------------------------------
# Analysis of one property and of the full list
# ----------------------------------------------------------------------

def analyze_property(prop, flip_a=DEFAULT_FLIP, rent_a=DEFAULT_RENT, thresholds=DEFAULT_THRESHOLDS):
    flip_errors = flip_input_errors(prop)
    rent_errors = rent_input_errors(prop)

    flip = None if flip_errors else calculate_flip(
        prop["list_price"], prop["arv_estimate"], prop["repair_estimate"], flip_a)
    rent = None if rent_errors else calculate_rent(
        prop["list_price"], prop["rent_estimate_monthly"], prop["repair_estimate"], rent_a)

    risks = find_risks(prop, flip, rent, flip_errors, rent_errors, thresholds, flip_a)
    return PropertyAnalysis(prop, flip, rent, flip_errors, rent_errors, risks,
                            flip_assumptions=flip_a, rent_assumptions=rent_a, thresholds=thresholds)


def analyze_all(properties, **kwargs):
    """Analyze every listing. All of them are kept for browsing."""
    return [analyze_property(p, **kwargs) for p in properties]


def exclusion_reasons(analysis, strategy):
    """Why a listing cannot be recommended for a strategy ([] means eligible)."""
    reasons = []
    if analysis.is_pending:
        reasons.append("Listing is Pending")
    if strategy == FLIP:
        reasons += analysis.flip_errors
        if analysis.flip:
            status = profit_status(analysis.flip.net_profit)
            if status == LOSS:
                reasons.append("Flip loses money")
            elif status == BREAK_EVEN:
                reasons.append("Flip only breaks even")
    else:
        reasons += analysis.rent_errors
        if analysis.rent:
            status = profit_status(analysis.rent.noi)
            if status == LOSS:
                reasons.append("Rental loses money")
            elif status == BREAK_EVEN:
                reasons.append("Rental only breaks even")
    return reasons


# ----------------------------------------------------------------------
# Ranking
# ----------------------------------------------------------------------

def _flip_sort_key(a):
    f = a.flip
    return (-f.return_on_cost, -f.profit_both_stressed, -f.net_profit, a.id)


def _rent_sort_key(a):
    r = a.rent
    return (-r.net_yield, -r.noi, a.id)


def rank_flips(analyses):
    eligible = [a for a in analyses if not exclusion_reasons(a, FLIP)]
    return sorted(eligible, key=_flip_sort_key)


def rank_rentals(analyses):
    eligible = [a for a in analyses if not exclusion_reasons(a, RENT)]
    return sorted(eligible, key=_rent_sort_key)


# ----------------------------------------------------------------------
# Explanations (generated from the calculated numbers)
# ----------------------------------------------------------------------

def _main_risk(analysis, strategy, fallback):
    flags = sorted(analysis.risks_for(strategy), key=lambda r: _SEVERITY_ORDER[r.severity])
    return flags[0].message if flags else fallback


def _explain_flip(rank, analysis, total_qualifying):
    f, a = analysis.flip, analysis.flip_assumptions
    cushion = 1 - f.break_even_resale / f.arv
    up, down = f"{_rate(a.repair_overrun_rate)}", f"{_rate(a.resale_drop_rate)}"

    why = (f"Ranked #{rank} of {total_qualifying} qualifying flips by return on cost: "
           f"{_pct(f.return_on_cost)} ({format_currency(f.net_profit)} profit on "
           f"{format_currency(f.total_project_cost)} invested).")
    if profit_status(f.profit_both_stressed) == PROFIT:
        why += (f" It still makes {format_currency(f.profit_both_stressed)} if repairs run {up} over "
                f"and it sells for {down} less.")

    expected = (f"Estimated net profit {format_currency(f.net_profit)} before income taxes "
                f"({_pct(f.return_on_cost)} return on the cash invested over {a.holding_months} months; "
                f"not an annual rate).")

    fallback = (f"Profit depends on the {format_currency(f.arv)} resale estimate: selling below "
                f"{format_currency(f.break_even_resale)} (more than {_pct(cushion)} under the estimate) loses money.")
    return why, expected, _main_risk(analysis, FLIP, fallback), flip_checklist(analysis)


def _outcome(amount):
    """'a $5,000 profit', 'a $2,600 loss' or 'about break-even'."""
    status = profit_status(amount)
    if status == BREAK_EVEN:
        return "about break-even"
    return f"a {format_currency(abs(amount))} {'profit' if status == PROFIT else 'loss'}"


def flip_checklist(analysis):
    """What Maya should verify before pursuing this listing as a flip."""
    f, a = analysis.flip, analysis.flip_assumptions
    if f is None:
        return ["Fill in the missing or invalid figures before judging this flip: "
                + "; ".join(analysis.flip_errors) + "."]
    up = _rate(a.repair_overrun_rate)
    verify = [
        f"Get contractor bids for the {format_currency(f.repairs)} repair estimate; "
        f"a {up} overrun leaves {_outcome(f.profit_repairs_up)}.",
        f"Confirm the {format_currency(f.arv)} resale value with recent comparable sales; "
        f"break-even resale is {format_currency(f.break_even_resale)}.",
        f"Confirm the property can be renovated and sold within {a.holding_months} months at about "
        f"{format_currency(a.monthly_holding_cost)} a month in holding costs.",
    ]
    if analysis.is_pending:
        verify.insert(0, "Ask the agent whether the Pending sale could still fall through.")
    return verify


def _explain_rent(rank, analysis, total_qualifying):
    r, a = analysis.rent, analysis.rent_assumptions
    drop = _rate(a.rent_drop_rate)

    why = (f"Ranked #{rank} of {total_qualifying} qualifying rentals by net yield: "
           f"{_pct(r.net_yield)} ({format_currency(r.noi)} net operating income a year on "
           f"{format_currency(r.total_investment)} invested). Gross yield on price is {_pct(r.gross_yield)}.")

    expected = (f"About {format_currency(r.noi)} a year in net operating income before income taxes "
                f"({_pct(r.net_yield)} net yield on total investment).")

    fallback = (f"Income rests on an unverified {format_currency(r.monthly_rent)}/month rent estimate; "
                f"{drop} lower rent cuts net yield to {_pct(r.net_yield_rent_down)}.")
    return why, expected, _main_risk(analysis, RENT, fallback), rent_checklist(analysis)


def rent_checklist(analysis):
    """What Maya should verify before pursuing this listing as a rental."""
    r, a = analysis.rent, analysis.rent_assumptions
    if r is None:
        return ["Fill in the missing or invalid figures before judging this rental: "
                + "; ".join(analysis.rent_errors) + "."]
    city = analysis.property.get("city") or "the area"
    drop = _rate(a.rent_drop_rate)
    verify = [
        f"Check the {format_currency(r.monthly_rent)}/month rent against comparable rentals in {city}; "
        f"at {drop} lower rent the net yield is {_pct(r.net_yield_rent_down)}.",
        f"Get real property tax, insurance and HOA figures to confirm operating expenses fit within "
        f"{_rate(a.operating_expense_rate)} of collected rent ({format_currency(r.operating_expenses)} a year).",
        f"Confirm the {format_currency(r.repairs)} repair estimate; it is part of the "
        f"{format_currency(r.total_investment)} total investment.",
    ]
    if analysis.is_pending:
        verify.insert(0, "Ask the agent whether the Pending sale could still fall through.")
    return verify


def recommend(analyses, strategy, limit=3):
    """Return up to `limit` explained recommendations for FLIP or RENT.

    Explanations use the assumptions stored on each analysis, so they
    always match the numbers they describe.
    """
    if strategy == FLIP:
        ranked, explain = rank_flips(analyses), _explain_flip
    elif strategy == RENT:
        ranked, explain = rank_rentals(analyses), _explain_rent
    else:
        raise ValueError(f"Unknown strategy: {strategy!r}")

    recommendations = []
    for rank, analysis in enumerate(ranked[:limit], start=1):
        why, expected, risk, verify = explain(rank, analysis, len(ranked))
        recommendations.append(Recommendation(rank, analysis, strategy, why, expected, risk, verify))
    return recommendations


# ----------------------------------------------------------------------
# Risk summary (counted from the results, never typed by hand)
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class RiskSummary:
    total_flags: int                   # every flag, counting each one separately
    properties_flagged: int            # listings with at least one flag
    properties_total: int
    flags_by_code: dict                # code -> number of flags
    properties_by_code: dict           # code -> sorted IDs of listings with that flag
    multi_flag_properties: dict        # ID -> number of flags, for listings with 2 or more
    clean_properties: list             # sorted IDs of listings with no flags


def summarize_risks(analyses):
    """Count risk flags across analyses.

    A listing can carry several flags (for example a losing flip and an
    unusually high rent), so total_flags can be larger than
    properties_flagged. A listing with two flags of the same code (two
    high-rent checks) appears once in properties_by_code for that code.
    """
    flags_by_code, ids_by_code, per_property = {}, {}, {}
    for a in analyses:
        if a.risks:
            per_property[a.id] = len(a.risks)
        for flag in a.risks:
            flags_by_code[flag.code] = flags_by_code.get(flag.code, 0) + 1
            ids_by_code.setdefault(flag.code, set()).add(a.id)

    return RiskSummary(
        total_flags=sum(flags_by_code.values()),
        properties_flagged=len(per_property),
        properties_total=len(analyses),
        flags_by_code=dict(sorted(flags_by_code.items())),
        properties_by_code={code: sorted(ids) for code, ids in sorted(ids_by_code.items())},
        multi_flag_properties={i: n for i, n in sorted(per_property.items()) if n > 1},
        clean_properties=sorted(a.id for a in analyses if not a.risks),
    )


# ----------------------------------------------------------------------
# What-if scenarios (for the property page)
# ----------------------------------------------------------------------

@dataclass(frozen=True)
class Scenario:
    label: str
    strategy: str              # FLIP or RENT
    value: float               # flip: net profit; rent: annual NOI
    change: float              # value minus the original estimate
    net_yield: float | None = None   # rent scenarios only


def what_if_scenarios(analysis):
    """Original estimate and adverse scenarios, using numbers already calculated.

    Returns [] for a strategy whose inputs are invalid.
    """
    rows = []
    f, fa = analysis.flip, analysis.flip_assumptions
    if f:
        up, down = _rate(fa.repair_overrun_rate), _rate(fa.resale_drop_rate)
        for label, value in [
            ("Original estimate", f.net_profit),
            (f"Renovation costs +{up}", f.profit_repairs_up),
            (f"Resale value -{down}", f.profit_resale_down),
            (f"Both: repairs +{up} and resale -{down}", f.profit_both_stressed),
        ]:
            rows.append(Scenario(label, FLIP, value, value - f.net_profit))
    r, ra = analysis.rent, analysis.rent_assumptions
    if r:
        rows.append(Scenario("Original estimate", RENT, r.noi, 0.0, r.net_yield))
        rows.append(Scenario(f"Rental income -{_rate(ra.rent_drop_rate)}", RENT,
                             r.noi_rent_down, r.noi_rent_down - r.noi, r.net_yield_rent_down))
    return rows
