"""Settings for the model call. A user config file is planned for later."""

from typing import Literal

ProviderName = Literal["claude", "gemini"]

DEFAULT_PROVIDER: ProviderName = "claude"
# The fastest models of each family: a briefing must appear within seconds.
MODELS: dict[ProviderName, str] = {"claude": "haiku", "gemini": "flash-lite"}
TIMEOUT_S = 60.0
