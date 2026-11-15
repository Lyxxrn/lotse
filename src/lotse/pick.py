"""Choose the ticket for a session. Code decides, not the model."""

from dataclasses import dataclass, field

from lotse.backlog import Backlog, Issue, Size
from lotse.logbook import Energy

# From this length on, a session also fits medium tickets.
LONG_SESSION_MIN = 60


@dataclass(frozen=True)
class Pick:
    candidate: Issue | None
    alternatives: list[Issue] = field(default_factory=list)
    hint: str | None = None


def pick(
    backlog: Backlog, minutes: int, energy: Energy, last_ticket: str | None
) -> Pick:
    """Pick the ticket for a session from the backlog and the last session."""
    sizes: set[Size] = {"S", "M"} if minutes >= LONG_SESSION_MIN else {"S"}
    # A deep session can also take light work, a light one only light work.
    energies: set[Energy] = {"light", "deep"} if energy == "deep" else {"light"}

    todo = sorted(
        (
            issue
            for issue in backlog.issues
            if issue.status == "todo"
            and issue.rank is not None
            and issue.energy in energies
        ),
        key=lambda issue: issue.rank or 0,
    )
    fitting = [issue for issue in todo if issue.size in sizes]

    by_key = {issue.key: issue for issue in backlog.issues}
    current = by_key.get(last_ticket or "")
    if current and current.status == "in_progress" and current.size in sizes:
        candidate: Issue | None = current
    else:
        candidate = fitting[0] if fitting else None
    alternatives = [issue for issue in fitting if issue is not candidate][:2]

    hint = None
    too_big = [issue for issue in todo if issue.size == "L"]
    if too_big and (not fitting or (too_big[0].rank or 0) < (fitting[0].rank or 0)):
        hint = f"{too_big[0].key} is too big for one session. Split it into smaller tickets."
    return Pick(candidate, alternatives, hint)
