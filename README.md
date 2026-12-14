# BrickWise – Investor Marketplace

For a real estate investor with ten minutes: BrickWise ranks the week's listings for **Fix & Flip**
and **Buy & Rent**, explains every number, and keeps a shortlist with notes.

**Live URL:** https://investor-marketplace-eta.vercel.app/
**Track:** 1 – Investor Marketplace
**Repository:** https://github.com/snallamothu-1/investor-marketplace
**Video walkthrough:** _[add the video URL]_

[![Tests](https://github.com/snallamothu-1/investor-marketplace/actions/workflows/tests.yml/badge.svg)](https://github.com/snallamothu-1/investor-marketplace/actions/workflows/tests.yml)
The badge shows the automated test run (GitHub Actions) for the latest commit. It is not the
deployment status: the live app is deployed separately by Vercel.

## The problem
Maya receives about 40 listings a week and has ten minutes between meetings to choose the three
worth a closer look. In a spreadsheet the good deals get buried, and a renovate-and-resell deal is
judged differently from a buy-and-hold rental. She needs a short list she can trust, with the
reasoning visible, on her laptop or her phone.

The seed dataset has 30 synthetic listings (`data/properties.json`, used unchanged). The "40 a
week" in the brief describes Maya's inbox; the app works with however many listings the file holds.

## What I built
1. **Open the homepage.** The top 3 for the selected strategy (Fix & Flip by default) appear first,
   each with its return, profit or NOI, a "why it ranks here" sentence and its main risk.
2. **Switch strategy** in the navigation bar. Flip and rental rankings are separate.
3. **Narrow down** with filters (city, property type, max price, max repairs, minimum return).
   The top 3 are recalculated from the filtered listings. All 30 listings stay visible below,
   including Pending ones, which are marked and never recommended.
4. **Open a listing** for the full breakdown: both strategies (selected one first), every line of
   the calculation, the assumptions, the formulas, what-if scenarios, risk flags and a
   verify-before-you-offer checklist.
5. **Save it** with the bookmark button. The **Shortlist** page (count in the navbar) holds notes,
   remove buttons and a side-by-side **comparison** of up to 3 saved listings.

## Key decisions
Full reasoning: [docs/DECISION_LOG.md](docs/DECISION_LOG.md). The top three:
- **Two separate rankings, no blended score.** A great flip can be a poor rental. Each ranking is
  sorted by one stated measure with stated tie-breakers, and each card says why it ranks there.
- **Bad or risky data is shown, not hidden.** Pending, money-losing and invalid listings stay
  browsable but are excluded from recommendations; suspicious figures are flagged in plain words.
- **Anonymous shortlist, no login.** A signed cookie identifies the browser; rows live in Neon
  Postgres. Fast to use, at the cost of the list being tied to one browser.

## Architecture
| Part | Choice | Why |
|---|---|---|
| Language and web | Python 3.13, Flask, Jinja templates, plain CSS | Small, readable, no build step |
| Financial logic | `app/scoring.py`, pure Python, no Flask | Testable on its own; pages only display its results |
| Database | Neon PostgreSQL (psycopg2) | Real persistence across refreshes and redeploys |
| Hosting | Vercel (Python runtime, `wsgi.py` entrypoint) | Git-based deploys, HTTPS, CDN for photos and CSS |
| Tests | pytest | 235 tests, run without a database |

```
browser ──HTTPS──> Vercel CDN ── /static/* (CSS, photos from public/static/)
                        └──────> Flask function (wsgi.py) ── reads data/properties.json
                                        └── shortlist reads/writes ──> Neon Postgres
```

Hosting plans: **Vercel Hobby** and **Neon Postgres Free**, with no paid hosting or database plan
enabled, so hosting costs $0 a month at this scale. Higher usage may require upgrades. The app has
not been load-tested.

## Running locally
Requires Python 3.13 and a PostgreSQL database (the project uses [Neon](https://neon.tech)).

```bash
git clone https://github.com/snallamothu-1/investor-marketplace.git
cd investor-marketplace
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # then edit .env and fill in the two variables below
flask --app run init-db     # creates the shortlist table (once per database; safe to repeat)
python run.py               # open http://127.0.0.1:5001
```

### Environment variables
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string for the shortlist |
| `SECRET_KEY` | Signs the session cookie. **Required.** Keep it the same across restarts and redeployments |
| `SESSION_COOKIE_SECURE` | Optional. `1` forces HTTPS-only cookies outside Vercel |

Generate a key with `python -c "import secrets; print(secrets.token_hex(32))"`. Never commit `.env`
(it is in `.gitignore`); `.env.example` holds placeholders only.

### Database initialization
`flask --app run init-db` applies `db/schema.sql`: one table, `shortlist_items` (visitor ID,
property ID, notes, created/updated times, unique per visitor and property). It only creates what
is missing and never drops, truncates or rewrites data. Neither page requests nor deployments run
it. Port 5001 is used locally because macOS reserves 5000 for AirPlay (`PORT=8000 python run.py`
to change it).

## Tests
```bash
python -m pytest                                                     # 235 tests, no database needed
RUN_NEON_TESTS=1 python -m pytest tests/test_neon_integration.py -v  # optional real-database check
```
| File | Covers |
|---|---|
| `test_scoring.py` (81) | Every formula against hand-worked examples, stress tests, break-even, ranking order and tie-breakers, exclusions, risk flags and their counts, custom assumptions in explanations |
| `test_shortlist.py` (48) | Save, duplicate save, remove, notes (escaping, length limit), invalid IDs, visitor isolation, forged cookies, CSRF, open redirects, database outages, comparison |
| `test_frontend.py` (52) | Pages show the engine's numbers, strategy order, filters kept across pages, photo licensing and credits, key wording |
| `test_listing_filters.py` (20) | Filter parsing, bad input warnings, filtering |
| `test_db.py` (11) | SQL is parameterized, transactions commit or roll back, connections close, error text hides the connection string |
| `test_deployment.py` (11) | Vercel entrypoint, debug off, static files in `public/`, secure cookies, no database contact while browsing |
| others (12) | Data loading, number formatting, basic routes |

GitHub Actions runs the same suite on every push and pull request
(`.github/workflows/tests.yml`: Ubuntu, Python 3.13). It uses test-only settings and no secrets, and
the real Neon check stays skipped there.

The normal suite uses an in-memory fake store and never touches the real database. The optional
Neon check uses fresh random visitor IDs and deletes only the rows it created.

## Formulas and assumptions
All assumptions are defined once in `app/scoring.py` and shown on every property page.

**Fix & Flip** (6-month project, return **not annualized**)
| Item | Formula / assumption |
|---|---|
| Acquisition costs | 2% of purchase price |
| Holding costs | 6 months × $1,000 (taxes, insurance, utilities; cash purchase, no loan) |
| Total project cost | price + acquisition costs + repairs + holding costs |
| Selling costs | 6% of ARV (after-repair value) |
| Net profit | ARV − selling costs − total project cost |
| Return on cost | net profit ÷ total project cost (cash invested before sale) |
| Break-even resale price | total project cost ÷ (1 − 6%) |
| Stress tests | repairs +20%; ARV −10%; both together |

Example, 1238 Ash Dr (P023): $134,000 + $2,680 + $16,000 + $6,000 = $158,680 cost. Selling costs
6% × $256,000 = $15,360. Profit $256,000 − $15,360 − $158,680 = **$81,960**; return
$81,960 ÷ $158,680 = **51.7%**.

**Buy & Rent** (annual)
| Item | Formula / assumption |
|---|---|
| Gross rent | monthly rent × 12 |
| Vacancy | 5% of gross rent |
| Operating expenses | 35% of rent collected (taxes, insurance, repairs, management) |
| NOI (net operating income) | rent collected − operating expenses |
| Gross yield | gross rent ÷ price |
| Total investment | price + 2% acquisition costs + repairs |
| Net yield | NOI ÷ total investment |
| Sensitivity | NOI and net yield if rent is 10% lower |

Example, 754 Mesquite Dr (P021): $3,840 × 12 = $46,080; minus 5% vacancy = $43,776 collected;
minus 35% expenses = **$28,454 NOI**. Total investment $189,000 + $3,780 + $27,000 = $219,780;
net yield **12.9%**.

The two returns cover different periods on purpose: a flip is a one-time 6-month project, a rental
earns every year. Pages label them "6-month, not annualized" and "annual" so they are never compared
as if they were the same thing.

## Ranking rules
- **Fix & Flip:** highest return on cost; ties broken by profit in the combined stress test, then
  net profit, then listing ID.
- **Buy & Rent:** highest net yield; ties broken by NOI, then listing ID.
- **Excluded from recommendations** (still browsable, with the reason shown): Pending listings,
  listings with missing or invalid numbers, and listings that lose money or only break even
  (within $0.50) for that strategy.
- **Flagged but still ranked** (verify before acting): flips that lose money under the combined
  stress test, and rents above 2% of price per month or above $2.00 per square foot.
- Current data: 20 of 30 listings qualify for Fix & Flip, 25 of 30 for Buy & Rent. 24 risk flags
  on 23 listings.

## Deployment (Vercel)
| File | Role |
|---|---|
| `wsgi.py` | Entrypoint: exports `app = create_app()`; never calls `app.run()`, so debug is off |
| `.python-version` | Selects Python 3.13 |
| `requirements.txt` | Dependencies Vercel installs |
| `public/static/` | CSS and photos, served by Vercel's CDN at `/static/...` (same URLs as local Flask) |
| `app/templates/`, `data/` | Bundled with the Python function |
| `.vercelignore` | Keeps `.env`, `venv/` and tests out of the upload |

1. Import the GitHub repository in Vercel. Flask is detected from `requirements.txt`; no build
   command or output directory is needed.
2. In **Settings → Environment Variables** set `DATABASE_URL` and `SECRET_KEY` for Production
   (and Preview if used). Set the key once and never change it.
3. Deploy. The schema is not created during builds; for a brand-new database run
   `flask --app run init-db` once from your machine with that database's `DATABASE_URL`.

Session cookies are `Secure` and `HttpOnly` on Vercel; locally (plain HTTP) they are not `Secure`.
If `SECRET_KEY` is missing, the app refuses to start.

## Anonymous shortlist: what to expect
There are no accounts. The first save creates a random visitor ID, stored in a signed, HTTP-only
cookie that lasts one year. The shortlist survives refreshes, browser restarts and redeploys in
the same browser. Clearing cookies, a private window, another browser or another device starts a
new, empty list, and the old one cannot be recovered. Details: [docs/PERSISTENCE.md](docs/PERSISTENCE.md).

Checked on the live site by me: a saved property and its note survived a Vercel redeploy; saving
works from my phone; and the saved records are visible directly in the Neon database.

## AI usage
- **ChatGPT:** understanding the brief, prompts, explanations, reviewing calculations and reports,
  deployment guidance, live-site checks.
- **Claude Code:** implementation, tests, debugging, deployment configuration, documentation.
- **Muse:** early planning and a post-deployment review of the live app; no Muse-generated code is
  in the project.

AI log: [docs/AI_LOG.md](docs/AI_LOG.md). Interaction history: [docs/ai-history/](docs/ai-history/).
The Claude Code transcript is exported from its session log; the ChatGPT and Muse records are
summaries in docs/ai-history/; complete original ChatGPT and Muse transcripts are not included.

## Known limitations
- **Estimates in, estimates out.** ARV, repair and rent figures come from the listing; the app
  flags suspicious values but cannot verify them. Assumptions (6 months, 35% expenses, etc.) are
  fixed, not editable in the UI.
- **No financing.** Returns assume an all-cash purchase; no loan, interest or cash-on-cash return.
- **Shortlist is tied to one browser.** No login, no recovery, no sharing between devices.
- **Listings come from a file** bundled with the app; there is no admin screen or import.
- **Each page with a saved shortlist opens a new database connection** (no pooling), adding
  latency; a sleeping Neon database can take a few seconds to wake.
- **Photos are illustrative**, licensed stock photos of similar homes, not the listed properties
  (credits: [docs/IMAGE_CREDITS.md](docs/IMAGE_CREDITS.md)).
- Notes longer than 2,000 characters are rejected rather than shortened.

## Project layout
```
app/            Flask app: scoring.py (all financial maths), routes.py, shortlist.py, db.py, templates/
data/           properties.json (original dataset, unchanged), image_credits.json (photo licenses)
public/static/  CSS and photos (served at /static/...)
db/schema.sql   database schema (version-controlled)
docs/           decision log, AI log, AI history, persistence notes, image credits
scripts/        export_claude_history.py (makes the redacted Claude Code transcript)
tests/          pytest suite
run.py          local development server (debug on)
wsgi.py         production entrypoint for Vercel (debug off)
```
