"""Turn a snapshot into a briefing. The facts come from code, the wording from the model."""

import json
from typing import Any

from lotse.providers.base import Provider, Reply

PURPOSE = "brief"

SYSTEM_PROMPT = """\
You are Lotse, a re-entry assistant for a developer who works in short sessions.
You get a JSON snapshot of facts about the project. Write a briefing that gets the
developer working again within two minutes.

Rules:
- Use only facts from the snapshot. Never invent tickets, files, numbers or events.
- "ticket" is the key of the snapshot's candidate.
- "where_you_are": one or two sentences on where the work stands, based on the
  last session, NEXT.md, recent commits and uncommitted files.
- "first_step": one concrete action for the candidate ticket that fits the session
  length and energy and takes less than five minutes to start.
- "watch_out": one risk or open loop from the snapshot, such as uncommitted files,
  TODOs or a note in NEXT.md. If there is none, say so briefly.
- "refs": every ticket key, file path and number your text mentions.
- Plain English, second person, no markdown.
"""

BRIEF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["where_you_are", "ticket", "first_step", "watch_out", "refs"],
    "additionalProperties": False,
    "properties": {
        "where_you_are": {"type": "string", "maxLength": 300},
        "ticket": {"type": "string", "pattern": r"^[A-Z][A-Z0-9]{1,9}-\d+$"},
        "first_step": {"type": "string", "maxLength": 200},
        "watch_out": {"type": "string", "maxLength": 200},
        # Everything the text mentions, so the fact check can verify it.
        "refs": {
            "type": "object",
            "required": ["tickets", "files", "numbers"],
            "additionalProperties": False,
            "properties": {
                "tickets": {"type": "array", "items": {"type": "string"}},
                "files": {"type": "array", "items": {"type": "string"}},
                "numbers": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
}


def make_briefing(
    snapshot: dict[str, Any], provider: Provider, timeout: float
) -> Reply:
    """Ask the provider for a briefing; raises ProviderError like the provider."""
    prompt = json.dumps(snapshot, ensure_ascii=False)
    return provider.complete(SYSTEM_PROMPT, prompt, BRIEF_SCHEMA, timeout)


def fallback_briefing(snapshot: dict[str, Any]) -> dict[str, Any]:
    """A briefing from the facts alone, for when the model fails."""
    gap = snapshot["gap_days"]
    if gap is None:
        where = "This is your first session with Lotse."
    elif gap == 0:
        where = "Your last session was earlier today."
    else:
        where = f"Your last session was {gap} day{'s' if gap != 1 else ''} ago."
    if snapshot["next_md"]:
        where += " Your notes are in NEXT.md."

    uncommitted = (snapshot["git"] or {}).get("uncommitted") or []
    if uncommitted:
        files = ", ".join(uncommitted[:3])
        watch_out = f"Uncommitted changes in {files}."
    else:
        watch_out = "Nothing is left uncommitted."

    key = snapshot["candidate"]["key"]
    return {
        "where_you_are": where,
        "ticket": key,
        "first_step": f"Open {key} and write down its first small step.",
        "watch_out": watch_out,
        "refs": {"tickets": [key], "files": uncommitted[:3], "numbers": []},
    }
