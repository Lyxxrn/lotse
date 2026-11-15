"""Color tokens, Textual theme and base CSS."""

from rich.terminal_theme import TerminalTheme
from textual.color import Color
from textual.theme import Theme

BG = "#0f1419"
TEXT = "#e6edf3"
MUTED = "#7d8794"
ACCENT = "#2bb3c0"  # the only accent color
GREEN = "#3fb950"
AMBER = "#d9a43b"
PURPLE = "#b48cf2"
RED = "#e5534b"  # buoy and errors only
BLUE = "#3b82c4"  # logo water only

LOTSE_THEME = Theme(
    name="lotse",
    primary=ACCENT,
    secondary=PURPLE,
    accent=ACCENT,
    foreground=TEXT,
    background=BG,
    surface=BG,
    panel=BG,
    success=GREEN,
    warning=AMBER,
    error=RED,
    dark=True,
    variables={
        "muted": MUTED,
        "energy-light": AMBER,
        "energy-deep": PURPLE,
        "water": BLUE,
        "footer-background": BG,
        "footer-item-background": BG,
        "footer-key-background": BG,
        "footer-key-foreground": TEXT,
        "footer-description-background": BG,
        "footer-description-foreground": MUTED,
    },
)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    return Color.parse(hex_color).rgb


# Textual renders ANSI color names (used by the banner) with its own palette.
# This maps them to the tokens. Order: black, red, green, yellow, blue,
# magenta, cyan, white.
ANSI_THEME = TerminalTheme(
    background=_rgb(BG),
    foreground=_rgb(TEXT),
    normal=[_rgb(c) for c in (BG, RED, GREEN, AMBER, BLUE, PURPLE, ACCENT, TEXT)],
    bright=[
        _rgb(MUTED),
        _rgb(RED),
        _rgb(GREEN),
        _rgb(AMBER),
        Color.parse(BLUE).lighten(0.25).rgb,  # waves must stay visible on BLUE
        _rgb(PURPLE),
        _rgb(ACCENT),
        _rgb(TEXT),
    ],
)
