"""The monthly check, due on the first Sunday of each month. Numbers from code only."""

from dataclasses import dataclass
from datetime import date, timedelta

from lotse.backlog import Backlog, epic_of
from lotse.logbook import FinishedSession
from lotse.week import period_kind, planned_hours

# Below this share of the plan, the check suggests a smaller weekly budget.
BUDGET_FITS = 0.9


@dataclass(frozen=True)
class EpicProgress:
    key: str
    title: str
    done: int
    total: int
    worked_h: float
    planned_h: float
    end: date
    projected_end: date | None  # None until there is a pace to project from


@dataclass(frozen=True)
class MonthCheck:
    due: date
    since: date
    sessions: int
    worked_h: float
    epics: list[EpicProgress]
    planned_h: float
    factor: float | None
    weekly_budget_h: float
    suggested_h: float | None


def first_sunday(year: int, month: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7)


def is_due(day: date) -> bool:
    return day == first_sunday(day.year, day.month)


def next_check(today: date) -> date:
    """The first Sunday of this month, or of the next one if it has passed."""
    this_month = first_sunday(today.year, today.month)
    if today <= this_month:
        return this_month
    year, month = (
        (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    )
    return first_sunday(year, month)


def _previous_check(due: date) -> date:
    year, month = (due.year - 1, 12) if due.month == 1 else (due.year, due.month - 1)
    return first_sunday(year, month)


def _epic_progress(
    backlog: Backlog, sessions: list[FinishedSession], today: date
) -> list[EpicProgress]:
    epic_by_issue = {issue.key: epic_of(backlog, issue) for issue in backlog.issues}
    worked: dict[str, float] = {}
    for session in sessions:
        epic = epic_by_issue.get(session.ticket or "")
        if epic:
            worked[epic] = worked.get(epic, 0.0) + session.hours

    progress = []
    for epic in backlog.epics:
        issues = [
            issue for issue in backlog.issues if epic_by_issue[issue.key] == epic.key
        ]
        hours = worked.get(epic.key, 0.0)
        elapsed_days = (min(today, epic.end) - epic.start).days + 1
        projected_end = None
        if hours > 0 and elapsed_days > 0:
            days_needed = epic.hours / (hours / elapsed_days)
            projected_end = epic.start + timedelta(days=round(days_needed))
        progress.append(
            EpicProgress(
                key=epic.key,
                title=epic.title,
                done=sum(issue.status == "done" for issue in issues),
                total=len(issues),
                worked_h=hours,
                planned_h=epic.hours,
                end=epic.end,
                projected_end=projected_end,
            )
        )
    return progress


def month_check(
    backlog: Backlog, sessions: list[FinishedSession], today: date
) -> MonthCheck:
    due = next_check(today)
    since = _previous_check(due)
    # Days before the first session would count as missed time that was never planned.
    if sessions:
        since = max(since, min(session.start.date() for session in sessions))
    recent = [s for s in sessions if since <= s.start.date() <= today]
    worked = sum(session.hours for session in recent)

    days = (today - since).days + 1
    planned = sum(
        planned_hours(backlog, period_kind(backlog, since + timedelta(days=i))) / 7
        for i in range(days)
    )
    factor = worked / planned if recent and planned > 0 else None
    weekly = planned_hours(backlog, period_kind(backlog, today))
    suggested = factor * weekly if factor is not None and factor < BUDGET_FITS else None

    return MonthCheck(
        due=due,
        since=since,
        sessions=len(recent),
        worked_h=worked,
        epics=_epic_progress(backlog, sessions, today),
        planned_h=planned,
        factor=factor,
        weekly_budget_h=weekly,
        suggested_h=suggested,
    )
