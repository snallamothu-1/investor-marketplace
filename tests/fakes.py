"""A stand-in for app.db.ShortlistStore used by tests.

It follows the same rules as the real table (one row per visitor and
listing, notes length limit) and can simulate an outage with fail=True.
It is only ever used by tests; the app itself never falls back to it.
"""

from datetime import datetime, timezone

from app.db import MAX_NOTE_LENGTH, ShortlistUnavailable


class FakeStore:
    configured = True

    def __init__(self, fail=False):
        self.rows = {}        # (visitor_id, property_id) -> row
        self.fail = fail
        self.calls = []

    def _check(self, name):
        self.calls.append(name)
        if self.fail:
            raise ShortlistUnavailable("The shortlist database could not be reached or timed out.")

    def items(self, visitor_id):
        self._check("items")
        rows = [dict(r) for (v, _), r in self.rows.items() if v == visitor_id]
        return sorted(rows, key=lambda r: (r["created_at"], r["property_id"]), reverse=True)

    def add(self, visitor_id, property_id):
        self._check("add")
        key = (visitor_id, property_id)
        if key in self.rows:
            return False
        now = datetime.now(timezone.utc)
        self.rows[key] = {"property_id": property_id, "notes": "", "created_at": now, "updated_at": now}
        return True

    def remove(self, visitor_id, property_id):
        self._check("remove")
        return self.rows.pop((visitor_id, property_id), None) is not None

    def set_notes(self, visitor_id, property_id, notes):
        if len(notes) > MAX_NOTE_LENGTH:
            raise ValueError("too long")
        self._check("set_notes")
        row = self.rows.get((visitor_id, property_id))
        if row is None:
            return False
        row["notes"], row["updated_at"] = notes, datetime.now(timezone.utc)
        return True
