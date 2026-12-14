# AI Interaction History — BrickWise

This folder documents AI use during the development of BrickWise,
Track 1: Investor Marketplace.

The [AI log](../AI_LOG.md) summarizes the process. Original conversation
records provide the supporting history. Edited summaries are labelled
separately and do not replace those records.

## Tools and records

| Tool | Role | Record | Status |
|---|---|---|---|
| ChatGPT | Planning, explanations, review, deployment guidance, and live-site verification | [Edited conversation summary](chatgpt-summary.md) | Original transcript, screenshots, or share link still to be added |
| Claude Code in VS Code | Implementation, tests, debugging, deployment configuration, and documentation | [Conversation transcript](claude-code-transcript.md) | Exported; refresh after the last message before committing |
| Muse | Early planning and post-deployment live-app review | Original export, screenshots, or share link still to be added | Some planning and review output was pasted into the ChatGPT conversation |

## ChatGPT

`chatgpt-summary.md` contains selected exchanges rewritten for readability.
It is an edited summary, not a verbatim or complete transcript.

Original messages should be preserved separately through a conversation
export, share link, or screenshots. If only part of the history is
available, identify the missing portions explicitly.

When those records are added, link them here and update the table above.

## Claude Code

`claude-code-transcript.md` was generated from the project session log
using `scripts/export_claude_history.py`.

The export includes user messages, visible assistant replies, and
abbreviated descriptions of tool activity. It omits full command outputs,
file contents, screenshots, and the assistant's internal reasoning, so it is
not a complete execution record.

Messages are reproduced as written. Links inside old replies point to files
relative to the project root as it was at the time, so some do not open from
this folder or refer to files that have since moved.

The one context summary is labelled as a summary rather than an original
conversation message.

What the export script changes:

| Original | In the transcript |
|---|---|
| Home-folder path | `~` |
| Computer account name (for example inside folder names) | `USER` |
| Email addresses | `[email removed]` |
| Automatic system and editor notices attached to messages | Removed |
| The `<pasted_content>` wrapper around pasted prompts | Removed; the pasted text is kept |

The script stops without writing the file if any value from `.env`
(database URL, password, host, user, or `SECRET_KEY`) appears in the output.
No credentials were found in the session log.

Before final submission:

1. Refresh the transcript using the existing export script.
2. Check that the latest project exchanges are included.
3. Review the file for credentials and sensitive personal information.
4. Preserve the raw session log privately outside the repository.
5. Commit and push the reviewed transcript.

## Muse

Muse was used for early planning and to review the deployed application.
No Muse-generated implementation was used in the submitted project.

Its review discussed rankings, filters, financial calculations, shortlist
behavior, and usability. Some of its output was pasted into the ChatGPT
conversation, but those excerpts are not a complete Muse history.

Add the original Muse export, share link, or screenshots if available.
If they cannot be recovered, document that limitation and the reason.
Do not reconstruct missing messages and present them as original history.

## Privacy and authenticity

- Do not commit `.env`, credentials, or raw session logs.
- Include only project-related conversations, not account-wide exports.
- Mark removed sensitive information clearly (see the table in the Claude Code section).
- Preserve original wording in files labelled as transcripts.
- Label paraphrased material as an edited summary.
- State omissions explicitly.
- Check that all linked files are pushed and accessible to reviewers.