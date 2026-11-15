from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.screen import ModalScreen

from lotse.components.choice_bar import ChoiceBar


class FormChoice(ChoiceBar, can_focus=True):
    """A ChoiceBar for forms: tab focuses it, ← → choose."""

    DEFAULT_CSS = """
    FormChoice {
        width: auto;
    }
    FormChoice > .choice-bar--option {
        background: $accent 10%;
    }
    FormChoice > .choice-bar--highlight {
        background: $accent 45%;
        color: $foreground;
        text-style: bold;
    }
    FormChoice:focus > .choice-bar--highlight {
        background: $accent;
        color: $background;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("left", "move(-1)", show=False),
        Binding("right", "move(1)", show=False),
    ]

    def __init__(self, labels: list[str], selected: int = 0, *, id: str) -> None:
        super().__init__([("", label) for label in labels], selected, id=id)
        self.labels = labels

    @property
    def value(self) -> str:
        return self.labels[self.selected]

    def action_move(self, step: int) -> None:
        self.move(step)

    # The highlight color depends on focus, so redraw when it changes.
    def on_focus(self) -> None:
        self.refresh()

    def on_blur(self) -> None:
        self.refresh()


class FormScreen[T](ModalScreen[T]):
    """A centered dialog box with labelled rows."""

    DEFAULT_CSS = """
    FormScreen {
        background: transparent;
        align: center middle;
    }
    #form {
        width: 84;
        max-width: 95%;
        height: auto;
        max-height: 95%;
        background: $background;
        border: round $accent;
        padding: 1 2;
    }
    .form-title {
        margin-bottom: 1;
    }
    .form-section {
        color: $muted;
        text-style: bold;
        margin-top: 1;
    }
    .form-row {
        height: auto;
        margin-top: 1;
    }
    .form-label {
        width: 12;
        color: $muted;
        padding-top: 0;
    }
    .form-hint {
        color: $muted;
        margin-top: 1;
    }
    .form-row Input {
        width: 1fr;
    }
    .form-row Select {
        width: 1fr;
    }
    """
