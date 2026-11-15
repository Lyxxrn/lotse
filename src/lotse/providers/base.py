"""The interface every model provider implements."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Reply:
    data: dict[str, Any]
    seconds: float
    model: str | None
    cost_usd: float | None


class ProviderError(Exception):
    """The only exception a provider raises, so callers need one except clause."""


class Provider(Protocol):
    name: str

    def complete(
        self, system: str, prompt: str, schema: dict[str, Any], timeout: float
    ) -> Reply:
        """Return a reply whose data matches schema, or raise ProviderError."""
        ...

    def cancel(self) -> None:
        """Stop a running complete() call. Safe to call from another thread."""
        ...
