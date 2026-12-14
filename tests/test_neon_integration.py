"""Real database check against the Neon database in .env. Opt-in only:

    RUN_NEON_TESTS=1 python -m pytest tests/test_neon_integration.py -v

Uses brand-new random visitor IDs, so it never reads or changes anyone
else's rows, and deletes exactly the rows those IDs created at the end.
Requires the schema to exist (flask --app run init-db).
"""

import os
import uuid

import psycopg2
import pytest
from dotenv import dotenv_values

from app import PROJECT_ROOT
from app.db import ShortlistStore

pytestmark = pytest.mark.skipif(os.environ.get("RUN_NEON_TESTS") != "1",
                                reason="set RUN_NEON_TESTS=1 to run the real Neon check")


@pytest.fixture
def neon():
    url = (dotenv_values(PROJECT_ROOT / ".env").get("DATABASE_URL") or "").strip()
    if not url:
        pytest.skip("DATABASE_URL is not set in .env")
    visitors = [str(uuid.uuid4()), str(uuid.uuid4())]
    yield url, visitors
    # Clean up only the rows created by these test visitors.
    conn = psycopg2.connect(url, connect_timeout=10)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM shortlist_items WHERE visitor_id = ANY(%s::uuid[])", (visitors,))
            cur.execute("SELECT count(*) FROM shortlist_items WHERE visitor_id = ANY(%s::uuid[])", (visitors,))
            assert cur.fetchone()[0] == 0
    finally:
        conn.close()


def test_saved_record_survives_reconnect(neon):
    url, (maya, other) = neon

    first = ShortlistStore(url)          # each call opens and closes its own connection
    assert first.add(maya, "P023") is True
    assert first.add(maya, "P023") is False                       # duplicate prevented by the table
    assert first.set_notes(maya, "P023", "Integration check note") is True
    del first

    reopened = ShortlistStore(url)       # brand-new store and connection
    rows = reopened.items(maya)
    assert [r["property_id"] for r in rows] == ["P023"]
    assert rows[0]["notes"] == "Integration check note"
    assert rows[0]["updated_at"] >= rows[0]["created_at"]

    assert reopened.items(other) == []                            # visitors are isolated
    assert reopened.remove(other, "P023") is False                # and cannot remove each other's rows
    assert [r["property_id"] for r in ShortlistStore(url).items(maya)] == ["P023"]
