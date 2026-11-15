from dataclasses import dataclass
from typing import ClassVar, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Select, Static

from lotse.backlog import IssueType, Size
from lotse.components.forms import FormChoice, FormScreen
from lotse.logbook import Energy
from lotse.ui.theme import ACCENT, MUTED

TYPES = ["story", "task", "bug", "subtask"]
SIZES = ["S", "M", "L"]
SIZE_HINTS = {
    "S": "≈ 20 min",
    "M": "≈ 90 min",
    "L": "too big for one session, split it later",
}
ENERGIES = ["light", "deep"]


@dataclass(frozen=True)
class NewTicket:
    title: str
    type_: IssueType
    size: Size
    energy: Energy
    link: str  # the epic, or the parent for a subtask


class NewTicketScreen(FormScreen[NewTicket]):
    """Asks for one sentence and a few choices, then returns the new ticket."""

    DEFAULT_CSS = """
    #size-hint {
        width: auto;
        margin: 0 0 0 3;
    }
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "save", show=False),
        Binding("escape", "cancel", show=False),
    ]

    def __init__(
        self, epics: list[tuple[str, str]], parents: list[tuple[str, str]]
    ) -> None:
        """Epics and parents are (key, title) pairs."""
        super().__init__()
        self._epics = epics
        self._parents = parents

    def compose(self) -> ComposeResult:
        with Vertical(id="form"):
            yield Static(
                Text.assemble(
                    ("New ticket", f"bold {ACCENT}"),
                    ("  ·  one sentence, enter to save", MUTED),
                ),
                classes="form-title",
            )
            yield Input(
                placeholder="e.g. Show the sync state in the status bar", id="title"
            )
            with Horizontal(classes="form-row"):
                yield Static("Type", classes="form-label")
                yield FormChoice(TYPES, selected=1, id="type")
            with Horizontal(classes="form-row"):
                yield Static("Size", classes="form-label")
                yield FormChoice(SIZES, id="size")
                yield Static(SIZE_HINTS["S"], id="size-hint", classes="form-hint")
            with Horizontal(classes="form-row"):
                yield Static("Energy", classes="form-label")
                yield FormChoice(ENERGIES, id="energy")
            with Horizontal(classes="form-row", id="epic-row"):
                yield Static("Epic", classes="form-label")
                yield Select(
                    [(f"{key}  {title}", key) for key, title in self._epics],
                    value=self._epics[0][0],
                    allow_blank=False,
                    id="epic",
                )
            with Horizontal(classes="form-row", id="parent-row"):
                yield Static("Parent", classes="form-label")
                yield Select(
                    [(f"{key}  {title}", key) for key, title in self._parents],
                    prompt="pick the ticket this subtask belongs to",
                    id="parent",
                )
            yield Static(
                "enter save  ·  tab next field  ·  ← → choose  ·  esc cancel",
                classes="form-hint",
            )

    def on_mount(self) -> None:
        self.query_one("#parent-row").display = False
        self.watch(self.query_one("#type", FormChoice), "selected", self._type_changed)
        self.watch(self.query_one("#size", FormChoice), "selected", self._size_changed)
        self.query_one("#title", Input).focus()

    def _type_changed(self) -> None:
        subtask = self.query_one("#type", FormChoice).value == "subtask"
        self.query_one("#epic-row").display = not subtask
        self.query_one("#parent-row").display = subtask

    def _size_changed(self) -> None:
        size = self.query_one("#size", FormChoice).value
        self.query_one("#size-hint", Static).update(SIZE_HINTS[size])

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_save()

    def action_save(self) -> None:
        title = self.query_one("#title", Input).value.strip()
        if not title:
            self.notify("Give the ticket a title.", severity="error")
            self.query_one("#title", Input).focus()
            return
        type_ = cast(IssueType, self.query_one("#type", FormChoice).value)
        link_field = self.query_one(
            "#parent" if type_ == "subtask" else "#epic", Select
        )
        if link_field.is_blank():
            self.notify("Pick the ticket this subtask belongs to.", severity="error")
            link_field.focus()
            return
        self.dismiss(
            NewTicket(
                title=title,
                type_=type_,
                size=cast(Size, self.query_one("#size", FormChoice).value),
                energy=cast(Energy, self.query_one("#energy", FormChoice).value),
                link=str(link_field.value),
            )
        )

    def action_cancel(self) -> None:
        self.dismiss(None)
