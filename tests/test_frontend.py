"""Tests for the marketplace pages, photos and their connection to the scoring engine."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from app import DEFAULT_DATA_FILE, create_app
from app.data_loader import load_properties
from app.images import PLACEHOLDER, assign_photos, credits_markdown, license_counts, license_summary, load_credits
from app.scoring import FLIP, RENT, analyze_all, recommend

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "public" / "static"


def html(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.get_data(as_text=True)


def card_addresses(page):
    """Addresses of the top-3 cards, in order."""
    section = page.split('class="rec-grid"')[1].split("</section>")[0] if 'class="rec-grid"' in page else ""
    return re.findall(r'<h3 class="card-title">([^<]+)</h3>', section)


def engine_top3(strategy, keep=lambda p: True):
    props = [p for p in load_properties(DEFAULT_DATA_FILE) if keep(p)]
    return [r.analysis.property["address"] for r in recommend(analyze_all(props), strategy)]


# ----------------------------------------------------------------------
# Homepage, strategy switching and recommendations
# ----------------------------------------------------------------------

class TestHomepage:
    def test_title_and_flip_default(self, client):
        page = html(client, "/")
        assert "Top 3 Opportunities" in page
        assert "return on cash invested over 6 months" in page
        assert re.search(r'class="toggle is-active"[^>]*>Fix &amp; Flip', page)

    def test_cards_match_scoring_engine_for_each_strategy(self, client):
        assert card_addresses(html(client, "/")) == engine_top3(FLIP)
        assert card_addresses(html(client, "/?strategy=rent")) == engine_top3(RENT)

    def test_rent_mode_shows_rent_metrics_and_subtitle(self, client):
        page = html(client, "/?strategy=rent")
        assert re.search(r'class="toggle is-active"[^>]*>Buy &amp; Rent', page)
        assert "annual net rental yield" in page
        assert "Net yield / yr" in page and "Annual NOI" in page and "Monthly rent" in page

    def test_flip_card_values_come_from_engine(self, client):
        page = html(client, "/")
        # P023, rank 1: 51.7% return, $81,960 profit, $168,809 break-even.
        for value in ("#1", "51.7%", "$81,960", "$168,809"):
            assert value in page

    def test_flagged_risk_shown_as_warning(self, client):
        page = html(client, "/?strategy=rent")
        assert 'class="risk risk-warning"' in page
        assert "2.03% of the price" in page

    def test_all_30_listings_including_pending(self, client):
        page = html(client, "/")
        assert "30 properties" in page
        assert page.count('class="card tile') == 30
        assert page.count("is-pending") == 5
        assert "Not recommended: Listing is Pending" in page

    def test_strategy_switch_keeps_filters(self, client):
        page = html(client, "/?city=Dallas&max_price=200000")
        rent_link = re.search(r'<a class="toggle [^"]*"\s+href="([^"]+)"[^>]*>Buy &amp; Rent', page).group(1)
        assert "strategy=rent" in rent_link and "city=Dallas" in rent_link and "max_price=200000" in rent_link

    def test_detail_links_keep_filters(self, client):
        page = html(client, "/?strategy=rent&city=Dallas")
        assert re.search(r'href="/property/P\d+\?[^"]*strategy=rent[^"]*city=Dallas', page) or \
               re.search(r'href="/property/P\d+\?[^"]*city=Dallas[^"]*strategy=rent', page)

    def test_no_placeholder_links(self, client):
        page = html(client, "/")
        assert 'href="#"' not in page and 'href=""' not in page
        assert re.search(r'class="shortlist-link[^"]*"\s+href="/shortlist(\?[^"]*)?"', page)  # a real page, not a placeholder


# ----------------------------------------------------------------------
# Filters through the web page
# ----------------------------------------------------------------------

class TestFilterPages:
    def test_city_filter_recalculates_recommendations(self, client):
        page = html(client, "/?city=Atlanta")
        assert card_addresses(page) == engine_top3(FLIP, lambda p: p["city"] == "Atlanta")
        assert "Matching properties" in page
        assert re.search(r'<option value="Atlanta" selected>', page)

    def test_filters_kept_in_form(self, client):
        page = html(client, "/?max_price=200000&max_repairs=30000&min_return=20&type=Duplex")
        assert 'value="200000"' in page and 'value="30000"' in page and 'value="20"' in page
        assert '<option value="Duplex" selected>' in page

    def test_fewer_than_three_message(self, client):
        # Memphis has two listings: P016 (losing flip) and P008 (profitable flip).
        page = html(client, "/?city=Memphis")
        assert "Only 1 property qualifies" in page
        assert len(card_addresses(page)) == 1

    def test_no_qualifying_message(self, client):
        # Memphis with repairs up to $21,000 leaves only P016, a losing flip:
        # it matches the filters but cannot be recommended.
        page = html(client, "/?city=Memphis&max_repairs=21000")
        assert "None of the 1 matching property qualifies" in page
        assert card_addresses(page) == []

    def test_no_match_message(self, client):
        page = html(client, "/?max_price=1000")
        assert "No properties match your filters" in page
        assert "Reset filters" in page

    @pytest.mark.parametrize("query", [
        "max_price=abc", "max_repairs=-5", "min_return=lots", "city=Narnia",
        "type=Castle", "strategy=crypto", "max_price=1e999",
    ])
    def test_invalid_input_handled_gracefully(self, client, query):
        page = html(client, "/?" + query)
        assert 'class="notice notice-warning"' in page
        assert "30 properties" in page  # the bad filter was ignored, not applied

    def test_reset_link_keeps_only_strategy(self, client):
        page = html(client, "/?strategy=rent&city=Dallas")
        assert 'href="/?strategy=rent">Reset</a>' in page


# ----------------------------------------------------------------------
# Property analysis page
# ----------------------------------------------------------------------

class TestPropertyPage:
    def test_full_analysis_sections(self, client):
        page = html(client, "/property/P023")
        for text in ("1238 Ash Dr", "Strategy comparison", "Risk indicators", "Financial breakdown",
                     "What-if analysis", "What Maya should verify", "Show formulas",
                     "Back to marketplace", "$158,680", "$81,960", "Overall rank #1 of 20"):
            assert text in page, text

    def test_what_if_scenarios(self, client):
        page = html(client, "/property/P023")
        for text in ("Renovation costs +20%", "Resale value -10%", "Both: repairs +20% and resale -10%",
                     "Rental income -10%", "$78,760", "$57,896", "$54,696"):
            assert text in page, text

    def test_losses_shown_in_red(self, client):
        page = html(client, "/property/P010")
        assert '<td class="tone-negative">-$49,620</td>' in page
        assert "Not recommended: Flip loses money" in page

    def test_pending_listing_marked(self, client):
        page = html(client, "/property/P009")
        assert "This listing is Pending" in page
        assert "Ask the agent whether the Pending sale could still fall through." in page

    def test_back_link_keeps_filters(self, client):
        page = html(client, "/property/P023?strategy=rent&city=Atlanta")
        assert re.search(r'class="back-link" href="/\?strategy=rent&amp;city=Atlanta"', page)

    def test_unknown_listing_is_404(self, client):
        response = client.get("/property/NOPE")
        assert response.status_code == 404
        assert "Listing not found" in response.get_data(as_text=True)

    def test_listing_with_missing_figures(self, tmp_path):
        data = tmp_path / "properties.json"
        data.write_text(json.dumps([{"id": "X1", "address": "1 Test St", "city": "Testville"}]))
        client = create_app(data_file=data).test_client()
        page = html(client, "/property/X1")
        assert "Cannot calculate: List price is missing" in page
        assert "Not available: flip figures are missing or invalid." in page


# ----------------------------------------------------------------------
# Photos
# ----------------------------------------------------------------------

class TestPhotos:
    def setup_method(self):
        self.credits = load_credits()
        self.properties = load_properties(DEFAULT_DATA_FILE)

    def test_every_credited_photo_exists_and_is_documented(self):
        assert len(self.credits) == 30
        for c in self.credits:
            assert (STATIC / "img" / "properties" / c["file"]).is_file()
            for key in ("title", "author", "license", "source_url"):
                assert c[key], (c["file"], key)
            assert re.match(r"^(CC0|Public domain|CC BY(-SA)? [234]\.0)", c["license"])

    def test_each_listing_gets_its_own_photo_of_matching_type(self):
        photos = assign_photos(self.properties, self.credits)
        assert len(photos) == 30 and len(set(photos.values())) == 30
        for p in self.properties:
            assert p["property_type"].lower().replace(" ", "-") in photos[p["id"]]

    def test_top_three_never_share_a_photo(self):
        photos = assign_photos(self.properties, self.credits)
        for strategy in (FLIP, RENT):
            top = recommend(analyze_all(self.properties), strategy)
            assert len({photos[r.analysis.id] for r in top}) == 3

    def test_assignment_is_stable(self):
        assert assign_photos(self.properties, self.credits) == \
               assign_photos(list(reversed(self.properties)), self.credits)

    def test_unknown_type_and_no_photos(self):
        assert assign_photos([{"id": "Z", "property_type": "Castle"}], self.credits)["Z"].startswith("img/properties/")
        assert assign_photos([{"id": "Z"}], []) == {"Z": PLACEHOLDER}

    def test_pages_include_fallback_and_disclosure(self, client):
        page = html(client, "/")
        assert "onerror=" in page and "placeholder.svg" in page
        assert "Illustrative photos · Synthetic listings" in page
        assert client.get("/static/img/placeholder.svg").status_code == 200

    def test_credits_page(self, client):
        page = html(client, "/credits")
        assert page.count("<tr>") == 31  # header + 30 photos
        assert "commons.wikimedia.org" in page


def test_dataset_unchanged():
    digest = hashlib.sha256(Path(DEFAULT_DATA_FILE).read_bytes()).hexdigest()
    assert digest == "850eb56298f3ca2a6865dab9d732a588795b9cb06111d7a711b5948f42ebd3ca"


# ----------------------------------------------------------------------
# Usability pass: strategy order, rank label, filter round trip,
# assumptions, photo labels, wording, license counts
# ----------------------------------------------------------------------

def strategy_order_by_section(page):
    """For each section of the property page, the order its strategy blocks appear in."""
    order = {}
    sections = re.split(r'<h2 class="section-title">', page)[1:]
    for section in sections:
        title = section.split("</h2>")[0]
        found = re.findall(r'data-strategy="(flip|rent)"', section)
        if found:
            order[title] = list(dict.fromkeys(found))  # first appearance of each
    return order


class TestStrategyOrder:
    SECTIONS = ["Strategy comparison", "Financial breakdown", "What-if analysis", "What Maya should verify"]

    @pytest.mark.parametrize("strategy, expected", [("flip", ["flip", "rent"]), ("rent", ["rent", "flip"])])
    def test_selected_strategy_first_in_every_section(self, client, strategy, expected):
        order = strategy_order_by_section(html(client, f"/property/P023?strategy={strategy}"))
        assert set(order) == set(self.SECTIONS)
        for title in self.SECTIONS:
            assert order[title] == expected, title

    def test_default_is_flip_first(self, client):
        order = strategy_order_by_section(html(client, "/property/P023"))
        assert order["Financial breakdown"] == ["flip", "rent"]

    def test_selected_tag_on_chosen_strategy(self, client):
        page = html(client, "/property/P023?strategy=rent")
        first_card = page.split('class="card compare-card')[1]
        assert first_card.startswith(' is-selected" data-strategy="rent"')
        assert page.count('class="selected-tag"') == 1


class TestRankLabelAndFilterRoundTrip:
    def test_overall_rank_label_and_note(self, client):
        page = html(client, "/property/P004?strategy=rent&city=Dallas")
        # P004 is #2 for rentals overall, and still "#2" even though Dallas is filtered.
        assert "Overall rank #2 of 25 qualifying Buy &amp; Rent listings" in page
        assert "Overall rank #3 of 20 qualifying Fix &amp; Flip listings" in page
        assert "ignores marketplace filters" in page
        assert "Ranked #" not in page

    def test_filters_survive_listing_and_back(self, client):
        query = "strategy=rent&city=Dallas&type=Single+Family&max_price=200000&max_repairs=30000&min_return=10"
        market = html(client, "/?" + query)
        link = re.search(r'href="(/property/P\d+\?[^"]+)"', market).group(1).replace("&amp;", "&")
        for part in ("strategy=rent", "city=Dallas", "type=Single+Family", "max_price=200000",
                     "max_repairs=30000", "min_return=10"):
            assert part in link, part

        detail = html(client, link)
        back = re.search(r'class="back-link" href="([^"]+)"', detail).group(1).replace("&amp;", "&")
        returned = html(client, back)
        assert '<option value="Dallas" selected>' in returned
        assert '<option value="Single Family" selected>' in returned
        for value in ('value="200000"', 'value="30000"', 'value="10"'):
            assert value in returned
        assert card_addresses(returned) == card_addresses(market)

    def test_strategy_switch_on_detail_page_keeps_listing_and_filters(self, client):
        page = html(client, "/property/P004?strategy=rent&city=Dallas")
        flip_link = re.search(r'<a class="toggle [^"]*"\s+href="([^"]+)"[^>]*>Fix &amp; Flip', page).group(1)
        assert flip_link.startswith("/property/P004?")
        assert "strategy=flip" in flip_link and "city=Dallas" in flip_link


class TestAssumptionsAndWording:
    def test_assumption_summary_visible_formulas_folded(self, client):
        page = html(client, "/property/P023")
        visible, folded = page.split("<details")[0], page.split("<details")[1].split("</details>")[0]
        assert "2% acquisition · 6 months × $1,000 holding · 6% selling costs" in visible
        assert "5% vacancy · 35% operating expenses" in visible
        assert "<summary>Show formulas</summary>" in folded
        assert "Break-even resale" in folded and "Total project cost ÷ (1 − 6%)" in folded

    def test_no_issue_wording(self, client):
        page = html(client, "/property/P023")  # P023 has no risk flags
        assert "No issues detected by these screening rules. Estimates still need verification." in page
        assert "No risk flags" not in page

    def test_illustrative_photo_label_on_every_image(self, client):
        market = html(client, "/")
        assert market.count('class="photo-label">Illustrative photo') == 3 + 30
        detail = html(client, "/property/P023")
        assert detail.count('class="photo-label">Illustrative photo') == 1


class TestLicenseCounts:
    def setup_method(self):
        self.credits = load_credits()

    def test_counts_derived_from_credits(self):
        independent = sum(1 for c in self.credits if c["license"].startswith("CC BY-SA "))
        counts = dict(license_counts(self.credits))
        assert counts["CC BY-SA"] == independent == 25
        assert sum(counts.values()) == len(self.credits) == 30
        assert license_summary(self.credits) == "30 photos: 25 CC BY-SA, 3 CC0, 1 CC BY, 1 Public domain"

    def test_counts_follow_the_data(self):
        fake = [{"license": "CC BY-SA 4.0"}, {"license": "CC BY-SA 2.0"}, {"license": "CC0"}]
        assert license_counts(fake) == [("CC BY-SA", 2), ("CC0", 1)]

    def test_credits_page_and_doc_use_derived_summary(self, client):
        assert f"<strong>{license_summary(self.credits)}.</strong>" in html(client, "/credits")
        doc = (ROOT / "docs" / "IMAGE_CREDITS.md").read_text(encoding="utf-8")
        assert doc == credits_markdown(self.credits)  # regenerate the doc if this fails
        assert "26 CC BY-SA" not in doc


def test_price_filter_says_it_filters_list_price(client):
    page = html(client, "/")
    assert '<label for="max_price">Max list price ($)</label>' in page


def test_shortlist_explains_database_storage_linked_to_browser(client):
    page = html(client, "/shortlist")
    assert "Your shortlist is stored in our database and linked to this browser." in page
    assert "Clearing cookies or using another browser starts a separate shortlist." in page
    assert "Saved in this browser" not in page
