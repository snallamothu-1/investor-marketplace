"""Reads property listings from the JSON dataset.

This module only reads the file. It never writes to it, so the original
dataset stays unchanged.
"""

import json
from pathlib import Path


class DataLoadError(Exception):
    """Raised when the dataset file is missing or is not valid JSON."""


def load_properties(path):
    """Return the list of property dictionaries stored in `path`."""
    path = Path(path)

    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as error:
        raise DataLoadError(f"Dataset not found: {path}") from error
    except json.JSONDecodeError as error:
        raise DataLoadError(f"Dataset is not valid JSON: {path} ({error})") from error

    if not isinstance(data, list):
        raise DataLoadError(f"Expected a list of listings in {path}")

    return data
