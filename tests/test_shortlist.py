"""Shortlist behaviour through the web pages (uses the FakeStore from conftest)."""

import re

import pytest

from app import create_app
from app.db import MAX_NOTE_LENGTH, ShortlistStore
from tests.fakes import FakeStore


def token(client, url="/"):
    """Load a page the way a browser would and read its CSRF token."""
    page = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def post(client, action, follow=True, **form):
    form.setdefault("csrf_token", token(client))
    return client.post(f"/shortlist/{action}", data=form, follow_redirects=follow)


def saved(store):
    return sorted(pid for (_, pid) in store.rows)


def visitor_of(client):
    with client.session_transaction() as session:
        return session.get("visitor_id")


# ----------------------------------------------------------------------
# Saving, duplicates, removing
# ----------------------------------------------------------------------

class TestSaveAndRemove:
    def test_save_shows_success_after_commit(self, client, store):
        response = post(client, "add", property_id="P023", next="/?strategy=rent&city=Atlanta")
        page = response.get_data(as_text=True)
        assert saved(store) == ["P023"]
        assert "P023 saved to your shortlist." in page
        assert response.request.path == "/" and response.request.args["city"] == "Atlanta"
        assert 'aria-label="1 saved"' in page
        assert 'aria-label="Remove P023 from shortlist"' in page  # button now shows saved state

    def test_duplicate_save_keeps_one_row(self, client, store):
        post(client, "add", property_id="P023")
        page = post(client, "add", property_id="P023").get_data(as_text=True)
        assert saved(store) == ["P023"]
        assert "P023 is already in your shortlist." in page

    def test_remove(self, client, store):
        post(client, "add", property_id="P023")
        page = post(client, "remove", property_id="P023").get_data(as_text=True)
        assert saved(store) == []
        assert "P023 removed from your shortlist." in page

    def test_remove_something_not_saved(self, client, store):
        post(client, "add", property_id="P001")
        page = post(client, "remove", property_id="P023").get_data(as_text=True)
        assert saved(store) == ["P001"]
        assert "That property was not in your shortlist." in page

    @pytest.mark.parametrize("bad_id", ["P999", "", "p023", "../P023", "P023' OR 1=1 --", "x" * 500])
    def test_unknown_property_ids_rejected(self, client, store, bad_id):
        page = post(client, "add", property_id=bad_id).get_data(as_text=True)
        assert store.rows == {}
        assert "add" not in store.calls
        assert "isn&#39;t in this week&#39;s listings, so it was not saved." in page  # escaped apostrophes

    def test_browsing_without_saving_never_touches_database(self, client, store):
        client.get("/")
        client.get("/property/P023")
        assert store.calls == []
        assert visitor_of(client) is None  # visitor ID is created on first save only

    def test_detail_page_button(self, client, store):
        assert "Save to shortlist" in client.get("/property/P004").get_data(as_text=True)
        post(client, "add", property_id="P004")
        assert "Saved · Remove" in client.get("/property/P004").get_data(as_text=True)


# ----------------------------------------------------------------------
# Notes
# ----------------------------------------------------------------------

class TestNotes:
    def test_edit_notes_and_escape_on_display(self, client, store):
        post(client, "add", property_id="P023")
        note = '<script>alert("x")</script> Check roof & HVAC'
        page = post(client, "notes", property_id="P023", notes=note, next="/shortlist").get_data(as_text=True)
        assert store.rows[(visitor_of(client), "P023")]["notes"] == note
        assert "Notes saved for P023." in page
        assert "<script>alert" not in page
        assert "&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt; Check roof &amp; HVAC" in page

    def test_notes_too_long_rejected_without_database_call(self, client, store):
        post(client, "add", property_id="P023")
        page = post(client, "notes", property_id="P023", notes="x" * (MAX_NOTE_LENGTH + 1)).get_data(as_text=True)
        assert "Nothing was saved" in page
        assert "set_notes" not in store.calls
        assert store.rows[(visitor_of(client), "P023")]["notes"] == ""

    def test_notes_for_unsaved_property(self, client, store):
        post(client, "add", property_id="P001")
        page = post(client, "notes", property_id="P023", notes="hello").get_data(as_text=True)
        assert "not in your shortlist, so the notes were not saved" in page

    def test_notes_survive_in_shortlist_page(self, client, store):
        post(client, "add", property_id="P023")
        post(client, "notes", property_id="P023", notes="Offer at 125k")
        assert ">Offer at 125k</textarea>" in client.get("/shortlist").get_data(as_text=True)


# ----------------------------------------------------------------------
# Visitor isolation and cookies
# ----------------------------------------------------------------------

class TestVisitors:
    def test_each_visitor_sees_only_their_own_list(self, app, store):
        maya, other = app.test_client(), app.test_client()
        post(maya, "add", property_id="P023")
        post(maya, "notes", property_id="P023", notes="Maya's private note")
        post(other, "add", property_id="P004")

        assert visitor_of(maya) != visitor_of(other)
        maya_page = maya.get("/shortlist").get_data(as_text=True)
        other_page = other.get("/shortlist").get_data(as_text=True)
        assert "1238 Ash Dr" in maya_page and "2765 Walnut Dr" not in maya_page
        assert "2765 Walnut Dr" in other_page and "1238 Ash Dr" not in other_page
        assert "Maya&#39;s private note" not in other_page

    def test_one_visitor_cannot_remove_or_edit_anothers(self, app, store):
        maya, other = app.test_client(), app.test_client()
        post(maya, "add", property_id="P023")
        post(other, "remove", property_id="P023")
        post(other, "notes", property_id="P023", notes="hijack")
        row = store.rows[(visitor_of(maya), "P023")]
        assert row["notes"] == ""

    def test_forged_cookie_is_ignored(self, client, store):
        post(client, "add", property_id="P023")
        client.set_cookie("session", "forged.value.signature")
        page = client.get("/shortlist").get_data(as_text=True)
        assert "No saved properties yet" in page
        assert saved(store) == ["P023"]  # the real row is untouched

    def test_session_cookie_is_signed_long_lived_and_httponly(self, client):
        response = post(client, "add", follow=False, property_id="P023")
        cookie = response.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Expires=" in cookie

    def test_secret_key_required(self, monkeypatch):
        monkeypatch.setenv("SECRET_KEY", "")
        with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
            create_app(store=FakeStore())


# ----------------------------------------------------------------------
# CSRF and redirects
# ----------------------------------------------------------------------

class TestCsrf:
    @pytest.mark.parametrize("action", ["add", "remove", "notes"])
    def test_missing_token_rejected(self, client, store, action):
        client.get("/")
        response = client.post(f"/shortlist/{action}", data={"property_id": "P023", "notes": "x"})
        assert response.status_code == 400
        assert store.calls == []

    def test_wrong_token_rejected(self, client, store):
        client.get("/")
        response = client.post("/shortlist/add", data={"property_id": "P023", "csrf_token": "guess"})
        assert response.status_code == 400 and store.rows == {}

    def test_token_from_another_visitor_rejected(self, app, store):
        maya, attacker = app.test_client(), app.test_client()
        attacker_token = token(attacker)
        maya.get("/")
        response = maya.post("/shortlist/add", data={"property_id": "P023", "csrf_token": attacker_token})
        assert response.status_code == 400 and store.rows == {}

    def test_get_cannot_change_data(self, client, store):
        assert client.get("/shortlist/add?property_id=P023").status_code == 405
        assert store.rows == {}

    @pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/x", "/\\evil.example", "javascript:alert(1)"])
    def test_no_open_redirect(self, client, target):
        response = post(client, "add", follow=False, property_id="P023", next=target)
        assert response.headers["Location"] == "/"


# ----------------------------------------------------------------------
# Database failures
# ----------------------------------------------------------------------

class TestDatabaseFailures:
    def failing_client(self):
        store = FakeStore()
        app = create_app(store=store)
        client = app.test_client()
        post(client, "add", property_id="P023")  # works while the database is up
        store.fail = True
        return client, store

    def test_browsing_still_works_with_clear_notice(self):
        client, _ = self.failing_client()
        for url in ("/", "/?strategy=rent", "/property/P023"):
            response = client.get(url)
            page = response.get_data(as_text=True)
            assert response.status_code == 200
            assert "Your shortlist can't be loaded right now" in page
        assert "Top 3 Opportunities" in client.get("/").get_data(as_text=True)

    def test_save_fails_clearly_and_nothing_is_claimed(self):
        client, store = self.failing_client()
        page = post(client, "add", property_id="P004").get_data(as_text=True)
        assert "The shortlist is unavailable right now, so nothing was changed." in page
        assert "saved to your shortlist" not in page
        assert saved(store) == ["P023"]

    @pytest.mark.parametrize("action, form", [("remove", {"property_id": "P023"}),
                                              ("notes", {"property_id": "P023", "notes": "hi"})])
    def test_remove_and_notes_fail_clearly(self, action, form):
        client, store = self.failing_client()
        page = post(client, action, **form).get_data(as_text=True)
        assert "nothing was changed" in page
        assert saved(store) == ["P023"] and store.rows[next(iter(store.rows))]["notes"] == ""

    def test_shortlist_page_returns_503(self):
        client, _ = self.failing_client()
        response = client.get("/shortlist")
        assert response.status_code == 503
        assert "database is not responding" in response.get_data(as_text=True)

    def test_unconfigured_database_never_falls_back_to_memory(self, monkeypatch):
        app = create_app(store=ShortlistStore(""))
        client = app.test_client()
        page = post(client, "add", property_id="P023").get_data(as_text=True)
        assert "nothing was changed" in page
        assert client.get("/shortlist").status_code == 503


# ----------------------------------------------------------------------
# Filters, shortlist page and comparison
# ----------------------------------------------------------------------

class TestShortlistPages:
    def test_empty_state(self, client):
        page = client.get("/shortlist").get_data(as_text=True)
        assert "No saved properties yet" in page

    def test_filters_preserved_through_shortlist(self, client):
        page = client.get("/?strategy=rent&city=Dallas&max_price=200000").get_data(as_text=True)
        link = re.search(r'class="shortlist-link[^"]*"\s+href="([^"]+)"', page).group(1).replace("&amp;", "&")
        assert "strategy=rent" in link and "city=Dallas" in link and "max_price=200000" in link
        shortlist_page = client.get(link).get_data(as_text=True)
        back = re.search(r'class="back-link" href="([^"]+)"', shortlist_page).group(1).replace("&amp;", "&")
        assert back.startswith("/?") and "city=Dallas" in back and "max_price=200000" in back

    def test_save_from_filtered_page_returns_to_same_place(self, client):
        response = post(client, "add", follow=False, property_id="P024",
                        next="/?strategy=rent&city=Dallas#tile-P024")
        assert response.headers["Location"] == "/?strategy=rent&city=Dallas#tile-P024"

    def test_shortlist_shows_both_return_types_with_periods(self, client):
        post(client, "add", property_id="P023")
        page = client.get("/shortlist").get_data(as_text=True)
        assert "51.7%" in page and "9.5%" in page
        assert "6-mo return" in page and "Net yield / yr" in page
        assert "not annualized" in page


class TestCompare:
    def setup_client(self, client, ids=("P023", "P021", "P004", "P024")):
        for pid in ids:
            post(client, "add", property_id=pid)

    def compare(self, client, ids):
        query = "&".join(f"compare={i}" for i in ids)
        return client.get(f"/shortlist/compare?{query}", follow_redirects=True)

    def test_compare_two_uses_engine_values(self, client):
        self.setup_client(client)
        response = self.compare(client, ["P023", "P021"])
        page = response.get_data(as_text=True)
        assert response.request.path == "/shortlist/compare"
        for text in ("1238 Ash Dr", "754 Mesquite Dr", "51.7%", "49.9%", "$81,960", "$112,620",
                     "12.9%", "$28,454", "Return on cost (6 mo)", "Net yield on cost (per year)",
                     "Fix &amp; Flip · 6-month, not annualized", "Buy &amp; Rent · annual"):
            assert text in page, text
        assert "Monthly rent estimate is 2.03% of the price" in page   # P021 risk flag
        assert page.count("★") >= 6

    def test_compare_three(self, client):
        self.setup_client(client)
        page = self.compare(client, ["P023", "P021", "P004"]).get_data(as_text=True)
        assert page.count('class="card compare-column"') == 3

    def test_more_than_three_rejected(self, client):
        self.setup_client(client)
        response = self.compare(client, ["P023", "P021", "P004", "P024"])
        assert response.request.path == "/shortlist"
        assert "Compare at most 3 at a time" in response.get_data(as_text=True)

    @pytest.mark.parametrize("ids, message", [(["P023"], "Select two or three"),
                                              (["P023", "P009"], "Only properties in your shortlist"),
                                              (["P023", "P999"], "Only properties in your shortlist")])
    def test_invalid_selection(self, client, ids, message):
        self.setup_client(client)
        response = self.compare(client, ids)
        assert response.request.path == "/shortlist"
        assert message in response.get_data(as_text=True)

    def test_duplicates_in_selection_counted_once(self, client):
        self.setup_client(client)
        page = self.compare(client, ["P023", "P023", "P021"]).get_data(as_text=True)
        assert page.count('class="card compare-column"') == 2
