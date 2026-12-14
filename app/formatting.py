"""Small helpers that turn raw numbers into readable text for the page.

Each helper returns "—" when a value is missing or not a number, so one
bad field never breaks the whole page.
"""

MISSING = "—"


def _is_number(value):
    # bool is a subclass of int in Python, so exclude it explicitly.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def format_currency(value):
    """156000.0 -> '$156,000'"""
    if not _is_number(value):
        return MISSING
    return f"${value:,.0f}"


def format_number(value):
    """1976 -> '1,976', 1.5 -> '1.5', 2.0 -> '2'"""
    if not _is_number(value):
        return MISSING
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,}"
