# AI Log — BrickWise

**Track:** 1 — Investor Marketplace
**Live app:** https://investor-marketplace-eta.vercel.app/

## Tools I used
- **Muse:** Early planning and post-deployment review of the live application. No Muse-generated
  implementation was used in the submitted project.
- **ChatGPT:** Understanding the brief, developing prompts, explaining concepts, reviewing
  calculations and reports, deployment guidance, and live-site checks.
- **Claude Code in VS Code:** Implementation, automated tests, debugging, deployment configuration,
  and documentation.

Exact model versions were not recorded.

## Three prompts that mattered
1. **Focus on Maya's decision.** With AI assistance, I scoped the product around choosing a
   strategy, narrowing listings, reviewing an explained Top 3, and saving candidates with notes and
   comparison. This kept the work focused on Maya's ten-minute task.
2. **Make recommendations explainable.** With ChatGPT's help, I prepared prompts covering separate
   flip and rental calculations, visible assumptions, ranking tie-breakers, exclusions, and stress
   scenarios. Claude implemented the calculation engine independently of Flask so its logic could
   be tested directly.
3. **Verify persistence and the deployed experience.** I asked Claude to implement database-backed
   shortlists with signed cookies, CSRF protection, and clear database errors. After deployment, I
   used ChatGPT and Muse to review the live application and followed up with my own persistence
   and mobile checks.

## Where the AI was wrong
Claude reported 34 risk flags across 25 listings. ChatGPT identified a discrepancy, and Claude
verified the correct count: 24 flags across 23 listings. The count is now computed and covered by
tests.

An image-license summary also incorrectly counted 26 CC BY-SA photos instead of 25. Review caught
the mismatch, and Claude corrected the documentation.

During its live review, Muse inferred that shortlists were stored only in the browser. I inspected
the records in Neon and confirmed that a saved property and note survived redeployment. The
database stores the records; the cookie identifies their owner. Muse's feedback nevertheless
highlighted confusing wording and useful usability improvements.

## How I verified the work
**My checks:** I ran test suites during development, including runs with 10, 87, and 163 passing
tests. I reviewed the interface, tested saving on my phone, and inspected Neon records. I saved
754 Mesquite Dr with "ask contractor for bid", redeployed, and confirmed both remained.

**ChatGPT's checks:** It checked worked financial examples, including $81,960 profit and a 51.7%
six-month return for the top flip. It also checked the live analysis page and confirmed that a
property and note survived refresh in its browser.

**AI-reported checks:** Claude reported 235 passing tests and one optional test skipped, plus
separate database, restart-persistence, mobile-layout, and cookie checks. Muse reported testing
filters, calculations, saving, notes, and comparison. I distinguish these reports from checks I
personally performed.

## What I did without AI
I chose Track 1, evaluated the interface, requested larger property photos, and manually tested
the product. Following AI guidance, I configured Neon and Vercel, entered credentials privately,
and deployed.

I learned to treat confident AI reports as claims to verify. Financial calculations, security
claims, and deployment results need evidence beyond the generating model's own assessment.

## Full history
- **Claude Code:** [Conversation transcript](ai-history/claude-code-transcript.md), exported from
  the session log.
- **ChatGPT:** [Edited, partial summary](ai-history/chatgpt-summary.md). The original conversation
  (share link, export or screenshots) is still to be added.
- **Muse:** Planning output and the live-app review are reproduced in part in the ChatGPT
  conversation. The original Muse history is still to be added, or its absence explained.

