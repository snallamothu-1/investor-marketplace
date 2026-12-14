import json

from app import create_app


def test_homepage_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"BrickWise" in response.data


def test_homepage_shows_listings_from_dataset(client):
    html = client.get("/").get_data(as_text=True)
    assert "30 properties" in html
    # First listing in data/properties.json, with all requested fields.
    assert "1525 Hickory Ln" in html
    assert "Fort Worth" in html
    assert "$156,000" in html   # price
    assert "1,976 sqft" in html
    assert "$25,000" in html    # repairs
    assert "$254,000" in html   # ARV
    assert "$2,660" in html     # rent


def test_homepage_reads_whatever_file_it_is_given(tmp_path):
    """Proves listings are not hardcoded, and that missing fields don't crash the page."""
    data_file = tmp_path / "properties.json"
    data_file.write_text(json.dumps([{"id": "T1", "address": "1 Test St", "city": "Testville"}]))
    client = create_app(data_file=data_file).test_client()

    html = client.get("/").get_data(as_text=True)
    assert "1 property<" in html
    assert "1 Test St" in html
    assert "1525 Hickory Ln" not in html
    assert "—" in html  # missing price etc. shown as a dash
