from rich.text import Text
from textual.widgets import Static

from lotse.ui.theme import ACCENT, AMBER, MUTED, TEXT
from lotse.week import HISTORY_WEEKS, WeekSummary

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BAR_WIDTH = 30


def _hours(value: float) -> str:
    return f"{value:.1f} h"


class WeekView(Static):
    """Plan against reality for this week, with the forecast from earlier weeks."""

    def show_week(self, week: WeekSummary) -> None:
        number = week.monday.isocalendar().week
        text = Text.assemble(
            (f"Week {number}", f"bold {TEXT}"),
            (f"  ·  from {week.monday:%d %b}  ·  {week.kind}\n\n", MUTED),
            ("Planned   ", MUTED),
            (_hours(week.planned_h), TEXT),
            ("\nDone      ", MUTED),
            (_hours(week.actual_h), f"bold {ACCENT}"),
        )
        if week.planned_h > 0:
            text.append(f"  ({week.actual_h / week.planned_h:.0%} of the plan)", MUTED)
        text.append("\n\n")

        # Bars share one scale, so the longest day fills the width.
        scale = max([*week.per_day_h, 0.5])
        for day, hours in zip(DAYS, week.per_day_h, strict=True):
            bar = "█" * round(hours / scale * BAR_WIDTH)
            text.append(f"{day}  ", MUTED)
            text.append(f"{bar:<{BAR_WIDTH}}", ACCENT)
            text.append(f"  {_hours(hours) if hours else ''}\n", TEXT)

        text.append("\n")
        if week.factor is None or week.forecast_h is None or week.span_h is None:
            text.append(
                f"No earlier {week.kind} weeks yet. "
                "The forecast starts after your first full week.",
                MUTED,
            )
        else:
            low, high = week.span_h
            text.append_text(
                Text.assemble(
                    ("Reality   ", MUTED),
                    (f"{week.factor:.2f}", f"bold {TEXT}"),
                    (f"  you do {week.factor:.0%} of what you plan\n", MUTED),
                    ("Forecast  ", MUTED),
                    (_hours(week.forecast_h), f"bold {TEXT}"),
                    (f"  likely {low:.1f}–{high:.1f} h this week", MUTED),
                )
            )
            if week.history_weeks < HISTORY_WEEKS:
                text.append(
                    f"\nlow data: based on {week.history_weeks} of "
                    f"{HISTORY_WEEKS} weeks",
                    AMBER,
                )
        self.update(text)

    def show_missing(self, reason: str) -> None:
        self.update(Text(reason, style=MUTED))
