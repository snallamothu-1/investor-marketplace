"""app/db.py against a fake psycopg2 connection: no network needed."""

import re

import psycopg2
import pytest

from app.db import SCHEMA_FILE, ShortlistStore, ShortlistUnavailable

URL = "postgresql://maya:s3cret-pass@db.example.test/brickwise?sslmode=require"
VISITOR = "8a3b7a5e-2b39-4a4f-9a3e-2a3f0d6b1c11"


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise psycopg2.errors.UniqueViolation("duplicate key value violates unique constraint")

    def fetchone(self):
        return self.conn.fetchone_result

    def fetchall(self):
        return self.conn.fetchall_result


class FakeConn:
    def __init__(self):
        self.executed, self.committed, self.rolled_back, self.closed = [], False, False, False
        self.fetchone_result, self.fetchall_result, self.fail_on = (1,), [], None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *rest):
        if exc_type:
            self.rolled_back = True
        else:
            self.committed = True
        return False

    def cursor(self):
        return FakeCursor(self)

    def close(self):
        self.closed = True


@pytest.fixture
def conn(monkeypatch):
    fake = FakeConn()
    calls = []

    def connect(url, **kwargs):
        calls.append((url, kwargs))
        return fake

    monkeypatch.setattr(psycopg2, "connect", connect)
    fake.connect_calls = calls
    return fake


def test_connect_timeout_statement_timeout_commit_and_close(conn):
    assert ShortlistStore(URL).add(VISITOR, "P023") is True
    assert conn.connect_calls == [(URL, {"connect_timeout": 10})]
    assert conn.executed[0] == ("SELECT set_config('statement_timeout', %s, true)", ("5000ms",))
    assert conn.committed and not conn.rolled_back and conn.closed


def test_queries_are_parameterized(conn):
    store = ShortlistStore(URL)
    evil = "P023'; DROP TABLE shortlist_items; --"
    store.add(VISITOR, evil)
    store.remove(VISITOR, evil)
    store.set_notes(VISITOR, evil, evil)
    store.items(VISITOR)
    for sql, params in conn.executed[1:]:
        assert evil not in sql and VISITOR not in sql
        assert "%s" in sql and params
    assert ("P023'; DROP TABLE shortlist_items; --") in conn.executed[1][1]


def test_duplicate_add_reports_false(conn):
    conn.fetchone_result = None  # ON CONFLICT DO NOTHING returned no row
    assert ShortlistStore(URL).add(VISITOR, "P023") is False
    assert "ON CONFLICT (visitor_id, property_id) DO NOTHING" in conn.executed[1][0]


def test_database_error_rolls_back_closes_and_hides_details(conn):
    conn.fail_on = "INSERT"
    with pytest.raises(ShortlistUnavailable) as caught:
        ShortlistStore(URL).add(VISITOR, "P023")
    assert conn.rolled_back and not conn.committed and conn.closed
    assert "UniqueViolation" in str(caught.value)
    assert "duplicate key" not in str(caught.value.__cause__)


def test_unreachable_database_message_is_sanitized(monkeypatch):
    def refuse(url, **kwargs):
        raise psycopg2.OperationalError(f'connection to server at "db.example.test" failed: password '
                                        f'authentication failed for user "maya" ({url})')
    monkeypatch.setattr(psycopg2, "connect", refuse)
    with pytest.raises(ShortlistUnavailable) as caught:
        ShortlistStore(URL).items(VISITOR)
    for text in (str(caught.value), str(caught.value.__cause__), repr(caught.value)):
        assert "s3cret-pass" not in text and "maya" not in text and "db.example.test" not in text


def test_empty_url_never_connects(monkeypatch):
    monkeypatch.setattr(psycopg2, "connect", lambda *a, **k: pytest.fail("should not connect"))
    store = ShortlistStore("")
    assert not store.configured
    with pytest.raises(ShortlistUnavailable, match="not configured"):
        store.add(VISITOR, "P023")


def test_repr_hides_url():
    assert "s3cret" not in repr(ShortlistStore(URL)) and "example" not in repr(ShortlistStore(URL))


def test_notes_length_checked_before_connecting(monkeypatch):
    monkeypatch.setattr(psycopg2, "connect", lambda *a, **k: pytest.fail("should not connect"))
    with pytest.raises(ValueError):
        ShortlistStore(URL).set_notes(VISITOR, "P023", "x" * 2001)


def test_init_schema_runs_schema_file_and_checks_columns(conn):
    conn.fetchall_result = [(c,) for c in ("id", "visitor_id", "property_id", "notes", "created_at", "updated_at")]
    columns = ShortlistStore(URL).init_schema()
    assert conn.executed[1][0] == SCHEMA_FILE.read_text(encoding="utf-8")
    assert "updated_at" in columns and conn.committed


def test_init_schema_reports_incompatible_existing_table(conn):
    conn.fetchall_result = [("id",), ("visitor_id",)]
    with pytest.raises(ShortlistUnavailable, match="lacks columns"):
        ShortlistStore(URL).init_schema()


def test_schema_is_non_destructive_and_enforces_uniqueness():
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    code = "\n".join(line.split("--")[0] for line in sql.splitlines()).upper()
    assert not re.search(r"\b(DROP|TRUNCATE|DELETE|ALTER)\b", code)
    assert "CREATE TABLE IF NOT EXISTS SHORTLIST_ITEMS" in code
    assert "UNIQUE (VISITOR_ID, PROPERTY_ID)" in code
