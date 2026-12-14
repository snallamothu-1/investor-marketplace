# Muse Conversation Summary — BrickWise

This is a summary of selected Muse interactions, not a verbatim transcript.
Muse supported planning and review. No Muse-generated code was used in
the shipped application, which was implemented with Claude Code.

## Choosing the track and stack

I shared the internship build challenge with Muse. It compared the tracks
and recommended Track 1: Investor Marketplace.

Muse initially suggested Next.js and TypeScript. After I expressed concerns
about using an unfamiliar stack, it recommended Flask, SQL, Neon Postgres,
and Vercel.

Muse reported building a prototype with 12 passing tests and offering it
as a ZIP. None of its code was used in the shipped application.

## Reviewing the deployed application

I shared:
https://investor-marketplace-eta.vercel.app/

Muse reported checking the Top 3, strategy switching, filters, financial
calculations, shortlist, notes, and comparison.

It identified possible usability issues, including unclear price-filter
wording, source statuses that conflicted with days listed, invalid filter
handling, and note deletion when removing a saved property. It did not
verify mobile layout during that review.

Muse incorrectly inferred that persistence was browser-only. The application
stores shortlist records in Neon Postgres; a signed cookie identifies the
visitor. I verified saved records in Neon and confirmed that a property
and note survived redeployment.

## Submission documentation

Muse drafted an AI log, decision log, video script, submission message,
and checklist. These drafts were reviewed and revised before inclusion
in the repository. The video had not yet been recorded when this summary
was prepared.

## Repository review and CI

I shared:
https://github.com/snallamothu-1/investor-marketplace

Muse reported reviewing the repository and identified missing submission
items: the video, complete AI interaction records, and public automated
test results.

Muse supplied a GitHub Actions workflow using Python 3.13 and pytest.
Its subsequent report stated that commit c35b756 added CI and that the
workflow passed. These details should be checked against GitHub before
being described as independently verified.

**Checked against GitHub (14 December 2026):** commit `c35b756` ("Add GitHub
Actions workflow for automated tests") is on `main`, and the "Tests" workflow
run for that commit,
[run 49390252665](https://github.com/snallamothu-1/investor-marketplace/actions/runs/49390252665),
completed successfully. The workflow file committed in `c35b756` was written
by Claude Code from my requirements (see the
[Claude Code transcript](claude-code-transcript.md)).

## My contribution

I made product and design choices, worked with Claude Code on implementation,
configured deployment, and manually verified persistence and mobile saving.
Muse contributed planning, comparison of options, submission drafts, and
review findings.

## Related records

- [ChatGPT conversation summary](chatgpt-summary.md)
- [Claude Code transcript](claude-code-transcript.md)
- [AI log](../AI_LOG.md)
