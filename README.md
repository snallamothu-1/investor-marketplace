# BrickWise – Investor Marketplace

BrickWise helps a real estate investor pick the three most promising deals from a weekly list of
listings, for two strategies: **Fix & Flip** (6-month return on cash invested, not annualized) and
**Buy & Rent** (annual net rental yield on total cost). Every number is traceable to a stated
formula and assumption, and each recommendation explains why it was chosen and what to verify.

Track 1 of the intern build challenge. Listings are synthetic (`data/properties.json`, unchanged);
photos are illustrative (see `docs/IMAGE_CREDITS.md`).

## Features
- Top 3 recommendations per strategy, with risk warnings and plain-English explanations
- Filters: city, property type, max price, max repairs, minimum return
- Property analysis page: full financial breakdown, what-if scenarios, verification checklist
- Shortlist saved in PostgreSQL: save/remove, notes, side-by-side comparison of up to 3

## Run it locally
Requires Python 3.13 and a PostgreSQL database (the project uses [Neon](https://neon.tech)).

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # then edit .env: set DATABASE_URL and SECRET_KEY
flask --app run init-db     # creates the shortlist table (run once; safe to repeat)
python run.py               # open http://127.0.0.1:5001
```

`init-db` applies `db/schema.sql`. It only creates what is missing: it never drops, truncates or
rewrites tables or rows, and the app never changes the schema while serving pages.

Port 5001 is used because macOS reserves 5000 for AirPlay. Use `PORT=8000 python run.py` to change it.

## Tests
```bash
python -m pytest                                    # all unit and page tests (no database needed)
RUN_NEON_TESTS=1 python -m pytest tests/test_neon_integration.py -v   # real database check
```
The normal suite uses an in-test fake store and never touches the real database. The Neon check
uses fresh random visitor IDs and deletes only the rows it created.

## Configuration
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string for the shortlist |
| `SECRET_KEY` | Signs the session cookie. **Required.** Must stay the same across restarts and redeployments |
| `SESSION_COOKIE_SECURE` | Optional. `1` forces HTTPS-only cookies outside Vercel |

On a host such as Vercel, set both in the project's environment variables. Use a long random
`SECRET_KEY` and do not change it: changing it invalidates every visitor's cookie, so every
existing shortlist becomes unreachable (the rows stay in the database but no one can open them).

## Deploy to Vercel
BrickWise follows Vercel's [Flask guide](https://vercel.com/docs/frameworks/backend/flask):

| File | Role on Vercel |
|---|---|
| `wsgi.py` | Entrypoint: Vercel finds the Flask instance `app = create_app()` here. It never calls `app.run()`, so debug mode is off |
| `.python-version` | Selects Python 3.13 |
| `requirements.txt` | Dependencies Vercel installs |
| `public/static/` | CSS and photos, served by Vercel's CDN at `/static/...` (the same URLs Flask uses locally) |
| `app/templates/`, `data/` | Bundled with the Python function (templates, listings, photo credits) |
| `.vercelignore` | Keeps `.env`, `venv/` and tests out of the upload |

Steps:
1. Import the GitHub repository in Vercel (**Add New → Project**). Vercel detects Flask from
   `requirements.txt`; no build command or output directory is needed.
2. Under **Settings → Environment Variables** add, for Production (and Preview if used):
   - `DATABASE_URL`: the Neon connection string (the same database used locally)
   - `SECRET_KEY`: a long random value, e.g. from `python -c "import secrets; print(secrets.token_hex(32))"`.
     Set it once and never change it (see Configuration below).
3. Deploy. Do **not** run `init-db` as a build step: the Neon table already exists, and
   neither the build nor any page request creates or changes tables. For a brand-new database,
   run `flask --app run init-db` once from your machine with that database's `DATABASE_URL`.

Session cookies are marked `Secure` (HTTPS only) on Vercel deployments. Locally, `python run.py`
and `vercel dev` use plain HTTP, so cookies are not marked Secure there; set
`SESSION_COOKIE_SECURE=1` to force it. If `SECRET_KEY` is missing, the app refuses to start rather
than running with an insecure key.

## Anonymous shortlist: what to expect
There are no accounts. The first time a visitor saves a property, BrickWise creates a random
visitor ID and stores it in a signed, HTTP-only cookie that lasts one year. The shortlist belongs to
that cookie:
- It survives page refreshes, browser restarts and app restarts, in the same browser.
- Clearing cookies, using a private window, another browser or another device starts a new, empty
  shortlist. The old list cannot be recovered, because nothing else identifies the visitor.

More detail, and the persistence checks performed, are in `docs/PERSISTENCE.md`.

## Project layout
```
app/            Flask app: scoring.py (all financial maths), routes.py, shortlist.py, db.py, templates/
data/           properties.json (original dataset, unchanged), image_credits.json (photo licenses)
public/static/  CSS and photos (served at /static/...)
db/schema.sql   database schema (version-controlled)
docs/           image credits, persistence notes
tests/          pytest suite
run.py          local development server (debug on)
wsgi.py         production entrypoint for Vercel (debug off)
```
