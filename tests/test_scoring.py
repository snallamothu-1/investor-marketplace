"""Tests for app/scoring.py.

Expected values were worked out by hand (shown in the comments) rather
than copied from the code's output.
"""

import copy
import dataclasses
import math
import re

import pytest

from app import DEFAULT_DATA_FILE
from app.data_loader import load_properties
from app.scoring import (
    FLIP,
    HIGH,
    MEDIUM,
    RENT,
    FlipAssumptions,
    RentAssumptions,
    RiskThresholds,
    analyze_all,
    analyze_property,
    calculate_flip,
    calculate_rent,
    exclusion_reasons,
    flip_profit,
    rank_flips,
    rank_rentals,
    recommend,
    rent_checklist,
    flip_checklist,
    summarize_risks,
    what_if_scenarios,
)


def listing(id="T1", price=100_000, arv=200_000, repairs=30_000, rent=1_500,
            sqft=1_500, status="Active", **extra):
    prop = {
        "id": id, "address": f"{id} Test St", "city": "Testville", "status": status,
        "list_price": price, "arv_estimate": arv, "repair_estimate": repairs,
        "rent_estimate_monthly": rent, "sqft": sqft,
    }
    prop.update(extra)
    return prop


def codes(analysis, strategy=None):
    risks = analysis.risks_for(strategy) if strategy else analysis.risks
    return [r.code for r in risks]


# ----------------------------------------------------------------------
# Fix and flip: hand-calculated example
#   price 100,000  ARV 200,000  repairs 30,000
#   acquisition  = 2% x 100,000                 = 2,000
#   holding      = 6 x 1,000                    = 6,000
#   total cost   = 100,000 + 2,000 + 30,000 + 6,000 = 138,000
#   selling      = 6% x 200,000                 = 12,000
#   profit       = 200,000 - 12,000 - 138,000   = 50,000
#   ROC          = 50,000 / 138,000             = 0.362318...
#   break-even   = 138,000 / 0.94               = 146,808.51...
#   repairs +20% : repairs 36,000, cost 144,000 -> 188,000 - 144,000 = 44,000
#   ARV -10%     : ARV 180,000, selling 10,800  -> 169,200 - 138,000 = 31,200
#   both         : 169,200 - 144,000            = 25,200
# ----------------------------------------------------------------------

class TestFlipCalculation:
    def setup_method(self):
        self.f = calculate_flip(100_000, 200_000, 30_000)

    def test_cost_breakdown(self):
        assert self.f.acquisition_costs == pytest.approx(2_000)
        assert self.f.holding_costs == pytest.approx(6_000)
        assert self.f.total_project_cost == pytest.approx(138_000)
        assert self.f.selling_costs == pytest.approx(12_000)

    def test_profit_and_return_on_cost(self):
        assert self.f.net_profit == pytest.approx(50_000)
        assert self.f.return_on_cost == pytest.approx(50_000 / 138_000)

    def test_break_even_resale(self):
        assert self.f.break_even_resale == pytest.approx(146_808.5106, abs=0.01)
        # Selling at exactly the break-even price leaves zero profit.
        assert flip_profit(100_000, self.f.break_even_resale, 30_000) == pytest.approx(0, abs=1e-6)

    def test_stress_scenarios(self):
        assert self.f.profit_repairs_up == pytest.approx(44_000)
        assert self.f.profit_resale_down == pytest.approx(31_200)
        assert self.f.profit_both_stressed == pytest.approx(25_200)

    def test_no_premature_rounding(self):
        # 50,000 / 138,000 is a repeating decimal; it must not be cut to 0.36 or 0.3623.
        assert self.f.return_on_cost != round(self.f.return_on_cost, 4)
        assert self.f.break_even_resale != round(self.f.break_even_resale, 2)

    def test_custom_assumptions(self):
        a = FlipAssumptions(holding_months=3, monthly_holding_cost=2_000, selling_cost_rate=0.05)
        f = calculate_flip(100_000, 200_000, 30_000, a)
        # cost = 100,000 + 2,000 + 30,000 + 6,000 = 138,000; selling = 10,000
        assert f.net_profit == pytest.approx(52_000)
        assert f.break_even_resale == pytest.approx(138_000 / 0.95)

    def test_zero_repairs(self):
        # cost = 100,000 + 2,000 + 0 + 6,000 = 108,000; profit = 141,000 - 108,000 = 33,000
        f = calculate_flip(100_000, 150_000, 0)
        assert f.total_project_cost == pytest.approx(108_000)
        assert f.net_profit == pytest.approx(33_000)
        assert f.profit_repairs_up == pytest.approx(33_000)  # 20% of zero is zero
        # ARV 135,000 x 0.94 = 126,900 - 108,000 = 18,900
        assert f.profit_both_stressed == pytest.approx(18_900)

    def test_negative_profit(self):
        # cost = 200,000 + 4,000 + 10,000 + 6,000 = 220,000
        # profit = 210,000 x 0.94 - 220,000 = 197,400 - 220,000 = -22,600
        f = calculate_flip(200_000, 210_000, 10_000)
        assert f.net_profit == pytest.approx(-22_600)
        assert f.return_on_cost == pytest.approx(-22_600 / 220_000)
        assert f.break_even_resale > f.arv


# ----------------------------------------------------------------------
# Buy and rent: hand-calculated example
#   price 100,000  repairs 30,000  rent 1,500/month
#   gross      = 1,500 x 12        = 18,000
#   vacancy    = 5% x 18,000       = 900
#   effective  = 18,000 - 900      = 17,100
#   expenses   = 35% x 17,100      = 5,985
#   NOI        = 17,100 - 5,985    = 11,115
#   gross yield= 18,000 / 100,000  = 18%
#   investment = 100,000 + 2,000 + 30,000 = 132,000
#   net yield  = 11,115 / 132,000  = 0.0842045...
# ----------------------------------------------------------------------

class TestRentCalculation:
    def setup_method(self):
        self.r = calculate_rent(100_000, 1_500, 30_000)

    def test_income_breakdown(self):
        assert self.r.annual_gross_rent == pytest.approx(18_000)
        assert self.r.vacancy_loss == pytest.approx(900)
        assert self.r.effective_rent == pytest.approx(17_100)
        assert self.r.operating_expenses == pytest.approx(5_985)
        assert self.r.noi == pytest.approx(11_115)

    def test_yields(self):
        assert self.r.gross_yield == pytest.approx(0.18)
        assert self.r.total_investment == pytest.approx(132_000)
        assert self.r.net_yield == pytest.approx(11_115 / 132_000)

    def test_total_investment_includes_acquisition_and_repairs(self):
        assert self.r.total_investment == pytest.approx(
            self.r.purchase_price + self.r.acquisition_costs + self.r.repairs)

    def test_rent_sensitivity(self):
        # NOI at 1,350/month: 16,200 x 0.95 x 0.65 = 10,003.50 -> / 132,000
        assert self.r.net_yield_rent_down == pytest.approx(10_003.5 / 132_000)

    def test_zero_repairs(self):
        r = calculate_rent(100_000, 1_500, 0)
        assert r.total_investment == pytest.approx(102_000)
        assert r.net_yield == pytest.approx(11_115 / 102_000)


# ----------------------------------------------------------------------
# Missing and invalid values
# ----------------------------------------------------------------------

class TestInvalidInputs:
    @pytest.mark.parametrize("bad", [None, "", "N/A", "150000", True, float("nan"), float("inf"), -5, 0])
    def test_bad_price_blocks_both_strategies(self, bad):
        a = analyze_property(listing(price=bad))
        assert a.flip is None and a.rent is None
        assert a.flip_errors and a.rent_errors
        assert "invalid_input" in codes(a)
        assert exclusion_reasons(a, FLIP) and exclusion_reasons(a, RENT)

    def test_missing_field_entirely(self):
        prop = listing()
        del prop["list_price"]
        a = analyze_property(prop)
        assert a.flip_errors == ["List price is missing"]

    def test_missing_arv_blocks_only_flip(self):
        a = analyze_property(listing(arv=None))
        assert a.flip is None
        assert a.rent is not None
        assert exclusion_reasons(a, FLIP)
        assert exclusion_reasons(a, RENT) == []

    def test_zero_rent_blocks_only_rent(self):
        a = analyze_property(listing(rent=0))
        assert a.rent is None
        assert a.flip is not None
        assert exclusion_reasons(a, FLIP) == []

    def test_negative_repairs_invalid_but_zero_allowed(self):
        assert analyze_property(listing(repairs=-1)).flip is None
        assert analyze_property(listing(repairs=0)).flip is not None

    def test_invalid_listing_kept_for_browsing_but_not_recommended(self):
        analyses = analyze_all([listing("GOOD"), listing("BAD", price="unknown")])
        assert len(analyses) == 2
        assert [r.analysis.id for r in recommend(analyses, FLIP)] == ["GOOD"]
        assert [r.analysis.id for r in recommend(analyses, RENT)] == ["GOOD"]


# ----------------------------------------------------------------------
# Risk flags
# ----------------------------------------------------------------------

class TestRisks:
    def test_clean_listing_has_no_flags(self):
        assert analyze_property(listing()).risks == []

    @pytest.mark.parametrize("status", ["Pending", "pending", " PENDING "])
    def test_pending_flagged_and_excluded(self, status):
        a = analyze_property(listing(status=status))
        assert "pending" in codes(a)
        assert a.flip is not None  # numbers still calculated for browsing
        assert "Listing is Pending" in exclusion_reasons(a, FLIP)
        assert "Listing is Pending" in exclusion_reasons(a, RENT)

    def test_negative_flip_flagged_and_excluded(self):
        a = analyze_property(listing(price=200_000, arv=210_000, repairs=10_000))
        assert "negative_return" in codes(a, FLIP)
        assert "Flip loses money" in exclusion_reasons(a, FLIP)
        assert "loses money: -$22,600" in a.risks[0].message
        assert exclusion_reasons(a, RENT) == []  # can still be a rental

    def test_zero_profit_counts_as_not_profitable(self):
        a = _with_flip(analyze_property(listing()), net_profit=0.0)
        assert exclusion_reasons(a, FLIP) == ["Flip only breaks even"]

    def test_stress_unprofitable_flag(self):
        # price 100k, ARV 150k, repairs 20k -> cost 128,000
        # base:  141,000 - 128,000 = 13,000   (profitable)
        # ARV -10%: 135,000 x 0.94 = 126,900 - 128,000 = -1,100
        # repairs +20%: 141,000 - 132,000 = 9,000
        # both: 126,900 - 132,000 = -5,100
        a = analyze_property(listing(arv=150_000, repairs=20_000))
        assert a.flip.profit_resale_down == pytest.approx(-1_100)
        assert a.flip.profit_both_stressed == pytest.approx(-5_100)
        flag = next(r for r in a.risks if r.code == "stress_unprofitable")
        assert flag.severity == MEDIUM
        assert "resale -10%" in flag.message and "-$5,100" in flag.message
        assert "repairs +20%" not in flag.message  # that scenario still profits
        # Still eligible: it is profitable, just risky.
        assert exclusion_reasons(a, FLIP) == []

    def test_high_rent_to_price(self):
        assert "high_rent" in codes(analyze_property(listing(rent=2_100)), RENT)   # 2.1%
        assert "high_rent" not in codes(analyze_property(listing(rent=2_000)), RENT)  # exactly 2%

    def test_high_rent_per_sqft(self):
        # 1,500 / 700 = $2.14 per sq ft per month
        a = analyze_property(listing(rent=1_500, sqft=700))
        assert "high_rent" in codes(a, RENT)
        assert "$2.14" in next(r.message for r in a.risks if r.code == "high_rent")

    def test_missing_sqft_skips_only_that_check(self):
        a = analyze_property(listing(sqft=None))
        assert a.rent is not None
        assert "high_rent" not in codes(a)

    def test_high_rent_does_not_affect_flip(self):
        a = analyze_property(listing(rent=2_500))
        assert "high_rent" in codes(a, RENT)
        assert "high_rent" not in codes(a, FLIP)

    def test_invalid_flag_is_high_severity(self):
        a = analyze_property(listing(arv="tbd"))
        flag = next(r for r in a.risks if r.code == "invalid_input")
        assert flag.severity == HIGH and flag.strategy == FLIP


# ----------------------------------------------------------------------
# Ranking and tie-breaking
# ----------------------------------------------------------------------

def _with_flip(analysis, **changes):
    analysis.flip = dataclasses.replace(analysis.flip, **changes)
    return analysis


class TestRanking:
    def test_flips_ranked_by_return_on_cost(self):
        analyses = analyze_all([
            listing("LOW", arv=170_000),
            listing("HIGH", arv=230_000),
            listing("MID", arv=200_000),
        ])
        assert [a.id for a in rank_flips(analyses)] == ["HIGH", "MID", "LOW"]

    def test_flip_tie_broken_by_stressed_profit_then_profit_then_id(self):
        analyses = analyze_all([listing("D"), listing("C"), listing("B"), listing("A")])
        a, b, c, d = sorted(analyses, key=lambda x: x.id)
        for x in analyses:
            _with_flip(x, return_on_cost=0.30, profit_both_stressed=10_000, net_profit=40_000)
        _with_flip(c, profit_both_stressed=20_000)   # best stress result wins the tie
        _with_flip(b, net_profit=45_000)              # then higher profit
        # a and d are fully tied, so ID order decides: A before D
        assert [x.id for x in rank_flips(analyses)] == ["C", "B", "A", "D"]

    def test_rent_tie_on_yield_broken_by_noi(self):
        # Doubling price, rent and repairs gives exactly the same net yield
        # (scaling by 2 is exact in floating point) but twice the NOI.
        analyses = analyze_all([
            listing("SMALL", price=100_000, repairs=30_000, rent=1_500),
            listing("BIG", price=200_000, repairs=60_000, rent=3_000),
        ])
        small, big = analyses
        assert small.rent.net_yield == big.rent.net_yield
        assert [a.id for a in rank_rentals(analyses)] == ["BIG", "SMALL"]

    def test_rent_full_tie_broken_by_id(self):
        analyses = analyze_all([listing("P9"), listing("P2"), listing("P5")])
        assert [a.id for a in rank_rentals(analyses)] == ["P2", "P5", "P9"]

    def test_excluded_listings_never_ranked(self):
        analyses = analyze_all([
            listing("OK"),
            listing("PEND", status="Pending", arv=400_000),          # best numbers, but pending
            listing("LOSS", price=200_000, arv=210_000, repairs=10_000),
            listing("BAD", price=None),
        ])
        assert [a.id for a in rank_flips(analyses)] == ["OK"]
        assert {a.id for a in rank_rentals(analyses)} == {"OK", "LOSS"}


# ----------------------------------------------------------------------
# Recommendations
# ----------------------------------------------------------------------

class TestRecommendations:
    def test_at_most_three(self):
        analyses = analyze_all([listing(f"P{i}", arv=180_000 + i * 5_000) for i in range(6)])
        recs = recommend(analyses, FLIP)
        assert [r.rank for r in recs] == [1, 2, 3]
        assert [r.analysis.id for r in recs] == ["P5", "P4", "P3"]

    def test_fewer_than_three_qualifying(self):
        analyses = analyze_all([
            listing("A"), listing("B", arv=220_000),
            listing("PEND", status="Pending"),
            listing("LOSS", price=200_000, arv=210_000, repairs=10_000),
        ])
        assert [r.analysis.id for r in recommend(analyses, FLIP)] == ["B", "A"]

    def test_none_qualifying(self):
        analyses = analyze_all([listing("PEND", status="Pending")])
        assert recommend(analyses, FLIP) == []
        assert recommend(analyses, RENT) == []

    def test_unknown_strategy(self):
        with pytest.raises(ValueError):
            recommend([], "condo")

    def test_flip_explanation_built_from_numbers(self):
        rec = recommend(analyze_all([listing()]), FLIP)[0]
        assert "Ranked #1 of 1" in rec.why_selected
        assert "36.2%" in rec.why_selected            # 50,000 / 138,000
        assert "$50,000" in rec.expected_return
        assert "$25,200" in rec.why_selected          # profit with both stresses
        assert "$146,809" in rec.main_risk            # break-even resale, no flags
        assert any("leaves a $44,000 profit" in v for v in rec.verify)  # +20% repairs

    def test_rent_explanation_built_from_numbers(self):
        rec = recommend(analyze_all([listing()]), RENT)[0]
        assert "8.4%" in rec.why_selected             # 11,115 / 132,000
        assert "$11,115" in rec.expected_return
        assert "7.6%" in rec.main_risk                # 10,003.50 / 132,000
        assert len(rec.verify) >= 3

    def test_main_risk_uses_flag_when_present(self):
        rec = recommend(analyze_all([listing(rent=2_500)]), RENT)[0]
        # 2,500 / 100,000 = 2.50%; two decimals so 2.03% never reads as "2.0% above 2.0%"
        assert "2.50% of the price, above the 2% threshold" in rec.main_risk

    def test_explanations_follow_custom_assumptions(self):
        a = FlipAssumptions(repair_overrun_rate=0.30)
        rec = recommend(analyze_all([listing()], flip_a=a), FLIP)[0]
        assert "repairs run 30% over" in rec.why_selected

    def test_flip_return_described_as_not_annualized(self):
        rec = recommend(analyze_all([listing()]), FLIP)[0]
        assert "return on the cash invested over 6 months; not an annual rate" in rec.expected_return


# ----------------------------------------------------------------------
# Real dataset
# ----------------------------------------------------------------------

class TestRealDataset:
    def setup_method(self):
        self.properties = load_properties(DEFAULT_DATA_FILE)
        self.original = copy.deepcopy(self.properties)
        self.analyses = analyze_all(self.properties)

    def test_all_listings_kept_for_browsing(self):
        assert len(self.analyses) == 30
        assert all(a.flip and a.rent for a in self.analyses)  # dataset has no invalid values

    def test_input_data_not_modified(self):
        assert self.properties == self.original

    def test_three_recommendations_each_none_pending_all_profitable(self):
        for strategy in (FLIP, RENT):
            recs = recommend(self.analyses, strategy)
            assert len(recs) == 3
            for rec in recs:
                assert not rec.analysis.is_pending
                assert exclusion_reasons(rec.analysis, strategy) == []

    def test_recommendations_sorted_best_first(self):
        rocs = [r.analysis.flip.return_on_cost for r in recommend(self.analyses, FLIP)]
        yields = [r.analysis.rent.net_yield for r in recommend(self.analyses, RENT)]
        assert rocs == sorted(rocs, reverse=True)
        assert yields == sorted(yields, reverse=True)

    def test_pending_count_matches_dataset(self):
        assert sum(a.is_pending for a in self.analyses) == 5

    def test_every_number_is_finite(self):
        for a in self.analyses:
            for result in (a.flip, a.rent):
                for value in dataclasses.asdict(result).values():
                    assert math.isfinite(value)


# ----------------------------------------------------------------------
# Break-even flips: described as breaking even, never as losing money
#   price 100,000, repairs 30,000 -> project cost 138,000
#   profit = ARV x 0.94 - 138,000, so ARV = (138,000 + profit) / 0.94
# ----------------------------------------------------------------------

def _arv_for_profit(profit):
    return (138_000 + profit) / 0.94


class TestBreakEven:
    @pytest.mark.parametrize("profit", [0.0, 0.3, -0.3])
    def test_profit_rounding_to_zero_breaks_even(self, profit):
        a = analyze_property(listing(arv=_arv_for_profit(profit)))
        assert a.flip.net_profit == pytest.approx(profit, abs=1e-6)
        assert codes(a, FLIP) == ["break_even"]
        message = a.risks[0].message
        assert "breaks even" in message
        assert "loses money" not in message and "-$" not in message
        assert exclusion_reasons(a, FLIP) == ["Flip only breaks even"]

    def test_one_dollar_loss_is_a_loss(self):
        a = analyze_property(listing(arv=_arv_for_profit(-1.0)))
        assert codes(a, FLIP) == ["negative_return"]
        assert "loses money: -$1" in a.risks[0].message
        assert exclusion_reasons(a, FLIP) == ["Flip loses money"]

    def test_one_dollar_profit_is_eligible(self):
        a = analyze_property(listing(arv=_arv_for_profit(1.0)))
        assert exclusion_reasons(a, FLIP) == []

    def test_break_even_resale_price_itself_breaks_even(self):
        f = calculate_flip(100_000, 200_000, 30_000)
        a = analyze_property(listing(arv=f.break_even_resale))
        assert codes(a, FLIP) == ["break_even"]

    def test_break_even_listing_never_recommended(self):
        analyses = analyze_all([listing("EVEN", arv=_arv_for_profit(0.0)), listing("OK")])
        assert [r.analysis.id for r in recommend(analyses, FLIP)] == ["OK"]


# ----------------------------------------------------------------------
# Custom assumptions must flow into every explanation and risk message
# ----------------------------------------------------------------------

class TestCustomAssumptionsInText:
    FLIP_A = FlipAssumptions(acquisition_cost_rate=0.03, selling_cost_rate=0.08, holding_months=4,
                             monthly_holding_cost=1_500, repair_overrun_rate=0.25, resale_drop_rate=0.15)
    RENT_A = RentAssumptions(vacancy_rate=0.08, operating_expense_rate=0.40, rent_drop_rate=0.05)
    LIMITS = RiskThresholds(high_rent_to_price=0.015, high_rent_per_sqft=1.50)

    def setup_method(self):
        self.analyses = analyze_all([
            listing("GOOD"),
            listing("STRESS", arv=170_000),
            listing("HIGHRENT", rent=1_700, sqft=1_000),
            listing("LOSS", price=200_000, arv=210_000, repairs=10_000),
        ], flip_a=self.FLIP_A, rent_a=self.RENT_A, thresholds=self.LIMITS)
        self.by_id = {a.id: a for a in self.analyses}
        self.flips = recommend(self.analyses, FLIP)
        self.rents = recommend(self.analyses, RENT)

    def all_text(self):
        parts = [f.message for a in self.analyses for f in a.risks]
        for rec in self.flips + self.rents:
            parts += [rec.why_selected, rec.expected_return, rec.main_risk, *rec.verify]
        return "\n".join(parts)

    def test_numbers_use_custom_assumptions(self):
        # cost = 100,000 + 3,000 + 30,000 + 4 x 1,500 = 139,000
        # profit = 200,000 x 0.92 - 139,000 = 45,000
        f = self.by_id["GOOD"].flip
        assert f.total_project_cost == pytest.approx(139_000)
        assert f.net_profit == pytest.approx(45_000)
        # gross 18,000; collected 18,000 x 0.92 = 16,560; NOI 16,560 x 0.60 = 9,936
        assert self.by_id["GOOD"].rent.noi == pytest.approx(9_936)

    def test_flip_text(self):
        good = next(r for r in self.flips if r.analysis.id == "GOOD")
        assert "$45,000" in good.expected_return
        assert "32.4%" in good.why_selected            # 45,000 / 139,000
        assert "over 4 months" in good.expected_return
        assert "repairs run 25% over and it sells for 15% less" in good.why_selected
        assert any("a 25% overrun" in v for v in good.verify)
        assert any("within 4 months at about $1,500 a month" in v for v in good.verify)

    def test_flip_risk_messages(self):
        stress = next(f for f in self.by_id["STRESS"].risks if f.code == "stress_unprofitable")
        # resale -15%: 144,500 x 0.92 = 132,940 - 139,000 = -6,060
        assert "resale -15% (-$6,060)" in stress.message
        assert "repairs +25%" not in stress.message  # 156,400 - 146,500 = +9,900
        loss = next(f for f in self.by_id["LOSS"].risks if f.code == "negative_return")
        assert "8% selling costs" in loss.message

    def test_rent_text(self):
        good = next(r for r in self.rents if r.analysis.id == "GOOD")
        assert "$9,936" in good.expected_return
        assert "5% lower rent" in good.main_risk
        assert any("within 40% of collected rent ($6,624 a year)" in v for v in good.verify)

    def test_threshold_messages_keep_decimals(self):
        messages = [f.message for f in self.by_id["HIGHRENT"].risks if f.code == "high_rent"]
        assert len(messages) == 2  # 1.7% of price and $1.70 per sq ft
        assert "above the 1.5% threshold" in messages[0]
        assert "above the $1.50 threshold" in messages[1]

    def test_no_default_values_leak_into_text(self):
        text = self.all_text()
        for default in [r"20%", r"10%", r"35%", r"6 months", r"\$1,000 a month", r"6% selling"]:
            assert not re.search(r"(?<![\d.])" + default, text), default


# ----------------------------------------------------------------------
# Risk summary
# ----------------------------------------------------------------------

class TestRiskSummary:
    def test_counts_flags_and_properties_separately(self):
        analyses = analyze_all([
            listing("CLEAN"),
            listing("PEND", status="Pending"),
            # Overlap across categories: Pending AND a losing flip.
            listing("PENDLOSS", status="Pending", price=200_000, arv=210_000, repairs=10_000),
            # Same category twice: rent 2.5% of price AND $2.50 per sq ft.
            listing("RENT2", rent=2_500, sqft=1_000),
        ])
        s = summarize_risks(analyses)
        assert s.total_flags == 5
        assert s.properties_flagged == 3
        assert s.properties_total == 4
        assert s.flags_by_code == {"high_rent": 2, "negative_return": 1, "pending": 2}
        assert s.properties_by_code == {"high_rent": ["RENT2"], "negative_return": ["PENDLOSS"],
                                        "pending": ["PEND", "PENDLOSS"]}
        assert s.multi_flag_properties == {"PENDLOSS": 2, "RENT2": 2}
        assert s.clean_properties == ["CLEAN"]

    def test_totals_are_consistent(self):
        s = summarize_risks(analyze_all(load_properties(DEFAULT_DATA_FILE)))
        assert s.total_flags == sum(s.flags_by_code.values())
        assert s.properties_flagged + len(s.clean_properties) == s.properties_total
        assert s.total_flags >= s.properties_flagged

    def test_empty(self):
        s = summarize_risks([])
        assert (s.total_flags, s.properties_flagged, s.flags_by_code) == (0, 0, {})

    def test_real_dataset_counts(self):
        s = summarize_risks(analyze_all(load_properties(DEFAULT_DATA_FILE)))
        assert s.total_flags == 24
        assert s.properties_flagged == 23
        assert s.flags_by_code == {"high_rent": 4, "negative_return": 5,
                                   "pending": 5, "stress_unprofitable": 10}
        # P019 is the one listing in two categories: losing flip + high rent per sq ft.
        assert s.multi_flag_properties == {"P019": 2}
        assert len(s.clean_properties) == 7


# ----------------------------------------------------------------------
# Page helpers: what-if scenarios and checklists
# ----------------------------------------------------------------------

class TestPageHelpers:
    def test_what_if_scenarios_reuse_calculated_values(self):
        rows = what_if_scenarios(analyze_property(listing()))
        flip = [(r.label, r.value, r.change) for r in rows if r.strategy == FLIP]
        assert flip == [
            ("Original estimate", pytest.approx(50_000), 0),
            ("Renovation costs +20%", pytest.approx(44_000), pytest.approx(-6_000)),
            ("Resale value -10%", pytest.approx(31_200), pytest.approx(-18_800)),
            ("Both: repairs +20% and resale -10%", pytest.approx(25_200), pytest.approx(-24_800)),
        ]
        rent = [r for r in rows if r.strategy == RENT]
        assert rent[0].value == pytest.approx(11_115)
        # 10% lower rent: 11,115 x 0.9 = 10,003.50
        assert rent[1].label == "Rental income -10%"
        assert rent[1].value == pytest.approx(10_003.5)
        assert rent[1].net_yield == pytest.approx(10_003.5 / 132_000)

    def test_what_if_skips_invalid_strategy(self):
        rows = what_if_scenarios(analyze_property(listing(arv=None)))
        assert {r.strategy for r in rows} == {RENT}

    def test_checklists_for_any_listing(self):
        loss = analyze_property(listing(price=200_000, arv=210_000, repairs=10_000, status="Pending"))
        items = flip_checklist(loss)
        assert items[0].startswith("Ask the agent whether the Pending sale")
        # repairs +20%: 210,000 x 0.94 - 222,000 = -24,600
        assert any("leaves a $24,600 loss" in i for i in items)
        assert "lower rent the net yield" in " ".join(rent_checklist(loss))

    def test_checklist_when_figures_missing(self):
        bad = analyze_property(listing(price=None))
        assert "List price is missing" in flip_checklist(bad)[0]
        assert "List price is missing" in rent_checklist(bad)[0]

    def test_rent_drop_noi_follows_custom_rate(self):
        r = calculate_rent(100_000, 1_500, 30_000, RentAssumptions(rent_drop_rate=0.25))
        assert r.noi_rent_down == pytest.approx(11_115 * 0.75)
