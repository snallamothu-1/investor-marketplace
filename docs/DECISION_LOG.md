# Decision Log — BrickWise

**Track:** 1 — Investor Marketplace
**Live app:** https://investor-marketplace-eta.vercel.app/

## The user and the problem
Maya flips some houses and rents others. She receives about 40 listings weekly and has ten minutes
to identify three worth investigating. Success means she can quickly find candidates, understand
their ranking and downside, and save them for follow-up.

## Five decisions I made
1. **Separate, explained rankings**
   **Options:** One blended score or rankings by strategy.
   **Decision:** Rank flips by estimated return on cost and rentals by annual net yield. A good flip
   can be a poor rental. Each recommendation explains its position, with deterministic
   tie-breakers rather than an opaque score.
2. **Visible formulas and time periods**
   **Options:** Results alone or traceable calculations.
   **Decision:** Show assumptions, financial breakdowns, and stress scenarios. Flip returns cover
   six months and are not annualized; rental yields are annual. This helps Maya interpret each
   percentage correctly.
3. **Keep listings visible and explain exclusions**
   **Options:** Remove questionable listings, ignore concerns, or label them.
   **Decision:** Preserve all 30 supplied listings. Pending listings and those with invalid required
   inputs are excluded from recommendations. Losing or break-even results are excluded for the
   selected strategy; a losing flip can still qualify as a rental. Suspicious rent estimates and
   stress-test losses receive warnings.
4. **Flask, Neon Postgres, and Vercel**
   **Options:** A larger frontend/backend stack or server-rendered Python; local or hosted storage.
   **Decision:** Use Flask and HTML/CSS, pytest for verification, Neon for durable storage, and
   Vercel for deployment. Listings remain in the original JSON file; saved properties and notes
   live in Postgres.
5. **Anonymous, visitor-specific shortlists**
   **Options:** Accounts, a shared shortlist, or anonymous browser identities.
   **Decision:** Avoid a login wall while separating visitors' records. A signed, HTTP-only cookie
   identifies the visitor whose records are retrieved from Neon. Clearing cookies or switching
   browsers starts a separate identity. Cross-device recovery is outside this version's scope.

## Assumptions
Calculations assume all-cash purchases and exclude income tax. Flip costs include 2% acquisition,
six months at $1,000 monthly holding costs, and 6% selling costs. Rental calculations allow 5%
vacancy and operating expenses of 35% of collected rent.

These are screening defaults, not verified local costs. Resale, repair, and rent estimates require
independent checks. Stress scenarios illustrate uncertainty; they do not eliminate it. Photos are
licensed illustrations, not photographs of the listed properties.

## What I cut
Accounts, financing, editable assumptions, saved searches, live listing feeds, an admin interface,
and AI-generated deal summaries. I prioritized the complete shortlist workflow and traceable
calculations.

## What broke
Review caught inaccurate AI-reported risk and image-license counts, plus rounding and
negative-currency formatting issues. These were corrected. Deployment preparation required moving
static assets into `public/`.

The production deployment succeeded. I subsequently verified that a saved property and note
survived redeployment.

## Hosting and cost
BrickWise uses Vercel Hobby and Neon Postgres Free, with no paid hosting or database plan enabled.
Higher usage may require upgrades. AI-tool subscriptions are separate.

The app has not been load-tested for 1,000 users. Database connections, query latency, and hosting
quotas would need measurement before claiming support at that scale.

## If I had one more week
1. Add editable assumptions and financing scenarios.
2. Add validated listing imports for weekly updates.
3. Add optional sign-in or recovery for cross-device shortlists.
