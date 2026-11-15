"""Collect the facts the model is allowed to see."""

import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from lotse.backlog import Backlog, Issue
from lotse.logbook import Energy, last_finished_session
from lotse.pick import pick

NEXT_FILE = "NEXT.md"
MAX_NEXT_CHARS = 2000  # keeps the prompt small if NEXT.md grows
MAX_TODOS = 20
# Only TODOs in comments, so "MAX_TODOS" or a "TODO" string do not count.
TODO_PATTERN = r"(#|//|/\*|<!--|--)[[:space:]]*TODO([^A-Za-z_]|$)"


def _git(project: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=project,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired, FileNotFoundError:
        return None
    return result.stdout if result.returncode == 0 else None


def git_facts(project: Path) -> dict[str, Any] | None:
    status = _git(project, "status", "--porcelain")
    if status is None:
        return None

    # Porcelain lines are "XY path", renames are "XY old -> new".
    uncommitted = [line[3:].split(" -> ")[-1] for line in status.splitlines()]

    branch = _git(project, "rev-parse", "--abbrev-ref", "HEAD")
    log = _git(project, "log", "-10", "--pretty=format:%h%x09%s") or ""
    commits = []
    for line in log.splitlines():
        sha, _, msg = line.partition("\t")
        commits.append({"sha": sha, "msg": msg})

    return {
        "branch": branch.strip() if branch else None,
        "uncommitted": uncommitted,
        "recent_commits": commits,
    }


def todos(project: Path, files: list[str]) -> list[dict[str, Any]]:
    if not files:
        return []
    output = _git(
        project,
        "grep",
        "-n",
        "-I",
        "--untracked",
        "-E",
        "-e",
        TODO_PATTERN,
        "--",
        *files,
    )
    found = []
    for line in (output or "").splitlines()[:MAX_TODOS]:
        path, number, text = line.split(":", 2)
        found.append({"file": path, "line": int(number), "text": text.strip()})
    return found


def read_next(project: Path) -> str | None:
    path = project / NEXT_FILE
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")[:MAX_NEXT_CHARS]


def _issue_facts(issue: Issue) -> dict[str, Any]:
    return {
        "key": issue.key,
        "title": issue.title,
        "size": issue.size,
        "energy": issue.energy,
    }


def build_snapshot(
    project: Path,
    backlog: Backlog | None,
    minutes: int,
    energy: Energy,
    conn: sqlite3.Connection,
    now: datetime,
    current_ticket: str | None = None,
) -> dict[str, Any]:
    """Collect the facts. current_ticket is the running session's ticket, if any."""
    last = last_finished_session(conn)
    gap_days = None
    last_facts = None
    if last is not None:
        started = datetime.fromisoformat(last["started_at"])
        ended = datetime.fromisoformat(last["ended_at"])
        gap_days = (now.date() - ended.date()).days
        last_facts = {
            "ended": last["ended_at"],
            # Named apart, or the model reports the plan as time worked.
            "planned_minutes": last["planned_min"],
            "worked_minutes": round((ended - started).total_seconds() / 60),
            "ticket": last["ticket"],
        }

    git = git_facts(project)
    # At wrap-up the ticket to continue is the one from the session that is ending.
    last_ticket = current_ticket or (last["ticket"] if last is not None else None)
    chosen = pick(backlog, minutes, energy, last_ticket) if backlog else None

    return {
        "now": now.isoformat(timespec="seconds"),
        "session": {"minutes": minutes, "energy": energy},
        "gap_days": gap_days,
        "last_session": last_facts,
        "next_md": read_next(project),
        "git": git,
        "candidate": (
            _issue_facts(chosen.candidate) if chosen and chosen.candidate else None
        ),
        "alternatives": [issue.key for issue in chosen.alternatives] if chosen else [],
        "hint": chosen.hint if chosen else None,
        "todos": todos(project, git["uncommitted"]) if git else [],
    }
