from lotse.config import MODELS, ProviderName
from lotse.providers.base import CliProvider, Provider
from lotse.providers.claude_cli import ClaudeCli
from lotse.providers.gemini_cli import GeminiCli

_CLASSES: dict[ProviderName, type[CliProvider]] = {
    "claude": ClaudeCli,
    "gemini": GeminiCli,
}


def make_provider(name: ProviderName) -> Provider:
    return _CLASSES[name](MODELS[name])
