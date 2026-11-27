# lotse

A terminal pilot that gets you back into a side project in two minutes.

![The briefing at the start of a session](docs/brief.svg)

Side projects stall in the gaps between sessions. After a few days you no longer
know where you stopped, and the first twenty minutes go into finding out. Lotse
starts every session with a short briefing: which ticket, where you stopped, the
first step. When you quit, it writes down where to continue next time. Over the
weeks it learns how much of your planned time really happens.

*Lotse* is German for a harbour pilot, who guides ships safely into port. The logo
in the app is a buoy.

## What this project shows

**Stack:** Python 3.14, Textual, Typer, SQLite, pydantic, ruamel.yaml, jsonschema, uv, ruff.

- **A Textual TUI:** four tabs, modal dialogs, and thread workers that keep model
  calls off the UI thread.
- **An LLM as one checked step, not an agent:** code picks the ticket and collects the
  facts. The model's reply is validated against a JSON schema, checked against the
  facts and replaced by a briefing from the facts if either fails.
- **Honest numbers:** sessions that end without `q` do not count, and the forecast is
  a range from the 10th to the 90th percentile of past weeks.
- **Readable validation:** problems in the hand-written `backlog.yaml` are named with
  their path, such as `issues › NOTES-3 › status`.
- **Packaging and storage:** a src layout built with uv and `uv_build`, a `lotse`
  console script, and a SQLite logbook migrated with `PRAGMA user_version`.

**Status:** version 0.1.0, a first version built under a time limit. It is written to
be cross-platform and has been tested on Linux only. The Gemini provider is new and has
not been tested against the real Gemini CLI yet. Lotse is not on PyPI yet.

## How a session works

1. **Start.** Run `lotse` in your project and pick the time you have: 20 or 90 minutes,
   or enter your own length.
2. **Briefing.** Lotse picks a ticket that fits the time and energy, collects the
   facts (git status, recent commits, TODOs, your last notes) and asks the model to
   turn them into a short briefing. A fact check rejects tickets and files that are not
   in the facts.
3. **Work.** The Board tab moves tickets between To Do, In Progress and Done.
4. **Wrap up.** Press `q`, add notes for next time, and Lotse drafts `NEXT.md`.
   You can edit the draft before it is saved.

The Week tab compares planned and real hours and turns past weeks into a forecast.
The Month tab drafts a check for the first Sunday of each month: what is done,
whether each epic is on track, and whether the weekly budget fits.

## Quickstart

- Python 3.14, [uv](https://docs.astral.sh/uv/) and Git.
- A model CLI, optional but recommended, installed and logged in:
  - [Claude Code](https://docs.claude.com/en/docs/claude-code), the default. Lotse
    calls it headless and bills your subscription, not an API key.
  - [Gemini CLI](https://geminicli.com/docs/), with `lotse --provider gemini`. Lotse
    uses the login the CLI already has. With an API key, calls are billed per token.

  Without a model CLI, the briefing is built from the facts and the `NEXT.md` draft
  from a template, and a notification says why.

Clone this repository and run `uv tool install .` inside the clone. Then:

1. Run `lotse` in your project folder.
2. Press `c`, then Enter to accept the project key. Lotse writes a starter
   `backlog.yaml` with one epic and one ticket.
3. Press Enter for a 20-minute session, `2` and Enter for 90, or `3` and Enter to
   type your own length. The briefing appears.
4. Press `2` for the Board and `n` to add your own ticket.
5. Press `q`, type a note and press Enter. Enter again saves the `NEXT.md` draft and quits.

## Commands and keys

| Command | What it does |
|---|---|
| `lotse` | start a session in the current folder |
| `lotse --provider gemini` | start a session with Gemini CLI instead of Claude Code |
| `lotse init` | create a starter `backlog.yaml` |
| `lotse status` | list open tickets per epic |
| `lotse snapshot` | print the facts the model would get, as JSON |

| Key | Where | What it does |
|---|---|---|
| `1`–`4` | everywhere | switch tabs: Brief, Board, Week, Month |
| `c` | everywhere | set up the project: create the backlog, weekly budget, new epics |
| `n` | Board | add a ticket: one sentence, type, size, energy, epic |
| `← →` | Board | move the selected ticket to the previous or next column |
| `q` | everywhere | wrap up the session and quit |

Press `?` in the app for all keys.

## The backlog

`backlog.yaml` lives in your project. The app covers the daily changes, and the file
can always be edited by hand:

```yaml
project: NOTES
budget: {semester: 5, exams: 1, break: 10}   # planned hours per week
issues:
  - {key: NOTES-3, type: bug, epic: NOTES-E1, title: Title is lost when a note is empty,
     status: todo, size: S, energy: light, rank: 1}
```

`size` is S (about 20 minutes), M (about 90 minutes) or L (too big, split it).
`energy` is light or deep. A lower `rank` is more important. Changes from the app keep
your comments and are rolled back if the result does not validate.

## Screens

**Board.** Tickets by status. `← →` moves the selected ticket, `n` adds one.

![The board](docs/board.svg)

**Week.** Planned against real hours, the reality factor and a forecast range.

![The week](docs/week.svg)

**Month.** A check for the first Sunday of the month, computed by code alone.

![The monthly check](docs/month.svg)

## How it is built

```
cli.py ─ LotseApp (Textual)
           ├─ facts.py      git, NEXT.md, last session      ┐
           ├─ pick.py       ticket for the time and energy  ├─ code decides
           ├─ factcheck.py  reply against the facts         ┘
           ├─ briefing.py / wrap.py   prompt + JSON schema  ─ model phrases
           │     └─ providers/   claude_cli.py or gemini_cli.py, headless
           ├─ forecast.py / week.py   reality factor, forecast span
           └─ logbook.py    SQLite: sessions and model calls
```

- **Workflow, not agent.** Code collects the facts and picks the ticket. The model
  only phrases them.
- **Adapter.** Providers implement a small `Protocol`, and the two CLI providers share
  process handling, timeout and cancel through one base class. Another model is one more
  file and one entry in `make_provider`.
- **Rules as pure functions.** Picking a ticket, the fact check and the forecast take
  their inputs as arguments and read no clock, file or database.

### How the model is kept in check

1. `facts.py` collects a snapshot from git, `NEXT.md` and the logbook, and `pick.py`
   chooses the ticket. If none fits, there is no model call at all.
2. The provider runs the model CLI with a fixed system prompt in an empty working
   directory and validates the reply against a JSON schema itself. Claude Code also
   gets the schema as a flag and runs with no tools. Gemini CLI has neither option, so
   the schema goes into the prompt and the validation in code is the only check.
3. `check_refs` compares the reply with the facts, and the call is logged.
4. A reply that passes is shown, otherwise a briefing built from the facts.

The schema fixes the fields, their length and the format of the ticket key. In `refs`
the model lists every ticket, file and number it mentions, because a list is easy to
check in code and free text is not. The fact check rejects a ticket that was not
offered and any ticket or file missing from the backlog or the facts. On a failure
the card says it was built without the model, and a notification names the reason.

What is fixed: the ticket comes from code, the reply has the expected shape, and every
declared ticket and file exists. What is not: the wording varies between calls,
numbers and claims in the free text are not verified, and you review the `NEXT.md`
draft yourself; it has no fact check. Details: [docs/model.md](docs/model.md).

## Data and privacy

Lotse sends the model the snapshot from `lotse snapshot`: branch, names of uncommitted
files, the last ten commit messages, TODO lines in changed files, `NEXT.md`, when you
last worked, the picked ticket and the keys of up to two alternatives. At wrap-up your
notes are sent too. No file contents beyond that, and no data leaves your machine
except through the model CLI you chose, Claude Code or Gemini CLI.

| What | Where |
|---|---|
| Sessions and model calls | `~/.lotse/logbook.db` |
| Your notes for next time | `NEXT.md` in the project |
| Backlog | `backlog.yaml` in the project, with a `.bak` copy before each change from the app |

## Roadmap

1. Automated tests for the pure functions: `pick`, `check_refs`, the forecast,
   `next_status`, and the week and month summaries.
2. A config file for the provider, the model and the timeout, today constants in
   `config.py`.
3. More providers through the existing `Provider` protocol.
4. A retry for failed calls and a check of the free text against the facts.
5. A summary by the model and a file export for the monthly check.

## Development

```bash
uv sync               # .venv with the dev tools (ruff)
uv run lotse          # run the app from the source tree
uv run ruff check     # lint
uv run ruff format    # format
```

## License

MIT, see [LICENCE.md](LICENCE.md).
