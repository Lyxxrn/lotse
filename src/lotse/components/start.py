from dataclasses import dataclass
from typing import ClassVar, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from lotse.components.choice_bar import ChoiceBar
from lotse.components.forms import FormChoice, FormScreen
from lotse.components.ticket_form import ENERGIES
from lotse.logbook import Energy
from lotse.ui.theme import ACCENT, MUTED


@dataclass(frozen=True)
class SessionChoice:
    minutes: int
    energy: Energy


# None means the user types minutes and energy.
OPTIONS: list[tuple[str, str, SessionChoice | None]] = [
    ("1", "20 min · light", SessionChoice(20, "light")),
    ("2", "90 min · deep", SessionChoice(90, "deep")),
    ("3", "other", None),
]
MIN_MINUTES = 5
MAX_MINUTES = 480
DEFAULT_CUSTOM = SessionChoice(45, "light")


class CustomTimeScreen(FormScreen[SessionChoice]):
    """Asks for the minutes and energy of a session that fits no preset."""

    DEFAULT_CSS = """
    #minutes {
        width: 12;
    }
    #minutes-hint {
        width: auto;
        margin: 1 0 0 3;
    }
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "start", show=False),
        Binding("escape", "cancel", show=False),
    ]

    def __init__(self, prefill: SessionChoice) -> None:
        super().__init__()
        self._prefill = prefill

    def compose(self) -> ComposeResult:
        with Vertical(id="form"):
            yield Static(
                Text.assemble(
                    ("Your own length", f"bold {ACCENT}"),
                    ("  ·  enter to start", MUTED),
                ),
                classes="form-title",
            )
            with Horizontal(classes="form-row"):
                yield Static("Minutes", classes="form-label")
                yield Input(str(self._prefill.minutes), type="integer", id="minutes")
                yield Static(
                    f"{MIN_MINUTES}–{MAX_MINUTES}",
                    id="minutes-hint",
                    classes="form-hint",
                )
            with Horizontal(classes="form-row"):
                yield Static("Energy", classes="form-label")
                yield FormChoice(
                    ENERGIES,
                    selected=ENERGIES.index(self._prefill.energy),
                    id="energy",
                )
            yield Static(
                "enter start  ·  tab next field  ·  ← → choose  ·  esc back",
                classes="form-hint",
            )

    def on_mount(self) -> None:
        self.query_one("#minutes", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.action_start()

    def action_start(self) -> None:
        field = self.query_one("#minutes", Input)
        try:
            minutes = int(field.value)
        except ValueError:
            minutes = None
        if minutes is None or not MIN_MINUTES <= minutes <= MAX_MINUTES:
            self.notify(
                f"Enter a whole number of minutes from {MIN_MINUTES} to {MAX_MINUTES}.",
                title="Session",
                severity="error",
            )
            field.focus()
            return
        energy = cast(Energy, self.query_one("#energy", FormChoice).value)
        self.dismiss(SessionChoice(minutes, energy))

    def action_cancel(self) -> None:
        self.dismiss(None)


class StartScreen(ModalScreen[SessionChoice]):
    """Asks how much time the session has, on top of the main screen."""

    DEFAULT_CSS = """
    StartScreen {
        background: transparent;
    }
    #question {
        background: $background;
        border: round $accent;
        padding: 1 2;
        height: auto;
    }
    #question-title {
        text-style: bold;
    }
    #choices {
        margin: 1 0;
    }
    #question-hint {
        color: $muted;
    }
    """
    # App bindings do not reach a modal screen, hence the app.* actions.
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("1", "select(0)", show=False),
        Binding("2", "select(1)", show=False),
        Binding("3", "select(2)", show=False),
        Binding("left", "move(-1)", show=False),
        Binding("right", "move(1)", show=False),
        Binding("enter", "confirm", "start"),
        Binding("c", "app.configure", "project"),
        Binding("q", "app.quit", "quit"),
        Binding("question_mark", "app.show_help", "help", key_display="?"),
    ]

    def __init__(self, last_choice: SessionChoice | None = None) -> None:
        super().__init__()
        self._initial = 0
        self._custom = DEFAULT_CUSTOM
        if last_choice is not None:
            choices = [choice for _, _, choice in OPTIONS]
            if last_choice in choices:
                self._initial = choices.index(last_choice)
            else:
                self._initial = choices.index(None)
                self._custom = last_choice

    def compose(self) -> ComposeResult:
        with Vertical(id="question"):
            yield Static("How much time do you have?", id="question-title")
            yield ChoiceBar(
                [(key, label) for key, label, _ in OPTIONS],
                selected=self._initial,
                id="choices",
            )
            yield Static("← → or 1–3 to choose · Enter to start", id="question-hint")

    def on_mount(self) -> None:
        # The question should draw the eye, not the active tab behind it.
        self.app.screen_stack[0].add_class("-choosing")
        self.call_after_refresh(self._place_below_welcome)

    def on_unmount(self) -> None:
        self.app.screen_stack[0].remove_class("-choosing")

    def action_select(self, index: int) -> None:
        self.query_one(ChoiceBar).selected = index

    def action_move(self, step: int) -> None:
        self.query_one(ChoiceBar).move(step)

    def action_confirm(self) -> None:
        _, _, choice = OPTIONS[self.query_one(ChoiceBar).selected]
        if choice is None:
            self.app.push_screen(
                CustomTimeScreen(self._custom), callback=self._on_custom
            )
            return
        self.dismiss(choice)

    def _on_custom(self, choice: SessionChoice | None) -> None:
        if choice is not None:
            self.dismiss(choice)

    def _place_below_welcome(self) -> None:
        # The main screen stays visible underneath, so line up with its layout.
        welcome = self.app.screen_stack[0].query_one("#welcome")
        self.query_one("#question").styles.margin = (
            welcome.region.bottom + 1,
            self.size.width - welcome.region.right,
            0,
            welcome.region.x,
        )
