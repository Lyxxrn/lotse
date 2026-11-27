"""Provider that runs the Gemini CLI headless."""

import json
import os
import re
import tempfile
import time
from typing import Any

from lotse.providers.base import CliProvider, ProviderError, Reply, check_schema

# Despite the instruction, models sometimes wrap the JSON in a Markdown fence.
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


class GeminiCli(CliProvider):
    name = "gemini_cli"
    label = "Gemini CLI"

    def complete(
        self, system: str, prompt: str, schema: dict[str, Any], timeout: float
    ) -> Reply:
        # Gemini CLI has neither --system-prompt nor --json-schema, so both go
        # into the prompt and the schema is only enforced by check_schema().
        text = (
            f"{system}\n"
            "Reply with one JSON object that matches this JSON schema:\n"
            f"{json.dumps(schema)}\n\n"
            f"Input:\n{prompt}"
        )
        cmd = [
            self._executable("gemini"),
            # -p is appended to stdin. The input travels on stdin, because
            # Windows limits the length of a command line.
            "-p", "Reply with the JSON object only, without Markdown.",
            "--output-format", "json",
        ]  # fmt: skip
        if self.model:
            cmd += ["--model", self.model]
        # Headless runs exit in an untrusted folder; the temporary one is empty.
        env = os.environ | {"GEMINI_CLI_TRUST_WORKSPACE": "true"}

        # An empty cwd keeps GEMINI.md, settings and MCP servers of the project away.
        with tempfile.TemporaryDirectory() as tmp:
            start = time.monotonic()
            stdout, stderr, returncode = self._run(cmd, text, tmp, env, timeout)
            seconds = time.monotonic() - start

        try:
            envelope = json.loads(stdout)
        except json.JSONDecodeError as error:
            detail = stderr.strip() or f"exit code {returncode}"
            raise ProviderError(f"Unreadable output from Gemini: {detail}") from error
        if not isinstance(envelope, dict):
            raise ProviderError("Gemini returned no response")
        if envelope.get("error"):
            message = (envelope["error"] or {}).get("message")
            raise ProviderError(message or "Gemini returned an error")
        response = envelope.get("response")
        if not isinstance(response, str) or not response.strip():
            raise ProviderError("Gemini returned no response")

        response = response.strip()
        if fenced := _FENCE.match(response):
            response = fenced.group(1)
        try:
            data = json.loads(response)
        except json.JSONDecodeError as error:
            raise ProviderError(f"Gemini did not reply with JSON: {error}") from error
        check_schema(data, schema)

        stats = envelope.get("stats") or {}
        return Reply(
            data=data,
            seconds=seconds,
            model=next(iter(stats.get("models") or {}), self.model),
            cost_usd=None,  # the CLI reports tokens only
        )
