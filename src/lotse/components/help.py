from typing import ClassVar

from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

from lotse.ui.theme import ACCENT, MUTED, TEXT

KEYS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Everywhere",
        [
            ("1–4", "switch tabs"),
            ("c", "set up the project: budget and epics"),
            ("?", "show this help"),
            ("q", "wrap up the session and quit"),
        ],
    ),
    (
        "Start",
        [
            ("← → 1–3", "choose the session length"),
            ("Enter", "start, or type your own length for other"),
        ],
    ),
    (
        "Board",
        [
            ("n", "new ticket"),
            ("↑ ↓", "select a ticket"),
            ("← →", "move it to the previous or next column"),
        ],
    ),
    (
        "Wrap up",
        [
            ("Enter", "continue, then save NEXT.md and quit"),
            ("e", "edit the draft"),
            ("esc", "stop editing, or go back to the session"),
        ],
    ),
]


def _keys_table() -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(style=f"bold {ACCENT}", no_wrap=True)
    table.add_column(style=TEXT)
    for index, (section, keys) in enumerate(KEYS):
        if index:
            table.add_row("", "")
        table.add_row(Text(section, style=f"bold {MUTED}"), "")
        for key, action in keys:
            table.add_row(key, action)
    return table


class HelpScreen(ModalScreen[None]):
    """All keys, grouped by view."""

    DEFAULT_CSS = """
    HelpScreen {
        background: transparent;
        align: center middle;
    }
    #help {
        width: 64;
        height: auto;
        max-height: 90%;
        background: $background;
        border: round $accent;
        padding: 1 2;
    }
    #help-hint {
        color: $muted;
        margin-top: 1;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "close", show=False),
        Binding("question_mark", "close", show=False),
        Binding("q", "close", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="help"):
            yield Static(_keys_table())
            yield Static("esc or ? to close", id="help-hint")

    def action_close(self) -> None:
        self.dismiss(None)
