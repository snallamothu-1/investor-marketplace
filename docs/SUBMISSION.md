# BrickWise — Investor Marketplace

BrickWise helps real estate investors identify three properties worth a
closer look through explained rankings, financial analysis, and persistent
shortlists.

**Track:** 1 — Investor Marketplace  
**Live application:** https://investor-marketplace-eta.vercel.app/  
**Repository:** https://github.com/snallamothu-1/investor-marketplace  
**Demo access:** No login required.

## Core features

- Separate Fix & Flip and Buy & Rent rankings.
- Filters for city, property type, list price, repairs, and return.
- Financial breakdowns with visible formulas and assumptions.
- Downside scenarios and property-specific verification guidance.
- Saved properties, notes, and side-by-side comparison.
- Mobile-friendly interface with illustrative property photos.

## Technology

Python, Flask, HTML/CSS, Neon Postgres, Vercel, and pytest.

The application uses the original 30 synthetic listings. Shortlists and
notes are stored in Neon Postgres and associated with an anonymous browser
identity.

**Hosting:** Vercel Hobby and Neon Postgres Free.

## Verification

- Saved properties and notes survived refresh and production redeployment.
- Stored records were inspected directly in Neon.
- The live application was tested on a phone.
- Claude’s latest reported test run: 235 passed, 1 optional test skipped.
- GitHub Actions: the Tests workflow passed on commit `f7ca4f5`
  ([run 49392593005](https://github.com/snallamothu-1/investor-marketplace/actions/runs/49392593005));
  every step, including "Run tests", succeeded. Its pytest counts are in the run log, which requires
  signing in to GitHub, and were not checked here.

## Documentation

- [Project README](../README.md)
- [AI log](AI_LOG.md)
- [Decision log](DECISION_LOG.md)
- [Persistence design and verification](PERSISTENCE.md)
- [AI interaction records and coverage](ai-history/README.md)

## Development timeline

- **Started:** December 13, 2026, at 9:30 PM CST.
- **Initial implementation completed:** December 14, 2026, at 1:00 PM CST.
- **Focused effort reported:** Approximately 7 hours before final
  submission preparation.