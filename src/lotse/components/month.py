from rich.text import Text
from textual.widgets import Static

from lotse.month import MonthCheck
from lotse.ui.theme import ACCENT, AMBER, MUTED, TEXT

BAR_WIDTH = 24


def _bar(value: float, total: float) -> Text:
    filled = min(BAR_WIDTH, round(value / total * BAR_WIDTH)) if total else 0
    return Text.assemble(
        ("█" * filled, ACCENT), ("█" * (BAR_WIDTH - filled), f"{MUTED} dim")
    )


class MonthView(Static):
    """The monthly check as a draft that updates until it is due."""

    def show_check(self, check: MonthCheck, today_is_due: bool) -> None:
        text = Text.assemble(
            (f"{check.due:%B} check", f"bold {ACCENT}"),
            ("  ·  draft, updated today  ·  ", MUTED),
            (
                "due today" if today_is_due else f"due {check.due:%a %d.%m.}",
                AMBER if today_is_due else MUTED,
            ),
            "\n\n",
        )

        text.append("1  What is done?\n", MUTED)
        if check.epics:
            for epic in check.epics:
                text.append(f"   {epic.key}  ", f"bold {TEXT}")
                text.append(f"{epic.title}  ", TEXT)
                text.append(f"{epic.done} of {epic.total} tickets\n", ACCENT)
        text.append(
            f"   {check.sessions} sessions · {check.worked_h:.1f} h since {check.since:%d.%m.}\n\n",
            MUTED,
        )

        text.append("2  Are you on track?\n", MUTED)
        open_epics = [epic for epic in check.epics if epic.done < epic.total]
        if not open_epics:
            text.append("   Every epic is done.\n", TEXT)
        for epic in open_epics:
            text.append(f"   {epic.key}  ", f"bold {TEXT}")
            text.append_text(_bar(epic.worked_h, epic.planned_h))
            text.append(f"  {epic.worked_h:.1f} of {epic.planned_h:.0f} h", TEXT)
            if epic.projected_end is None:
                text.append("  ·  no hours booked yet\n", MUTED)
                continue
            on_plan = epic.projected_end <= epic.end
            text.append(f"  ·  projected end {epic.projected_end:%d.%m.}  ·  ", MUTED)
            text.append(
                "on plan\n" if on_plan else f"behind, due {epic.end:%d.%m.}\n",
                ACCENT if on_plan else AMBER,
            )
        text.append("\n")

        text.append("3  Does the weekly budget fit?\n", MUTED)
        if check.factor is None:
            text.append("   Not enough sessions yet to tell.", MUTED)
        else:
            text.append(
                f"   planned {check.planned_h:.1f} h · actual {check.worked_h:.1f} h · factor ",
                TEXT,
            )
            text.append(f"{check.factor:.2f}", f"bold {TEXT}")
            if check.suggested_h is not None:
                text.append(
                    f"  ·  plan {check.suggested_h:.1f} h a week, not {check.weekly_budget_h:g} h",
                    AMBER,
                )
            else:
                text.append("  ·  the budget fits", ACCENT)
        self.update(text)

    def show_missing(self, reason: str) -> None:
        self.update(Text(reason, style=MUTED))
