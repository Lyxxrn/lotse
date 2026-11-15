from rich.console import RenderableType
from rich.text import Text
from textual.reactive import reactive
from textual.widget import Widget

from lotse.ui.theme import ACCENT, AMBER, MUTED, PURPLE, RED, TEXT

ENERGY_COLORS = {"light": AMBER, "deep": PURPLE}


def format_clock(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"


class LotseHeader(Widget):
    """App name, project and phase on the left, session clock on the right."""

    DEFAULT_CSS = """
    LotseHeader {
        dock: top;
        height: 1;
        margin: 1 2 0 2;
    }
    """

    project: reactive[str] = reactive("")
    phase: reactive[str] = reactive("")
    elapsed: reactive[int] = reactive(0)  # seconds
    minutes: reactive[int] = reactive(0)  # planned length, 0 before the choice
    energy: reactive[str] = reactive("")

    def render(self) -> RenderableType:
        # Text("...", style=...) would also style everything appended later.
        left = Text.assemble(("lotse", f"bold {ACCENT}"))
        for part, style in ((self.project, TEXT), (self.phase, MUTED)):
            if part:
                left.append("  ·  ", style=MUTED)
                left.append(part, style=style)

        right = Text.assemble(
            ("session ", MUTED), (format_clock(self.elapsed), f"bold {TEXT}")
        )
        if self.minutes:
            color = ENERGY_COLORS.get(self.energy, TEXT)
            right.append(f"   ● {self.minutes} min · {self.energy}", style=color)
        else:
            right.append("   ● —", style=RED)

        gap = max(1, self.content_size.width - left.cell_len - right.cell_len)
        return Text.assemble(left, " " * gap, right)
