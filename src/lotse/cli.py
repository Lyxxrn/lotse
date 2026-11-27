from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

import typer

from lotse import __version__
from lotse.config import DEFAULT_PROVIDER, ProviderName
from lotse.logbook import default_db_path


def version_callback(value: bool) -> None:
    if value:
        print(__version__)
        raise typer.Exit()


def callback(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
    provider: Annotated[
        ProviderName,
        typer.Option(help="Model CLI for the briefing and the NEXT.md draft."),
    ] = DEFAULT_PROVIDER,
) -> None:
    if ctx.invoked_subcommand is None:
        # imported here to optimise loading time
        from lotse.app import LotseApp

        LotseApp(default_db_path(), Path.cwd(), provider).run()


app = typer.Typer(invoke_without_command=True, callback=callback)


def backlog_path() -> Path:
    from lotse.backlog import BACKLOG_FILE

    return Path.cwd() / BACKLOG_FILE


@app.command()
def init(
    key: Annotated[
        str | None,
        typer.Option(help="Project key used in ticket keys, e.g. UD for UD-1."),
    ] = None,
) -> None:
    """Create a starter backlog.yaml in the current folder."""
    from lotse.backlog import (
        BacklogError,
        create_backlog,
        ensure_no_backlog,
        suggest_key,
    )

    path = backlog_path()
    try:
        ensure_no_backlog(path)
        if key is None:
            key = typer.prompt("Project key", default=suggest_key(path.parent.name))
        create_backlog(path, key.upper(), date.today())
    except BacklogError as error:
        typer.echo(error, err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Created {path}")


@app.command()
def status() -> None:
    """List open tickets per epic."""
    from rich.console import Console

    from lotse.backlog import BacklogError, load_backlog

    try:
        backlog = load_backlog(backlog_path())
    except BacklogError as error:
        typer.echo(error, err=True)
        raise typer.Exit(1) from None

    by_key = {issue.key: issue for issue in backlog.issues}
    console = Console()
    for epic in backlog.epics:
        open_issues = [
            issue
            for issue in backlog.issues
            if issue.status != "done"
            and (issue.epic or by_key[issue.parent or ""].epic) == epic.key
        ]
        if not open_issues:
            continue
        console.print(f"[bold]{epic.key}[/]  {epic.title}")
        for issue in open_issues:
            indent = "    " if issue.type == "subtask" else "  "
            console.print(
                f"{indent}[dim]{issue.status:<11}[/] {issue.key:<8} {issue.title}"
                f"  [dim]{issue.size} · {issue.energy}[/]",
                highlight=False,
            )


@app.command()
def snapshot(
    minutes: Annotated[int, typer.Option(help="Planned session length.")] = 20,
    energy: Annotated[
        Literal["light", "deep"], typer.Option(help="Energy for this session.")
    ] = "light",
) -> None:
    """Print the facts the model would get, as JSON."""
    import json

    from lotse.backlog import BacklogError, BacklogMissingError, load_backlog
    from lotse.facts import build_snapshot
    from lotse.logbook import open_db

    try:
        backlog = load_backlog(backlog_path())
    except BacklogMissingError:
        backlog = None
    except BacklogError as error:
        typer.echo(error, err=True)
        raise typer.Exit(1) from None

    conn = open_db(default_db_path())
    try:
        facts = build_snapshot(
            Path.cwd(),
            backlog,
            minutes,
            energy,
            conn,
            datetime.now().astimezone(),
        )
    finally:
        conn.close()
    typer.echo(json.dumps(facts, indent=2, ensure_ascii=False))
