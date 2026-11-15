from typing import ClassVar

from rich.console import RenderableType
from rich.style import Style
from rich.text import Text
from textual import events
from textual.reactive import reactive
from textual.widget import Widget

GAP = 3  # cells between two options
BOLD = Style(bold=True)


class ChoiceBar(Widget):
    """A row of options with a highlight that slides between them."""

    COMPONENT_CLASSES: ClassVar[set[str]] = {
        "choice-bar--option",
        "choice-bar--highlight",
    }

    DEFAULT_CSS = """
    ChoiceBar {
        height: 1;
    }
    ChoiceBar > .choice-bar--option {
        background: $accent 15%;
        color: $foreground;
    }
    ChoiceBar > .choice-bar--highlight {
        background: $accent;
        color: $background;
        text-style: bold;
    }
    """

    selected: reactive[int] = reactive(0)
    highlight_start: reactive[float] = reactive(0.0)
    highlight_end: reactive[float] = reactive(0.0)

    def __init__(
        self,
        options: list[tuple[str, str]],
        selected: int = 0,
        *,
        id: str | None = None,
    ) -> None:
        """Options are (key, label) pairs; the key is shown in bold and may be empty."""
        super().__init__(id=id)
        self._options = options
        self._spans: list[tuple[int, int]] = []
        x = 0
        for key, label in options:
            width = len(f" {key}  {label} " if key else f" {label} ")
            self._spans.append((x, x + width))
            x += width + GAP
        self.set_reactive(ChoiceBar.selected, selected)
        start, end = self._spans[selected]
        self.set_reactive(ChoiceBar.highlight_start, float(start))
        self.set_reactive(ChoiceBar.highlight_end, float(end))

    def watch_selected(self, old: int, new: int) -> None:
        start, end = self._spans[new]
        # The leading edge runs ahead and the trailing edge catches up,
        # so the highlight stretches on the way and snaps into place.
        fast, slow = 0.15, 0.4
        start_time, end_time = (slow, fast) if new > old else (fast, slow)
        self.animate("highlight_start", start, duration=start_time, easing="out_cubic")
        self.animate("highlight_end", end, duration=end_time, easing="out_cubic")

    def render(self) -> RenderableType:
        option_style = self.get_component_rich_style("choice-bar--option")
        highlight_style = self.get_component_rich_style("choice-bar--highlight")
        start, end = round(self.highlight_start), round(self.highlight_end)

        cells: list[tuple[str, bool]] = []
        for index, (key, label) in enumerate(self._options):
            if index:
                cells.extend((" ", False) for _ in range(GAP))
            cells.append((" ", False))
            if key:
                cells.append((key, True))
            cells.extend(
                (char, False) for char in (f"  {label} " if key else f"{label} ")
            )

        text = Text()
        for x, (char, is_key) in enumerate(cells):
            if start <= x < end:
                style = highlight_style
            elif self._option_at(x) is not None:
                style = option_style
            else:
                style = None
            if style is not None and is_key:
                style += BOLD
            text.append(char, style=style)
        return text

    def on_click(self, event: events.Click) -> None:
        index = self._option_at(event.x)
        if index is not None:
            self.selected = index

    def move(self, step: int) -> None:
        self.selected = max(0, min(len(self._options) - 1, self.selected + step))

    def _option_at(self, x: int) -> int | None:
        for index, (start, end) in enumerate(self._spans):
            if start <= x < end:
                return index
        return None
