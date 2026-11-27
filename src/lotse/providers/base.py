"""The interface every model provider implements."""

import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Protocol

from jsonschema import ValidationError, validate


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


def check_schema(data: Any, schema: dict[str, Any]) -> None:
    try:
        validate(data, schema)
    except ValidationError as error:
        raise ProviderError(
            f"Reply does not match the schema: {error.message}"
        ) from error


class CliProvider:
    """Base for providers that run a model CLI as a subprocess."""

    label: str  # the tool's name in error messages, e.g. "Claude Code"

    def __init__(self, model: str | None = None) -> None:
        self.model = model
        self._process: subprocess.Popen[str] | None = None

    def cancel(self) -> None:
        process = self._process
        if process is not None:
            process.kill()

    def _executable(self, command: str) -> str:
        exe = shutil.which(command)
        if exe is None:
            raise ProviderError(
                f"{self.label} is not installed ({command} not found on PATH)"
            )
        return exe

    def _run(
        self, cmd: list[str], stdin: str, cwd: str, env: dict[str, str], timeout: float
    ) -> tuple[str, str, int]:
        # Popen instead of subprocess.run, so cancel() can reach the process.
        try:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
                env=env,
                encoding="utf-8",
            )
        except OSError as error:
            raise ProviderError(f"Could not start {self.label}: {error}") from error

        with process:
            self._process = process
            try:
                stdout, stderr = process.communicate(stdin, timeout=timeout)
            except subprocess.TimeoutExpired as error:
                process.kill()
                process.communicate()
                raise ProviderError(
                    f"{self.label} did not answer within {timeout:g} s"
                ) from error
            finally:
                self._process = None
        return stdout, stderr, process.returncode
