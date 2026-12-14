# Shortlist persistence

## Data model
One table, defined in `db/schema.sql`:

| Column | Meaning |
|---|---|
| `visitor_id` | Random anonymous UUID from the visitor's signed session cookie |
| `property_id` | Listing ID from `data/properties.json` (checked against the dataset before saving) |
| `notes` | Visitor's notes, up to 2,000 characters |
| `created_at`, `updated_at` | When the listing was saved and when its notes last changed |

`UNIQUE (visitor_id, property_id)` makes duplicate saves impossible; the app uses
`INSERT ... ON CONFLICT DO NOTHING` and reports "already in your shortlist".

## How the app talks to the database (`app/db.py`)
- One short connection per operation, with a 10-second connect timeout and a 5-second statement
  timeout; the connection is always closed afterwards.
- Each operation is one transaction: committed only if it fully succeeds, otherwise rolled back.
  Success messages are shown only after the commit.
- All SQL is parameterized.
- Every query filters by the visitor's own ID, so visitors can only read or change their own rows.
- If the database is unreachable, browsing still works, shortlist actions show a clear error,
  and the shortlist page returns HTTP 503. Nothing is ever kept in temporary memory instead.
- Database error details (which can include host or user names) are not shown to visitors.

## Visitor identity
The visitor ID is created on the first save and stored in Flask's session cookie, which is signed
with `SECRET_KEY` (it cannot be forged or edited), HTTP-only, `SameSite=Lax`, `Secure` on Vercel,
and lasts 365 days. Every form that changes data carries a CSRF token from the same session.

Consequences:
- Same browser, cookie kept, same `SECRET_KEY`: the shortlist is always there.
- Cookies cleared, another browser or device, or `SECRET_KEY` changed: a new, empty shortlist.
  The old rows remain in the database but can no longer be reached by anyone.

**Deployment:** set the same `SECRET_KEY` in Vercel's environment variables for every deployment
and never rotate it casually.

## Checks performed (14 Dec 2026, against the Neon database)
| Check | Result |
|---|---|
| `flask --app run init-db` on an empty database | Created `shortlist_items` with all 6 columns |
| Running `init-db` a second time | No error, no change (idempotent) |
| Integration test (`tests/test_neon_integration.py`): save, duplicate save, notes, close connection, reopen with a new connection, read back | Passed: record and notes present after reconnect; duplicate rejected; a second test visitor saw nothing and could not remove the row |
| Integration test cleanup | Deleted only its own test visitors' rows; table back to 0 rows |
| Flask restart: saved a listing and a note through the web forms, stopped Flask, started it again, reloaded the shortlist with the same cookie | Listing and note still present; a request without the cookie saw an empty shortlist |
| Cleanup after the restart and screenshot checks | Test rows removed through the app's Remove button; table back to 0 rows |

## Checks on the live deployment
| Check | Who | Result |
|---|---|---|
| Saved a property and a note on https://investor-marketplace-eta.vercel.app/, then refreshed | ChatGPT, in its own browser session | Both still present |
| Saved 754 Mesquite Dr with the note "ask contractor for bid", redeployed on Vercel, reopened the Shortlist in the same browser | Me | Property and note both still present |
| Opened the live app on my phone and saved a property | Me | Saved successfully |
| Inspected the `shortlist_items` table in the Neon SQL Editor (read-only query) | Me | Saved shortlist records are present in Postgres |
| Read-only requests to the live site (no saves) | Claude Code, 14 Dec 2026 | Pages, CSS and photos returned 200; session cookie `Secure; HttpOnly; SameSite=Lax`; HTTPS enforced (HSTS) |

Earlier, before the app used the database, Claude Code ran a separate connection test against Neon
(`SELECT 1` with a 10-second timeout): it succeeded, and the connection used SSL.
