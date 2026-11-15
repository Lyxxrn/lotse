from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Static

from lotse.backlog import Backlog, Issue, Status
from lotse.ui.theme import ACCENT, AMBER, GREEN, MUTED, PURPLE, RED, TEXT

COLUMNS: list[tuple[Status, str]] = [
    ("todo", "To Do"),
    ("in_progress", "In Progress"),
    ("done", "Done"),
    ("blocked", "Blocked"),
]
SIZE_COLORS = {"S": GREEN, "M": TEXT, "L": RED}
ENERGY_COLORS = {"light": AMBER, "deep": PURPLE}


def _card(issue: Issue) -> Text:
    text = Text.assemble(
        (issue.key, f"bold {ACCENT}"),
        "  ",
        (issue.size, f"bold {SIZE_COLORS[issue.size]}"),
        (" · ", MUTED),
        (issue.energy, ENERGY_COLORS[issue.energy]),
        "\n",
        (issue.title, TEXT),
    )
    if issue.blocked_reason:
        text.append(f"\n{issue.blocked_reason}", MUTED)
    return text


class Board(Widget, can_focus=True):
    """The backlog as columns by status. Arrow keys select and move tickets."""

    DEFAULT_CSS = """
    Board {
        layout: horizontal;
        height: 1fr;
    }
    .board-column {
        width: 1fr;
        height: 1fr;
        margin-right: 1;
    }
    .board-title {
        color: $muted;
        text-style: bold;
        margin-bottom: 1;
    }
    .board-card {
        border: round $muted 40%;
        padding: 0 1;
        height: auto;
    }
    .board-card.-selected {
        border: round $accent;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("n", "app.new_ticket", "new"),
        Binding("up", "select(-1)", "select", key_display="↑↓"),
        Binding("down", "select(1)", show=False),
        Binding("left", "move(-1)", "move", key_display="←→"),
        Binding("right", "move(1)", show=False),
    ]

    class Move(Message):
        """The user wants to move a ticket one column left (-1) or right (+1)."""

        def __init__(self, key: str, step: int) -> None:
            super().__init__()
            self.key = key
            self.step = step

    def __init__(self) -> None:
        super().__init__()
        self.backlog: Backlog | None = None
        self.selected: str | None = None

    def show_backlog(self, backlog: Backlog | None) -> None:
        self.backlog = backlog
        keys = [issue.key for _, issues in self._columns() for issue in issues]
        if self.selected not in keys:
            self.selected = keys[0] if keys else None
        self.refresh(recompose=True)
        self.call_after_refresh(self._scroll_to_selected)

    def compose(self) -> ComposeResult:
        if self.backlog is None:
            yield Static("Start a session in a folder with a backlog.yaml.")
            return
        for (_, title), (status, issues) in zip(COLUMNS, self._columns(), strict=True):
            if status == "blocked" and not issues:
                continue
            with VerticalScroll(classes="board-column"):
                yield Static(f"{title}  {len(issues)}", classes="board-title")
                for issue in issues:
                    card = Static(_card(issue), id=f"card-{issue.key}")
                    card.add_class("board-card")
                    card.set_class(issue.key == self.selected, "-selected")
                    yield card

    def action_select(self, step: int) -> None:
        keys = [issue.key for _, issues in self._columns() for issue in issues]
        if not keys:
            return
        index = keys.index(self.selected) if self.selected in keys else 0
        self.selected = keys[min(max(index + step, 0), len(keys) - 1)]
        for card in self.query(".board-card"):
            card.set_class(card.id == f"card-{self.selected}", "-selected")
        self._scroll_to_selected()

    def action_move(self, step: int) -> None:
        if self.selected is not None:
            self.post_message(self.Move(self.selected, step))

    def _columns(self) -> list[tuple[Status, list[Issue]]]:
        issues = self.backlog.issues if self.backlog else []
        return [
            (
                status,
                sorted(
                    (issue for issue in issues if issue.status == status),
                    key=lambda issue: (issue.rank is None, issue.rank or 0, issue.key),
                ),
            )
            for status, _ in COLUMNS
        ]

    def _scroll_to_selected(self) -> None:
        if self.selected is not None:
            for card in self.query(f"#card-{self.selected}"):
                card.scroll_visible(animate=False)
