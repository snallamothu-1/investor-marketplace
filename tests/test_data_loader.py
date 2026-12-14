import json

import pytest

from app import DEFAULT_DATA_FILE
from app.data_loader import DataLoadError, load_properties


def test_loads_all_listings_from_real_dataset():
    properties = load_properties(DEFAULT_DATA_FILE)
    assert len(properties) == 30
    assert properties[0]["id"] == "P001"


def test_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(DataLoadError, match="not found"):
        load_properties(tmp_path / "nope.json")


def test_invalid_json_raises_clear_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(DataLoadError, match="not valid JSON"):
        load_properties(bad)


def test_non_list_json_is_rejected(tmp_path):
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"id": "P001"}))
    with pytest.raises(DataLoadError, match="Expected a list"):
        load_properties(wrong)
