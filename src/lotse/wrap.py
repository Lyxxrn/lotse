"""Close a session: draft NEXT.md from the facts and the user's notes."""

import json
import sqlite3
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from lotse.facts import NEXT_FILE
from lotse.logbook import set_edit_ratio
from lotse.providers.base import Provider, Reply

PURPOSE = "wrap"

SYSTEM_PROMPT = """\
You write NEXT.md for a developer who is ending a work session. The developer reads
it at the start of the next session to get back into the work within two minutes.

You get a JSON object with the project snapshot and "notes", the developer's own notes
for the next session. Use only these facts. Never invent tickets, files or progress.
Keep every point from the notes; you may fix wording, but never drop or change one.

Write Markdown in exactly this shape, at most 12 lines:

# Next session

- Ticket: <key and title of the candidate ticket>
- Where I stopped: <one sentence, based on recent commits and uncommitted files>
- Next step: <one concrete action that takes less than five minutes to start>
- Notes: <the developer's notes; leave empty if there are none>
- Watch out: <one open risk from the snapshot, such as uncommitted files or TODOs>
"""

NEXT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["next_md"],
    "additionalProperties": False,
    "properties": {"next_md": {"type": "string", "maxLength": 1500}},
}


@dataclass(frozen=True)
class WrapResult:
    notes: str
    next_md: str
    draft: str
    # Only set when the draft came from the model, so edit_ratio means something.
    draft_call_id: int | None = None


def make_draft(
    snapshot: dict[str, Any], notes: str, provider: Provider, timeout: float
) -> Reply:
    """Ask the provider for a NEXT.md draft; raises ProviderError like the provider."""
    prompt = json.dumps({"snapshot": snapshot, "notes": notes}, ensure_ascii=False)
    return provider.complete(SYSTEM_PROMPT, prompt, NEXT_SCHEMA, timeout)


def template_draft(snapshot: dict[str, Any], notes: str) -> str:
    """The draft without a model, filled with what the snapshot knows."""
    candidate = snapshot["candidate"]
    ticket = f"{candidate['key']} {candidate['title']}" if candidate else ""
    uncommitted = (snapshot["git"] or {}).get("uncommitted") or []
    stopped = (
        f"uncommitted changes in {', '.join(uncommitted[:3])}" if uncommitted else ""
    )
    return (
        "# Next session\n\n"
        f"- Ticket: {ticket}\n"
        f"- Where I stopped: {stopped}\n"
        "- Next step: \n"
        f"- Notes: {notes}\n"
        "- Watch out: \n"
    )


def save_wrap(
    conn: sqlite3.Connection, project: Path, session_id: int, result: WrapResult
) -> None:
    """Write NEXT.md and store how much of the model draft was kept."""
    text = result.next_md if result.next_md.endswith("\n") else result.next_md + "\n"
    # The file first: if it fails, nothing is stored and the session stays open.
    (project / NEXT_FILE).write_text(text, encoding="utf-8")
    if result.draft_call_id is not None:
        ratio = SequenceMatcher(None, result.draft, result.next_md).ratio()
        set_edit_ratio(conn, result.draft_call_id, ratio)
