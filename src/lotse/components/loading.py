import time

from rich.console import RenderableType
from rich.text import Text
from textual.timer import Timer
from textual.widgets import Static

from lotse.ui.theme import ACCENT, MUTED, TEXT

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SPINNER_INTERVAL_S = 0.08


class LoadingStatic(Static):
    """A Static that shows a spinner until its next content arrives."""

    _spinner: Timer | None = None
    _loading_since = 0.0
    _loading_label = ""

    def show_loading(self, label: str) -> None:
        self._stop_spinner()
        self._loading_label = label
        self._loading_since = time.monotonic()
        self._draw_loading()
        self._spinner = self.set_interval(SPINNER_INTERVAL_S, self._draw_loading)

    def show(self, content: RenderableType) -> None:
        self._stop_spinner()
        self.update(content)

    def _draw_loading(self) -> None:
        elapsed = time.monotonic() - self._loading_since
        # Derived from the clock, so a late timer tick skips a frame instead of lagging.
        frame = SPINNER[int(elapsed / SPINNER_INTERVAL_S) % len(SPINNER)]
        self.update(
            Text.assemble(
                (frame, f"bold {ACCENT}"),
                (f"  {self._loading_label}", TEXT),
                (f"  {int(elapsed)} s", MUTED),
            )
        )

    def _stop_spinner(self) -> None:
        if self._spinner is not None:
            self._spinner.stop()
            self._spinner = None
