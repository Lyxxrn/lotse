"""Provider that runs the Claude Code CLI headless, billed to the subscription."""

import json
import os
import tempfile
import time
from typing import Any

from lotse.providers.base import CliProvider, ProviderError, Reply, check_schema


class ClaudeCli(CliProvider):
    name = "claude_cli"
    label = "Claude Code"

    def complete(
        self, system: str, prompt: str, schema: dict[str, Any], timeout: float
    ) -> Reply:
        cmd = [
            self._executable("claude"),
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
        check_schema(data, schema)

        return Reply(
            data=data,
            seconds=seconds,
            model=next(iter(envelope.get("modelUsage") or {}), None),
            cost_usd=envelope.get("total_cost_usd"),
        )
