"""Export the Claude Code conversation for this project as a readable Markdown file.

Claude Code stores each session as a JSON Lines file under
~/.claude/projects/<project folder>/<session id>.jsonl. That file is the full
record: messages are only ever appended, even after the conversation is
compacted. This script keeps what a reader needs (my prompts, Claude's visible
replies, and the name and one-line description of each tool Claude ran) and
leaves out tool output, images and internal records.

Privacy: the home-folder path and any email address are replaced, and the
script refuses to write the file if a value from .env (database URL, password,
host, SECRET_KEY) appears in the output.

Usage:
    python scripts/export_claude_history.py <session.jsonl> docs/ai-history/claude-code-transcript.md
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
NOISE = re.compile(r"<(system-reminder|ide_opened_file|ide_selection)>.*?</\1>", re.S)


def secrets_from_env():
    values = {}
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    url = urlparse(values.get("DATABASE_URL", ""))
    found = [values.get("DATABASE_URL"), values.get("SECRET_KEY"), url.password, url.hostname, url.username]
    return [v for v in found if v and len(v) >= 6]


def clean(text):
    text = NOISE.sub("", text)
    text = text.replace(str(Path.home()), "~")
    text = text.replace(Path.home().name, "USER")  # also appears inside Claude's project-folder names
    text = EMAIL.sub("[email removed]", text)
    text = re.sub(r"</?pasted_content[^>]*>", "", text)
    return text.strip()


def blocks(record):
    content = record.get("message", {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content or [] if isinstance(b, dict)]


def export(source, target):
    lines = ["# Claude Code conversation: BrickWise (Track 1)", "",
             "Exported from the Claude Code session file by `scripts/export_claude_history.py`.",
             "Included: my prompts, Claude's visible replies, and each tool call's name and description.",
             "Left out: tool output (file contents, command output), screenshots, internal reasoning and records.",
             "Messages are reproduced as written. Links in Claude's replies were relative to the project root",
             "at the time, so some do not open from this folder, and some files have since moved",
             "(for example app/static/ became public/static/).",
             "Sections marked *Context summary* were written by Claude Code when the conversation grew",
             "too long; they are summaries, not transcript. The messages they summarize appear in full",
             "earlier in this file.", ""]
    for raw in Path(source).open(encoding="utf-8"):
        record = json.loads(raw)
        kind, stamp = record.get("type"), (record.get("timestamp") or "")[:19].replace("T", " ")
        if kind == "user":
            parts = blocks(record)
            if any(b.get("type") == "tool_result" for b in parts) or record.get("isMeta"):
                continue
            text = clean(" ".join(b.get("text", "") for b in parts if b.get("type") == "text"))
            images = sum(1 for b in parts if b.get("type") == "image")
            if not text and not images:
                continue
            if record.get("isCompactSummary"):
                lines += [f"## Context summary (written by Claude Code, {stamp} UTC)", "", "> " + text.replace("\n", "\n> "), ""]
                continue
            note = f" (+{images} image{'s' if images > 1 else ''})" if images else ""
            lines += [f"## Me, {stamp} UTC{note}", "", text, ""]
        elif kind == "assistant":
            for b in blocks(record):
                if b.get("type") == "text" and clean(b.get("text", "")):
                    reply = re.sub(r"^(#{1,4}) ", r"###\1 ", clean(b["text"]), flags=re.M)  # nest headings
                    lines += [f"**Claude, {stamp} UTC:**", "", reply, ""]
                elif b.get("type") == "tool_use":
                    tool_input = b.get("input") or {}
                    what = tool_input.get("description") or tool_input.get("file_path") or ""
                    lines.append(f"- *tool:* `{b.get('name')}` {clean(str(what))}".rstrip())
            lines.append("")
    output = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    leaked = [s for s in secrets_from_env() if s in output]
    if leaked:
        sys.exit("Refusing to write: a value from .env appears in the transcript.")
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    Path(target).write_text(output, encoding="utf-8")
    print(f"Wrote {target} ({len(output):,} characters).")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    export(sys.argv[1], sys.argv[2])
