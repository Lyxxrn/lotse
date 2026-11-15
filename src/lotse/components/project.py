import re
from dataclasses import dataclass
from datetime import date
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Static

from lotse.backlog import BACKLOG_FILE, PROJECT_KEY, Backlog, PeriodKind
from lotse.components.forms import FormScreen
from lotse.ui.theme import ACCENT, MUTED, TEXT

KINDS: list[tuple[PeriodKind, str]] = [
    ("semester", "Semester"),
    ("exams", "Exams"),
    ("break", "Break"),
]


@dataclass(frozen=True)
class ProjectChanges:
    budget: dict[PeriodKind, float]
    new_epic: tuple[str, date, date, float] | None  # title, start, end, hours


def _hours(value: float) -> str:
    return f"{value:g}"


class ProjectScreen(FormScreen[ProjectChanges]):
    """Weekly budget and epics of the project in this folder."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", show=False),
        Binding("ctrl+s", "save", show=False),
    ]

    def __init__(self, backlog: Backlog, today: date) -> None:
        super().__init__()
        self._backlog = backlog
        self._today = today

    def compose(self) -> ComposeResult:
        budget = self._backlog.budget
        current = {
            "semester": budget.semester,
            "exams": budget.exams,
            "break": budget.break_,
        }
        with Vertical(id="form"):
            yield Static(
                Text.assemble(
                    (f"Project {self._backlog.project}", f"bold {ACCENT}"),
                    (f"  ·  {BACKLOG_FILE}", MUTED),
                ),
                classes="form-title",
            )
            yield Static("Hours per week", classes="form-section")
            with Horizontal(classes="form-row"):
                for kind, label in KINDS:
                    yield Static(label, classes="form-label")
                    yield Input(
                        _hours(current[kind]), type="number", id=f"budget-{kind}"
                    )

            yield Static("Epics", classes="form-section")
            epics = Text()
            for epic in self._backlog.epics:
                epics.append(f"{epic.key}  ", f"bold {TEXT}")
                epics.append(f"{epic.title}", TEXT)
                epics.append(
                    f"  ·  {epic.start:%d.%m.%Y}–{epic.end:%d.%m.%Y}  ·  {_hours(epic.hours)} h\n",
                    MUTED,
                )
            yield Static(epics or Text("No epics yet.", style=MUTED))

            yield Static("New epic (optional)", classes="form-section")
            with Horizontal(classes="form-row"):
                yield Input(placeholder="Title", id="epic-title")
            with Horizontal(classes="form-row"):
                yield Static("Ends", classes="form-label")
                yield Input(placeholder="YYYY-MM-DD", id="epic-end")
                yield Static("Hours", classes="form-label")
                yield Input(placeholder="e.g. 10", type="number", id="epic-hours")

            yield Static(
                "enter save  ·  tab next field  ·  esc cancel  ·  periods and ticket "
                f"details stay in {BACKLOG_FILE}",
                classes="form-hint",
            )

    def on_mount(self) -> None:
        self.query_one("#budget-semester", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_save()

    def action_save(self) -> None:
        budget: dict[PeriodKind, float] = {}
        for kind, label in KINDS:
            value = self._number(f"#budget-{kind}")
            if value is None or value < 0:
                self._error(f"{label} needs a number of hours.", f"#budget-{kind}")
                return
            budget[kind] = value

        new_epic = None
        title = self.query_one("#epic-title", Input).value.strip()
        if title:
            try:
                end = date.fromisoformat(
                    self.query_one("#epic-end", Input).value.strip()
                )
            except ValueError:
                self._error("The end date looks like 2027-01-31.", "#epic-end")
                return
            if end <= self._today:
                self._error("The epic has to end in the future.", "#epic-end")
                return
            hours = self._number("#epic-hours")
            if hours is None or hours <= 0:
                self._error("Estimate the epic in hours.", "#epic-hours")
                return
            new_epic = (title, self._today, end, hours)
        self.dismiss(ProjectChanges(budget, new_epic))

    def action_cancel(self) -> None:
        self.dismiss(None)

    def _number(self, selector: str) -> float | None:
        try:
            return float(self.query_one(selector, Input).value)
        except ValueError:
            return None

    def _error(self, message: str, selector: str) -> None:
        self.notify(message, title="Project", severity="error")
        self.query_one(selector, Input).focus()


class SetupScreen(FormScreen[str]):
    """Asks for the project key when the folder has no backlog yet."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", show=False)]

    def __init__(self, suggested_key: str) -> None:
        super().__init__()
        self._suggested_key = suggested_key

    def compose(self) -> ComposeResult:
        with Vertical(id="form"):
            yield Static(
                Text.assemble(
                    ("Set up this project", f"bold {ACCENT}"),
                    (f"  ·  creates {BACKLOG_FILE} in this folder", MUTED),
                ),
                classes="form-title",
            )
            with Horizontal(classes="form-row"):
                yield Static("Key", classes="form-label")
                yield Input(self._suggested_key, id="key")
            yield Static(
                "2–10 capital letters or digits. Tickets will be called KEY-1, KEY-2 …",
                classes="form-hint",
            )
            yield Static("enter create  ·  esc cancel", classes="form-hint")

    def on_mount(self) -> None:
        self.query_one("#key", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        key = event.value.strip().upper()
        if not re.fullmatch(PROJECT_KEY, key):
            self.notify(
                "Use 2–10 capital letters or digits, e.g. UD.", severity="error"
            )
            return
        self.dismiss(key)

    def action_cancel(self) -> None:
        self.dismiss(None)
