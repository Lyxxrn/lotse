"""Check the model's briefing against the facts it was given."""

from typing import Any

from lotse.backlog import BACKLOG_FILE
from lotse.facts import NEXT_FILE


def check_refs(
    reply: dict[str, Any], snapshot: dict[str, Any], backlog_keys: set[str]
) -> list[str]:
    """List what the reply claims but the facts do not back up. Empty means fine."""
    problems = []

    offered = set(snapshot["alternatives"])
    if snapshot["candidate"]:
        offered.add(snapshot["candidate"]["key"])
    if reply["ticket"] not in offered:
        problems.append(f"Ticket {reply['ticket']} was not offered.")

    refs = reply["refs"]
    for key in sorted(set(refs["tickets"]) - backlog_keys):
        problems.append(f"Ticket {key} does not exist.")

    git = snapshot["git"] or {}
    known_files = {
        *git.get("uncommitted", []),
        *(todo["file"] for todo in snapshot["todos"]),
        NEXT_FILE,
        BACKLOG_FILE,
    }
    for path in sorted(set(refs["files"]) - known_files):
        problems.append(f"File {path} is not in the facts.")
    return problems
