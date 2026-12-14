from app.formatting import MISSING, format_currency, format_number, format_percent


def test_format_currency():
    assert format_currency(156000.0) == "$156,000"
    assert format_currency(254000) == "$254,000"


def test_format_negative_currency():
    assert format_currency(-1100) == "-$1,100"
    assert format_currency(-22600.4) == "-$22,600"
    assert format_currency(-0.4) == "$0"  # rounds to zero: no "-$0"


def test_format_number():
    assert format_number(1976) == "1,976"
    assert format_number(1.5) == "1.5"
    assert format_number(2.0) == "2"


def test_missing_or_bad_values_show_dash():
    for bad in (None, "", "abc", True):
        assert format_currency(bad) == MISSING
        assert format_number(bad) == MISSING


def test_format_percent():
    assert format_percent(0.51651) == "51.7%"
    assert format_percent(-0.161) == "-16.1%"
    assert format_percent(None) == MISSING
