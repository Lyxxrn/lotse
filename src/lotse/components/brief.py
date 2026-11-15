from datetime import datetime
from typing import Any

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Static

from lotse import __version__
from lotse.components.loading import LoadingStatic
from lotse.ui.logo import LOGO
from lotse.ui.theme import ACCENT, AMBER, MUTED, TEXT
from lotse.week import WeekSummary

BAR_WIDTH = 24


class Brief(Vertical):
    DEFAULT_CSS = """
    Brief {
        height: auto;
    }
    #logo {
        width: auto;
        margin-right: 4;
    }
    #welcome-text {
        width: 1fr;
    }
    """

    def compose(self) -> ComposeResult:
        with Horizontal(id="welcome", classes="card"):
            yield Static(Text.from_markup(LOGO), id="logo")
            yield Static(
                Text.assemble(
                    ("Welcome aboard.\n", f"bold {TEXT}"),
                    (f"lotse {__version__} · back on course in two minutes", MUTED),
                ),
                id="welcome-text",
            )

    def show_welcome(
        self,
        name: str | None,
        last_end: datetime | None,
        last_minutes: int | None,
        last_ticket: str | None,
        week: WeekSummary | None,
    ) -> None:
        greeting = "Welcome back" if last_end else "Welcome aboard"
        text = Text(f"{greeting}{f', {name}' if name else ''}.\n", style=f"bold {TEXT}")

        if last_end is not None:
            text.append("Last session  ", MUTED)
            text.append(f"{last_end:%a %d.%m.}", TEXT)
            if last_minutes is not None:
                text.append(f" · {last_minutes} min", MUTED)
            if last_ticket:
                text.append(f" · {last_ticket}", MUTED)
            text.append("\n")
        else:
            text.append("Your first session starts below.\n", MUTED)

        if week is not None:
            target = week.forecast_h if week.forecast_h is not None else week.planned_h
            label = "realistic" if week.forecast_h is not None else "planned"
            text.append("This week     ", MUTED)
            text.append(f"{week.actual_h:.1f} h", f"bold {TEXT}")
            text.append(f" of {target:.1f} h {label}  ", TEXT)
            filled = (
                min(BAR_WIDTH, round(week.actual_h / target * BAR_WIDTH))
                if target
                else 0
            )
            text.append("━" * filled, ACCENT)
            text.append("━" * (BAR_WIDTH - filled), f"{MUTED} dim")
        self.query_one("#welcome-text", Static).update(text)


class BriefingCard(LoadingStatic):
    """Shows the model's briefing for the running session."""

    def show_loading(self, label: str = "Preparing your briefing") -> None:
        super().show_loading(label)

    def show_briefing(
        self,
        data: dict[str, Any],
        candidate: dict[str, Any] | None,
        hint: str | None = None,
        fallback: bool = False,
    ) -> None:
        title = (
            candidate["title"]
            if candidate and candidate["key"] == data["ticket"]
            else ""
        )
        text = Text()
        if fallback:
            text.append("Built from the facts only, without the model\n\n", AMBER)
        text.append_text(
            Text.assemble(
                (data["ticket"], f"bold {ACCENT}"),
                (f"  {title}" if title else "", TEXT),
                "\n\n",
                (data["where_you_are"], TEXT),
                "\n\n",
                ("First step  ", MUTED),
                (data["first_step"], TEXT),
                "\n",
                ("Watch out   ", MUTED),
                (data["watch_out"], TEXT),
            )
        )
        if hint:
            text.append("\n")
            text.append("Hint        ", MUTED)
            text.append(hint, AMBER)
        self.show(text)

    def show_unavailable(self, reason: str) -> None:
        self.show(
            Text.assemble(
                ("No briefing this time\n\n", f"bold {AMBER}"), (reason, MUTED)
            )
        )
