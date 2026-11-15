"""Provider that runs the Claude Code CLI headless, billed to the subscription."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import Any

from jsonschema import ValidationError, validate

from lotse.providers.base import ProviderError, Reply


class ClaudeCli:
    name = "claude_cli"

    def __init__(self, model: str | None = None) -> None:
        self.model = model
        self._process: subprocess.Popen[str] | None = None

    def complete(
        self, system: str, prompt: str, schema: dict[str, Any], timeout: float
    ) -> Reply:
        exe = shutil.which("claude")
        if exe is None:
            raise ProviderError(
                "Claude Code is not installed (claude not found on PATH)"
            )
        cmd = [
            exe,
            "-p",
            "--output-format", "json",
            "--json-schema", json.dumps(schema),
            "--system-prompt", system,
            "--tools", "",  # an empty argument: no tools at all
            "--no-session-persistence",
        ]  # fmt: skip
        if self.model:
            cmd += ["--model", self.model]
        # With the key set, the CLI bills the API instead of the subscription.
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

        # An empty cwd keeps CLAUDE.md, hooks and MCP servers of the project away.
        with tempfile.TemporaryDirectory() as tmp:
            start = time.monotonic()
            stdout, stderr, returncode = self._run(cmd, prompt, tmp, env, timeout)
            seconds = time.monotonic() - start

        try:
            envelope = json.loads(stdout)
        except json.JSONDecodeError as error:
            detail = stderr.strip() or f"exit code {returncode}"
            raise ProviderError(f"Unreadable output from Claude: {detail}") from error
        if (
            not isinstance(envelope, dict)
            or envelope.get("is_error")
            or "structured_output" not in envelope
        ):
            result = envelope.get("result") if isinstance(envelope, dict) else None
            raise ProviderError(result or "Claude returned no structured output")

        data = envelope["structured_output"]
        try:
            validate(data, schema)
        except ValidationError as error:
            raise ProviderError(
                f"Reply does not match the schema: {error.message}"
            ) from error

        return Reply(
            data=data,
            seconds=seconds,
            model=next(iter(envelope.get("modelUsage") or {}), None),
            cost_usd=envelope.get("total_cost_usd"),
        )

    def cancel(self) -> None:
        process = self._process
        if process is not None:
            process.kill()

    def _run(
        self, cmd: list[str], prompt: str, cwd: str, env: dict[str, str], timeout: float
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
            raise ProviderError(f"Could not start Claude Code: {error}") from error

        with process:
            self._process = process
            try:
                stdout, stderr = process.communicate(prompt, timeout=timeout)
            except subprocess.TimeoutExpired as error:
                process.kill()
                process.communicate()
                raise ProviderError(
                    f"Claude did not answer within {timeout:g} s"
                ) from error
            finally:
                self._process = None
        return stdout, stderr, process.returncode
