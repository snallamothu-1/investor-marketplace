"""Tests for app/listing_filters.py (no Flask needed)."""

import pytest

from app.listing_filters import (
    Filters, apply_filters, filter_options, parse_filters, sort_for_browsing, strategy_return,
)
from app.scoring import FLIP, RENT, analyze_all

CITIES = ["Atlanta", "Dallas"]
TYPES = ["Duplex", "Single Family"]


def parse(**args):
    return parse_filters(args, CITIES, TYPES)


def listing(id, price=100_000, arv=200_000, repairs=30_000, rent=1_500, city="Dallas",
            property_type="Single Family", status="Active"):
    return {"id": id, "list_price": price, "arv_estimate": arv, "repair_estimate": repairs,
            "rent_estimate_monthly": rent, "city": city, "property_type": property_type,
            "status": status, "sqft": 1_500}


class TestParsing:
    def test_defaults(self):
        f, warnings = parse()
        assert f == Filters() and f.strategy == FLIP and warnings == []
        assert not f.is_filtered

    def test_valid_values(self):
        f, warnings = parse(strategy="rent", city="dallas", type="duplex",
                            max_price="$200,000", max_repairs="30000", min_return="7.5%")
        assert warnings == []
        assert (f.strategy, f.city, f.property_type) == (RENT, "Dallas", "Duplex")  # canonical spelling
        assert (f.max_price, f.max_repairs, f.min_return) == (200_000, 30_000, 7.5)
        assert f.is_filtered

    @pytest.mark.parametrize("bad", ["abc", "1e999", "nan", "--5", "12abc"])
    def test_bad_numbers_ignored_with_warning(self, bad):
        f, warnings = parse(max_price=bad)
        assert f.max_price is None
        assert len(warnings) == 1 and "Maximum price" in warnings[0]

    def test_negative_limits_rejected_but_negative_min_return_allowed(self):
        f, warnings = parse(max_price="-5", max_repairs="-1", min_return="-10")
        assert f.max_price is None and f.max_repairs is None
        assert f.min_return == -10
        assert len(warnings) == 2

    def test_unknown_choices_ignored(self):
        f, warnings = parse(strategy="condo", city="Narnia", type="Castle")
        assert (f.strategy, f.city, f.property_type) == (FLIP, "", "")
        assert len(warnings) == 3

    def test_blank_values_mean_no_filter(self):
        f, warnings = parse(city="", max_price="  ", min_return="")
        assert f == Filters() and warnings == []

    def test_as_args_round_trip(self):
        f, _ = parse(strategy="rent", city="Dallas", max_price="200000", min_return="7.5")
        args = f.as_args()
        assert args == {"strategy": "rent", "city": "Dallas", "max_price": "200000", "min_return": "7.5"}
        assert parse(**args)[0] == f
        assert f.as_args(strategy=FLIP)["strategy"] == FLIP  # switching keeps the other filters
        assert f.as_args(strategy=FLIP)["city"] == "Dallas"


class TestApplying:
    def setup_method(self):
        self.analyses = analyze_all([
            listing("CHEAP", price=90_000, repairs=10_000),
            listing("PRICEY", price=300_000, arv=420_000, repairs=60_000),
            listing("ATL", city="Atlanta", property_type="Duplex"),
            listing("NOPRICE", price=None),
        ])

    def ids(self, **args):
        return sorted(a.id for a in apply_filters(self.analyses, parse(**args)[0]))

    def test_no_filters_keeps_everything(self):
        assert len(self.ids()) == 4

    def test_city_and_type(self):
        assert self.ids(city="Atlanta") == ["ATL"]
        assert self.ids(type="Duplex") == ["ATL"]
        assert self.ids(city="Atlanta", type="Single Family") == []

    def test_max_price_is_inclusive_and_drops_missing_prices(self):
        assert self.ids(max_price="100000") == ["ATL", "CHEAP"]
        assert self.ids(max_price="90000") == ["CHEAP"]

    def test_max_repairs(self):
        assert self.ids(max_repairs="10000") == ["CHEAP"]

    def test_min_return_uses_selected_strategy(self):
        # CHEAP flip: cost 90,000 + 1,800 + 10,000 + 6,000 = 107,800;
        # profit 188,000 - 107,800 = 80,200 -> 74.4% return on cost.
        assert "CHEAP" in self.ids(min_return="74")
        assert "CHEAP" not in self.ids(min_return="75")
        # CHEAP rent: NOI 11,115 / (91,800 + 10,000) = 10.9% net yield.
        assert "CHEAP" in self.ids(strategy="rent", min_return="10.9")
        assert "CHEAP" not in self.ids(strategy="rent", min_return="11")

    def test_min_return_exact_boundary_not_lost_to_float_noise(self):
        cheap = next(a for a in self.analyses if a.id == "CHEAP")
        exact = strategy_return(cheap, FLIP) * 100
        assert "CHEAP" in self.ids(min_return=repr(exact))

    def test_min_return_drops_listings_without_a_return(self):
        assert "NOPRICE" not in self.ids(min_return="-1000")


def test_sort_for_browsing_best_first_missing_last():
    analyses = analyze_all([listing("LOW", arv=150_000), listing("NONE", price=None),
                            listing("HIGH", arv=250_000)])
    assert [a.id for a in sort_for_browsing(analyses, FLIP)] == ["HIGH", "LOW", "NONE"]


def test_filter_options_come_from_data():
    props = [listing("A", city="Memphis"), listing("B", city="Atlanta", property_type="Duplex"),
             listing("C", city="Memphis")]
    assert filter_options(props) == {"cities": ["Atlanta", "Memphis"],
                                     "property_types": ["Duplex", "Single Family"]}
