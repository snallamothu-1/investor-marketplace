"""Shortlist storage in PostgreSQL (Neon).

Every operation:
  * opens its own connection with a connect timeout,
  * runs inside one transaction with a statement timeout,
  * commits only if everything succeeded (otherwise rolls back),
  * always closes the connection.

All SQL uses parameters (%s placeholders), never string formatting, so
values typed by visitors can't change the query.

Errors are re-raised as ShortlistUnavailable with a message that never
contains the connection string or password.
"""

from contextlib import contextmanager
from pathlib import Path

import psycopg2

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"
MAX_NOTE_LENGTH = 2000
EXPECTED_COLUMNS = {"id", "visitor_id", "property_id", "notes", "created_at", "updated_at"}


class ShortlistUnavailable(Exception):
    """The database could not be reached or the operation failed. Safe to show."""


class ShortlistStore:
    def __init__(self, database_url, connect_timeout=10, statement_timeout_ms=5000):
        self._url = (database_url or "").strip()
        self.connect_timeout = connect_timeout
        self.statement_timeout_ms = statement_timeout_ms

    @property
    def configured(self):
        return bool(self._url)

    def __repr__(self):  # never reveal the URL in logs or tracebacks
        return f"ShortlistStore(configured={self.configured})"

    # ------------------------------------------------------------------
    @contextmanager
    def _transaction(self):
        """Yield a cursor inside one transaction; commit, roll back and close as needed."""
        if not self.configured:
            raise ShortlistUnavailable("The shortlist database is not configured (DATABASE_URL is empty).")
        conn = None
        try:
            conn = psycopg2.connect(self._url, connect_timeout=self.connect_timeout)
            with conn:  # commits on success, rolls back on any exception
                with conn.cursor() as cur:
                    # SET LOCAL lasts only for this transaction (works with Neon's pooler).
                    cur.execute("SELECT set_config('statement_timeout', %s, true)",
                                (f"{int(self.statement_timeout_ms)}ms",))
                    yield cur
        except psycopg2.OperationalError as error:
            raise ShortlistUnavailable(
                "The shortlist database could not be reached or timed out.") from _scrub(error)
        except psycopg2.Error as error:
            raise ShortlistUnavailable(
                f"The shortlist database rejected the request ({type(error).__name__}).") from _scrub(error)
        finally:
            if conn is not None:
                conn.close()

    # ------------------------------------------------------------------
    def items(self, visitor_id):
        """This visitor's saved listings, newest first."""
        with self._transaction() as cur:
            cur.execute(
                "SELECT property_id, notes, created_at, updated_at FROM shortlist_items "
                "WHERE visitor_id = %s ORDER BY created_at DESC, property_id",
                (visitor_id,))
            return [{"property_id": r[0], "notes": r[1], "created_at": r[2], "updated_at": r[3]}
                    for r in cur.fetchall()]

    def add(self, visitor_id, property_id):
        """Save a listing. True if newly saved, False if it was already saved."""
        with self._transaction() as cur:
            cur.execute(
                "INSERT INTO shortlist_items (visitor_id, property_id) VALUES (%s, %s) "
                "ON CONFLICT (visitor_id, property_id) DO NOTHING RETURNING id",
                (visitor_id, property_id))
            return cur.fetchone() is not None

    def remove(self, visitor_id, property_id):
        """Remove a listing. True if a row was deleted."""
        with self._transaction() as cur:
            cur.execute(
                "DELETE FROM shortlist_items WHERE visitor_id = %s AND property_id = %s RETURNING id",
                (visitor_id, property_id))
            return cur.fetchone() is not None

    def set_notes(self, visitor_id, property_id, notes):
        """Replace the notes on a saved listing. True if the listing was in the shortlist."""
        if len(notes) > MAX_NOTE_LENGTH:
            raise ValueError(f"Notes can be at most {MAX_NOTE_LENGTH} characters.")
        with self._transaction() as cur:
            cur.execute(
                "UPDATE shortlist_items SET notes = %s, updated_at = now() "
                "WHERE visitor_id = %s AND property_id = %s RETURNING id",
                (notes, visitor_id, property_id))
            return cur.fetchone() is not None

    # ------------------------------------------------------------------
    def init_schema(self, schema_file=SCHEMA_FILE):
        """Create missing tables (never drops or resets). Returns the table's column names."""
        sql = Path(schema_file).read_text(encoding="utf-8")
        with self._transaction() as cur:
            cur.execute(sql)
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'shortlist_items'")
            columns = {row[0] for row in cur.fetchall()}
        missing = EXPECTED_COLUMNS - columns
        if missing:
            raise ShortlistUnavailable(
                "A shortlist_items table already exists but lacks columns: " + ", ".join(sorted(missing)))
        return columns


def _scrub(error):
    """Keep the error type for debugging but drop its text, which may include host details."""
    return type(error)("details hidden")
