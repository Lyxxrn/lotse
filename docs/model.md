# How Lotse keeps the model in check

Lotse uses a language model for one narrow job, phrasing a briefing and a `NEXT.md`
draft, and this page describes how its input, its output and its failures are
controlled in code.

## The pipeline

One briefing goes through these steps:

1. **Snapshot.** [`facts.py`](../src/lotse/facts.py) collects the facts from git,
   `NEXT.md` and the logbook.
2. **Pick.** [`pick.py`](../src/lotse/pick.py) chooses the ticket with a pure function
   of the backlog, session length, energy and last session. If none fits, there is no
   model call at all.
3. **Prompt.** The snapshot as JSON, plus a fixed system prompt: use only these facts,
   use the candidate's key, list every ticket, file and number you mention in `refs`.
4. **Call and validation.** The provider runs the Claude Code CLI with a JSON schema
   and checks the reply against the same schema again.
5. **Fact check.** `check_refs` compares the reply with the snapshot and the backlog.
6. **Log.** The call is written to the logbook, whether it worked or not.
7. **Display or fallback.** A reply that passes is shown, otherwise a briefing built
   from the facts.

## The locked-down CLI call

[`providers/claude_cli.py`](../src/lotse/providers/claude_cli.py) runs the CLI like this:

| Measure | What it prevents |
|---|---|
| `--tools ""` | the model reading files, running commands or searching the web |
| `--system-prompt` | Claude Code's default coding prompt; only Lotse's rules apply |
| `--no-session-persistence` | briefings ending up in your Claude Code session history |
| empty temporary working directory | the project's `CLAUDE.md`, hooks and MCP servers being loaded |
| prompt over stdin | a long snapshot exceeding the command-line length limit |
| argument list, no shell | shell injection and quoting problems |
| `ANTHROPIC_API_KEY` removed from the environment | billing the API instead of the subscription |
| timeout (60 s) | a hanging call blocking the session |
| `Popen` and `cancel()` | `q` waiting for a running call to finish |

## The schema

The briefing schema from [`briefing.py`](../src/lotse/briefing.py), as passed to the CLI:

```python
BRIEF_SCHEMA = {
    "type": "object",
    "required": ["where_you_are", "ticket", "first_step", "watch_out", "refs"],
    "additionalProperties": False,
    "properties": {
        "where_you_are": {"type": "string", "maxLength": 300},
        "ticket": {"type": "string", "pattern": r"^[A-Z][A-Z0-9]{1,9}-\d+$"},
        "first_step": {"type": "string", "maxLength": 200},
        "watch_out": {"type": "string", "maxLength": 200},
        "refs": {
            "type": "object",
            "required": ["tickets", "files", "numbers"],
            "additionalProperties": False,
            "properties": {
                "tickets": {"type": "array", "items": {"type": "string"}},
                "files": {"type": "array", "items": {"type": "string"}},
                "numbers": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
}
```

- `required` and `additionalProperties: false`: exactly these fields, none missing,
  none extra that the code would silently ignore.
- `maxLength`: the briefing stays short and fits the card.
- `pattern` on `ticket`: a key like `NOTES-3`, not a sentence. Whether it exists is
  the fact check's job.
- Second validation: the provider runs `jsonschema.validate` itself, so the app does
  not depend on the CLI enforcing the schema. Every provider returns matching data or
  raises `ProviderError`.

The `NEXT.md` draft in [`wrap.py`](../src/lotse/wrap.py) uses `NEXT_SCHEMA`: a single
required string `next_md` of at most 1500 characters.

## The fact check

`refs` exists for the fact check. Free text is hard to check in code; a list is easy.
`check_refs` in [`factcheck.py`](../src/lotse/factcheck.py) reports a problem for each
of these:

- `ticket` is neither the candidate nor one of the alternatives in the snapshot.
- Tickets in `refs` minus all keys in the backlog leave something: a ticket that does
  not exist.
- Files in `refs` minus the known files leave something. Known are the uncommitted
  files, files with TODOs, `NEXT.md` and `backlog.yaml`.

## The fallback

If the provider fails (CLI missing, timeout, unreadable output, schema mismatch) or the
fact check finds a problem, Lotse shows `fallback_briefing`: the picked ticket, how long
ago the last session was, up to three uncommitted files and a generic first step. The
card says "Built from the facts only, without the model", and a notification names the
error or each problem. A failed `NEXT.md` draft becomes a template with the ticket, the
uncommitted files and your notes. There is no retry.

## What is logged

Each call adds a row to the `calls` table: purpose (`brief` or `wrap`), provider,
model, seconds, cost as reported by the CLI, ok, the error text, `factcheck_ok`, and
for drafts `edit_ratio`, how much of the draft you kept (1.0 unchanged, 0.0
rewritten). Over time this shows how often the model fails, how often the fact check
catches something, how long calls take and whether the drafts are worth having.

## What stays non-deterministic

The wording differs from call to call, even for the same snapshot, and Lotse sets no
temperature because the CLI has no option for it. Numbers in `refs` are not compared
with the facts, claims in the free text are not verified, and a file is only checked
if the model lists it in `refs`. The `NEXT.md` draft has no fact check; you review it
before it is saved.

What is fixed: the ticket comes from code, the reply has the expected shape, and every
declared ticket and file exists.
