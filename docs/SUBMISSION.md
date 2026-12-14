# Submission checklist (Track 1 – Investor Marketplace)

Based on `templates/SUBMISSION.md` from the challenge repository. Items in _[brackets]_ are still
open. Personal contact details go only in the submission email, not in this repository.

## Checklist
- [ ] Name, email: _[in the email only]_
- [ ] Résumé: attached to the submission email
- [x] Track: 1 – Investor Marketplace
- [x] Deployed URL: https://investor-marketplace-eta.vercel.app/
- [x] Demo login: not needed (no login)
- [ ] Repo URL: https://github.com/snallamothu-1/investor-marketplace _[confirm it is public or
      shared with the reviewers, and that these documents are committed and pushed]_
- [ ] Video walkthrough URL, 3–5 minutes: _[not recorded yet]_
- [ ] AI interaction history for every tool:
  - [x] Claude Code: `docs/ai-history/claude-code-transcript.md`, exported from the session log
        _[refresh after the last message, then commit]_
  - [ ] ChatGPT: `docs/ai-history/chatgpt-summary.md` is an **edited, partial summary**.
        _[Add the original conversation: share link, export or screenshots.]_
  - [ ] Muse (early planning and post-deployment review): parts are reproduced in the ChatGPT
        conversation. _[Add the original Muse history, or state why it is unavailable.]_
- [x] AI log: `docs/AI_LOG.md`
- [x] Decision log: `docs/DECISION_LOG.md`
- [ ] Start and end of the 24 hours, with timezone: started December 13, 2026, 9:30 PM CST; end
      _[pending, submission preparation is ongoing]_
- [ ] Hours actually worked: about 7 focused hours so far _[final total pending]_

**Timing**
- Start: December 13, 2026, 9:30 PM CST.
- Implementation finished: December 14, 2026, 1:00 PM CST (as I reported it).
- Submission preparation: ongoing; final end time pending.
- Focused hours: about 7 so far; final total pending.

## The floor
| Requirement | Status |
|---|---|
| Deployed URL works | ✅ Live pages, CSS and photos load (read-only check by Claude, 14 Dec 2026) |
| Core flow end to end | ✅ Rank → open listing → save → shortlist → compare |
| Survives refresh | ✅ ChatGPT saved a property and note in its own browser session; both survived a refresh |
| Survives redeploy | ✅ Confirmed by me: 754 Mesquite Dr and the note "ask contractor for bid" were still there after a Vercel redeploy |
| Stored in the database | ✅ Confirmed by me: I inspected the saved records directly in Neon |
| Usable mobile layout | ✅ Confirmed by me: I used the live app on my phone and saved a property. Claude also measured the layout locally at 375px |
| Tests for core logic | ✅ 235 passed, 1 optional Neon test skipped (Claude's latest local run) |
| README a stranger can follow | ✅ `README.md` |
| AI history and one-page AI log | ⚠️ AI log done; original ChatGPT and Muse histories still to add |
| One-page decision log | ✅ `docs/DECISION_LOG.md` |
| 3–5 minute video | ❌ Not recorded yet |

**Hosting:** Vercel Hobby and Neon Postgres Free; no paid plans enabled.

**Not yet deployed:** the two wording fixes ("Max list price ($)" and the shortlist storage
explanation) exist only locally until they are committed, pushed and redeployed. Check the live
site afterwards.

**Production checks not yet done**
- Open a second browser and confirm it starts with an empty shortlist.
- Confirm the Vercel `SECRET_KEY` is set for Production and will not be changed.

## Email draft
> Subject: Build Challenge submission – Track 1: Investor Marketplace – _[Name]_
>
> Hello,
>
> Here is my submission for the intern build challenge. My résumé is attached.
>
> 1. **Name / email:** _[Name]_, _[email]_
> 2. **Track:** 1 – Investor Marketplace
> 3. **Deployed URL:** https://investor-marketplace-eta.vercel.app/ (no login needed)
> 4. **Repository:** https://github.com/snallamothu-1/investor-marketplace
> 5. **Video walkthrough:** _[URL]_
> 6. **AI interaction history:**
>    - Claude Code (implementation): `docs/ai-history/claude-code-transcript.md`
>    - ChatGPT (planning, review, deployment guidance, live-site checks): _[share link]_; an edited,
>      partial summary is in `docs/ai-history/chatgpt-summary.md`
>    - Muse (early planning and post-deployment review): _[link, or "history unavailable: reason"]_
> 7. **AI log:** `docs/AI_LOG.md`. **Decision log:** `docs/DECISION_LOG.md`
> 8. **Time:** started December 13, 2026, 9:30 PM CST; implementation finished December 14, 2026,
>    1:00 PM CST; submission finished _[date, time, CST]_; about _[N]_ focused hours in total.
>
> BrickWise ranks listings separately for Fix & Flip and Buy & Rent, shows every formula and
> assumption, flags risky or incomplete listings, and keeps a per-browser shortlist with notes and
> side-by-side comparison, stored in Neon Postgres.
>
> Thank you,
> _[Name]_
