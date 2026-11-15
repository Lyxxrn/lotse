"""Plan against reality for the current week."""

from dataclasses import dataclass
from datetime import date, timedelta

from lotse.backlog import Backlog, PeriodKind
from lotse.forecast import forecast_span, reality_factor
from lotse.logbook import FinishedSession

HISTORY_WEEKS = 4


@dataclass(frozen=True)
class WeekSummary:
    monday: date
    kind: PeriodKind
    planned_h: float
    actual_h: float
    per_day_h: list[float]  # Monday to Sunday
    history_weeks: int
    factor: float | None
    forecast_h: float | None
    span_h: tuple[float, float] | None


def period_kind(backlog: Backlog, day: date) -> PeriodKind:
    for period in backlog.periods:
        if period.start <= day <= period.end:
            return period.kind
    return "semester"


def planned_hours(backlog: Backlog, kind: PeriodKind) -> float:
    budget = backlog.budget
    return {"semester": budget.semester, "exams": budget.exams, "break": budget.break_}[
        kind
    ]


def summarize_week(
    backlog: Backlog, sessions: list[FinishedSession], today: date
) -> WeekSummary:
    """Sessions are the finished, not aborted ones from the logbook."""
    monday = today - timedelta(days=today.weekday())
    hours_by_day: dict[date, float] = {}
    for session in sessions:
        day = session.start.date()
        hours_by_day[day] = hours_by_day.get(day, 0.0) + session.hours

    def week_hours(first: date) -> float:
        return sum(hours_by_day.get(first + timedelta(days=i), 0.0) for i in range(7))

    kind = period_kind(backlog, monday)
    planned = planned_hours(backlog, kind)

    # Earlier weeks of the same kind, counted from the first week Lotse was used.
    past_planned: list[float] = []
    past_actual: list[float] = []
    if hours_by_day:
        first_day = min(hours_by_day)
        week = monday - timedelta(weeks=1)
        while week >= first_day - timedelta(days=first_day.weekday()):
            week_planned = planned_hours(backlog, period_kind(backlog, week))
            if period_kind(backlog, week) == kind and week_planned > 0:
                past_planned.append(week_planned)
                past_actual.append(week_hours(week))
                if len(past_planned) == HISTORY_WEEKS:
                    break
            week -= timedelta(weeks=1)

    factor = forecast_h = span_h = None
    if past_planned:
        factor = reality_factor(past_planned, past_actual)
        forecast_h = factor * planned
        span_h = forecast_span(past_planned, past_actual, planned)

    return WeekSummary(
        monday=monday,
        kind=kind,
        planned_h=planned,
        actual_h=week_hours(monday),
        per_day_h=[hours_by_day.get(monday + timedelta(days=i), 0.0) for i in range(7)],
        history_weeks=len(past_planned),
        factor=factor,
        forecast_h=forecast_h,
        span_h=span_h,
    )
