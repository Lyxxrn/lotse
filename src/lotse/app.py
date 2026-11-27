"""Textual app for Lotse."""

import getpass
import sqlite3
import time
from datetime import date, datetime
from functools import partial
from pathlib import Path
from typing import Any, ClassVar

from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.geometry import Size
from textual.widgets import Footer, Static, TabbedContent, TabPane
from textual.worker import get_current_worker

from lotse import briefing, wrap
from lotse.backlog import (
    BACKLOG_FILE,
    Backlog,
    BacklogError,
    BacklogMissingError,
    add_issue,
    create_backlog,
    current_epic,
    load_backlog,
    next_status,
    set_status,
    suggest_key,
    update_project,
)
from lotse.briefing import fallback_briefing, make_briefing
from lotse.components.board import Board
from lotse.components.brief import Brief, BriefingCard
from lotse.components.header import LotseHeader
from lotse.components.help import HelpScreen
from lotse.components.month import MonthView
from lotse.components.project import ProjectChanges, ProjectScreen, SetupScreen
from lotse.components.start import SessionChoice, StartScreen
from lotse.components.ticket_form import NewTicket, NewTicketScreen
from lotse.components.week import WeekView
from lotse.components.wrap import WrapScreen
from lotse.config import TIMEOUT_S, ProviderName
from lotse.factcheck import check_refs
from lotse.facts import build_snapshot
from lotse.logbook import (
    abort_orphaned_sessions,
    end_session,
    finished_sessions,
    last_finished_session,
    last_session,
    log_call,
    open_db,
    set_ticket,
    start_session,
)
from lotse.month import is_due, month_check
from lotse.providers import make_provider
from lotse.providers.base import Provider, ProviderError, Reply
from lotse.ui.theme import AMBER, ANSI_THEME, LOTSE_THEME, MUTED, TEXT
from lotse.week import summarize_week
from lotse.wrap import WrapResult, save_wrap

MIN_WIDTH = 80
MIN_HEIGHT = 24


def _user_name() -> str | None:
    try:
        name = getpass.getuser()
    except OSError:  # no login name in the environment, e.g. in a container
        return None
    return name.capitalize() or None


def _today() -> date:
    return datetime.now().astimezone().date()


class LotseApp(App):
    db: sqlite3.Connection

    TITLE = "lotse"
    CSS_PATH = "ui/theme.tcss"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("1", "show_tab('brief')", "tabs", key_display="1–4"),
        Binding("2", "show_tab('board')", "Board", show=False),
        Binding("3", "show_tab('week')", "Week", show=False),
        Binding("4", "show_tab('month')", "Month", show=False),
        Binding("c", "configure", "project"),
        Binding("q", "quit", "quit"),
        Binding("question_mark", "show_help", "help", key_display="?"),
    ]

    def __init__(
        self, db_path: Path, project: Path, provider_name: ProviderName
    ) -> None:
        super().__init__()
        self.db_path = db_path
        self.project = project
        self.session_id: int | None = None
        self.choice: SessionChoice | None = None
        self.ticket: str | None = None
        self.backlog: Backlog | None = None
        self.provider_name = provider_name
        self.provider: Provider = make_provider(provider_name)
        # Must happen before the CSS is parsed, otherwise $muted is unknown.
        self.register_theme(LOTSE_THEME)
        self.theme = "lotse"
        self.ansi_theme_dark = ANSI_THEME

    def compose(self) -> ComposeResult:
        yield LotseHeader()
        with TabbedContent(initial="brief"):
            with TabPane("1 Brief", id="brief"):
                yield Brief()
                yield BriefingCard(
                    "The briefing will appear here.", classes="card muted"
                )
            with TabPane("2 Board", id="board"):
                yield Board()
            with TabPane("3 Week", id="week"):
                yield WeekView(classes="card")
            with TabPane("4 Month", id="month"):
                yield MonthView(classes="card")
        yield Footer(show_command_palette=False)
        yield Static(id="too-small")

    def on_mount(self) -> None:
        self._update_size_notice(self.size)
        self.db = open_db(self.db_path)
        aborted = abort_orphaned_sessions(self.db)
        if aborted:
            sessions = "session" if aborted == 1 else "sessions"
            self.notify(
                f"{aborted} earlier {sessions} did not end with q and "
                "will not count in the statistics.",
                title="Logbook",
                severity="warning",
            )
        self.backlog = self._load_backlog()
        self._show_overview()

        last = last_session(self.db)
        last_choice = (
            SessionChoice(last["planned_min"], last["energy"])
            if last is not None
            else None
        )
        self.push_screen(StartScreen(last_choice), callback=self._on_start_choice)

    def on_unmount(self) -> None:
        self.db.close()

    def _on_start_choice(self, choice: SessionChoice | None) -> None:
        if choice is None:
            return
        self.session_id = start_session(
            self.db, datetime.now().astimezone(), choice.minutes, choice.energy
        )
        self.choice = choice
        self._start_clock(choice)
        self._start_briefing(choice)

    def _show_overview(self) -> None:
        """Everything that shows before a session: header, welcome, board, week, month."""
        header = self.query_one(LotseHeader)
        header.project = self.backlog.project if self.backlog else self.project.name
        epic = current_epic(self.backlog) if self.backlog else None
        header.phase = epic.title if epic else ""
        self.query_one(Board).show_backlog(self.backlog)
        self._show_welcome()
        self._refresh_week()
        self._refresh_month()

    def _show_welcome(self) -> None:
        last = last_finished_session(self.db)
        end = minutes = ticket = None
        if last is not None:
            start = datetime.fromisoformat(last["started_at"])
            end = datetime.fromisoformat(last["ended_at"])
            minutes = round((end - start).total_seconds() / 60)
            ticket = last["ticket"]
            titles = (
                {i.key: i.title for i in self.backlog.issues} if self.backlog else {}
            )
            if ticket in titles:
                ticket = f"{ticket} {titles[ticket]}"
        week = (
            summarize_week(self.backlog, finished_sessions(self.db), _today())
            if self.backlog
            else None
        )
        self.query_one(Brief).show_welcome(_user_name(), end, minutes, ticket, week)

    def _start_clock(self, choice: SessionChoice) -> None:
        header = self.query_one(LotseHeader)
        header.minutes = choice.minutes
        header.energy = choice.energy
        started = time.monotonic()

        def tick() -> None:
            header.elapsed = int(time.monotonic() - started)

        self.set_interval(1, tick)

    def _snapshot(self, choice: SessionChoice) -> dict[str, Any]:
        return build_snapshot(
            self.project,
            self.backlog,
            choice.minutes,
            choice.energy,
            self.db,
            datetime.now().astimezone(),
            self.ticket,
        )

    def _start_briefing(self, choice: SessionChoice) -> None:
        card = self.query_one(BriefingCard)
        snapshot = self._snapshot(choice)
        # The ticket is picked by code; without one the model would invent it.
        if snapshot["candidate"] is None:
            card.show_unavailable(
                snapshot["hint"]
                or f"No ticket fits {choice.minutes} min · {choice.energy}. Add one "
                f"with a rank to {BACKLOG_FILE}."
            )
            return
        self.ticket = snapshot["candidate"]["key"]
        if self.session_id is not None:
            set_ticket(self.db, self.session_id, self.ticket)
        card.show_loading()
        self._load_briefing(snapshot, self.session_id)

    def _load_backlog(self) -> Backlog | None:
        try:
            return load_backlog(self.project / BACKLOG_FILE)
        except BacklogMissingError:
            self.notify(
                f"No {BACKLOG_FILE} in {self.project}. Run lotse init to create one.",
                title="Backlog",
                severity="warning",
                markup=False,
            )
        except BacklogError as error:
            self._show_error("Backlog", str(error))
        return None

    # A thread, because the call blocks for seconds and would freeze the UI.
    @work(thread=True, exclusive=True, group="briefing")
    def _load_briefing(self, snapshot: dict[str, Any], session_id: int | None) -> None:
        called_at = datetime.now().astimezone()
        result: Reply | ProviderError
        try:
            result = make_briefing(snapshot, self.provider, TIMEOUT_S)
        except ProviderError as error:
            result = error
        # After q the app is shutting down and must not be touched any more.
        if not get_current_worker().is_cancelled:
            self.call_from_thread(
                self._show_briefing, result, snapshot, called_at, session_id
            )

    def _show_briefing(
        self,
        result: Reply | ProviderError,
        snapshot: dict[str, Any],
        called_at: datetime,
        session_id: int | None,
    ) -> None:
        problems = []
        if isinstance(result, Reply):
            problems = check_refs(result.data, snapshot, self._backlog_keys())
        self._log_call(
            briefing.PURPOSE,
            session_id,
            self.provider,
            called_at,
            result,
            factcheck_ok=None if isinstance(result, ProviderError) else not problems,
        )

        card = self.query_one(BriefingCard)
        candidate, hint = snapshot["candidate"], snapshot["hint"]
        if isinstance(result, Reply) and not problems:
            card.show_briefing(result.data, candidate, hint)
            return
        if isinstance(result, ProviderError):
            self._show_error("Briefing failed", str(result))
        else:
            self.notify(
                "\n".join(problems),
                title="Fact check failed",
                severity="warning",
                markup=False,
                timeout=10,
            )
        card.show_briefing(fallback_briefing(snapshot), candidate, hint, fallback=True)

    def _backlog_keys(self) -> set[str]:
        if self.backlog is None:
            return set()
        return {item.key for item in [*self.backlog.epics, *self.backlog.issues]}

    def _log_call(
        self,
        purpose: str,
        session_id: int | None,
        provider: Provider,
        called_at: datetime,
        result: Reply | ProviderError,
        factcheck_ok: bool | None = None,
    ) -> int:
        if isinstance(result, ProviderError):
            return log_call(
                self.db,
                called_at,
                session_id,
                purpose,
                provider.name,
                error=str(result),
            )
        return log_call(
            self.db,
            called_at,
            session_id,
            purpose,
            provider.name,
            model=result.model,
            seconds=result.seconds,
            cost_usd=result.cost_usd,
            factcheck_ok=factcheck_ok,
        )

    def _show_error(self, title: str, message: str) -> None:
        # markup=False: paths and error texts may contain [brackets].
        self.notify(message, title=title, severity="error", markup=False, timeout=10)

    def on_resize(self, event: events.Resize) -> None:
        self._update_size_notice(event.size)

    def _update_size_notice(self, size: Size) -> None:
        too_small = size.width < MIN_WIDTH or size.height < MIN_HEIGHT
        self.screen.set_class(too_small, "-too-small")
        if too_small:
            self.query_one("#too-small", Static).update(
                Text.assemble(
                    ("Terminal too small\n\n", f"bold {AMBER}"),
                    (f"{size.width} × {size.height}", TEXT),
                    (f"  ·  needs at least {MIN_WIDTH} × {MIN_HEIGHT}", MUTED),
                )
            )

    def action_show_tab(self, tab: str) -> None:
        self.query_one(TabbedContent).active = tab

    def on_tabbed_content_tab_activated(
        self, event: TabbedContent.TabActivated
    ) -> None:
        # Arrow keys belong to the board while it is shown, not to the tab bar.
        if event.pane.id == "board":
            self.query_one(Board).focus()
        elif event.pane.id == "week":
            self._refresh_week()
        elif event.pane.id == "month":
            self._refresh_month()

    def _refresh_month(self) -> None:
        view = self.query_one(MonthView)
        if self.backlog is None:
            view.show_missing("The monthly check needs a backlog.yaml.")
            return
        today = _today()
        view.show_check(
            month_check(self.backlog, finished_sessions(self.db), today), is_due(today)
        )

    def _refresh_week(self) -> None:
        view = self.query_one(WeekView)
        if self.backlog is None:
            view.show_missing("The week needs the budget from a backlog.yaml.")
            return
        view.show_week(
            summarize_week(self.backlog, finished_sessions(self.db), _today())
        )

    def on_board_move(self, message: Board.Move) -> None:
        if self.backlog is None:
            return
        issue = next(item for item in self.backlog.issues if item.key == message.key)
        status = next_status(issue.status, message.step)
        if status == issue.status:
            if issue.status == "blocked":
                self.notify(
                    f"{issue.key} is blocked. Unblock it in {BACKLOG_FILE}.",
                    title="Board",
                    markup=False,
                )
            return
        try:
            self.backlog = set_status(self.project / BACKLOG_FILE, issue.key, status)
        except (BacklogError, OSError) as error:
            self._show_error("Board", str(error))
            return
        self._show_overview()

    def action_configure(self) -> None:
        if self.backlog is not None:
            self.push_screen(
                ProjectScreen(self.backlog, _today()), callback=self._on_project
            )
        elif (self.project / BACKLOG_FILE).exists():
            self._show_error(
                "Project",
                f"Fix the problems in {BACKLOG_FILE} first, then press c again.",
            )
        else:
            self.push_screen(
                SetupScreen(suggest_key(self.project.name)), callback=self._on_setup
            )

    def _on_setup(self, key: str | None) -> None:
        if key is None:
            return
        try:
            create_backlog(self.project / BACKLOG_FILE, key, _today())
        except (BacklogError, OSError) as error:
            self._show_error("Project", str(error))
            return
        self.backlog = self._load_backlog()
        self._show_overview()
        self.notify(f"Created {BACKLOG_FILE} for {key}.", title="Project", markup=False)

    def _on_project(self, changes: ProjectChanges | None) -> None:
        if changes is None:
            return
        try:
            self.backlog = update_project(
                self.project / BACKLOG_FILE, changes.budget, changes.new_epic
            )
        except (BacklogError, OSError) as error:
            self._show_error("Project", str(error))
            return
        self._show_overview()
        self.notify("Project saved.", title="Project")

    def action_new_ticket(self) -> None:
        if self.backlog is None:
            self._show_error("Board", "There is no backlog yet. Press c to set it up.")
            return
        if not self.backlog.epics:
            self._show_error("Board", "Add an epic first: press c.")
            return
        epics = [(epic.key, epic.title) for epic in self.backlog.epics]
        parents = [
            (issue.key, issue.title)
            for issue in self.backlog.issues
            if issue.type != "subtask" and issue.status != "done"
        ]
        self.push_screen(NewTicketScreen(epics, parents), callback=self._on_new_ticket)

    def _on_new_ticket(self, ticket: NewTicket | None) -> None:
        if ticket is None:
            return
        try:
            self.backlog, key = add_issue(
                self.project / BACKLOG_FILE,
                ticket.title,
                ticket.type_,
                ticket.size,
                ticket.energy,
                ticket.link,
            )
        except (BacklogError, OSError) as error:
            self._show_error("Board", str(error))
            return
        self.query_one(Board).selected = key
        self._show_overview()
        self.notify(f"{key} added to To Do.", title="Board", markup=False)

    def action_show_help(self) -> None:
        if not isinstance(self.screen, HelpScreen):
            self.push_screen(HelpScreen())

    def action_quit(self) -> None:
        if self.session_id is None or self.choice is None:
            self._exit_now()
            return
        # ctrl+q still reaches the app while the dialog is open.
        if isinstance(self.screen, WrapScreen):
            return
        # A provider tracks one process, so the draft must not share the briefing's.
        provider = make_provider(self.provider_name)
        on_call = partial(self._log_call, wrap.PURPOSE, self.session_id, provider)
        self.push_screen(
            WrapScreen(self._snapshot(self.choice), provider, on_call),
            callback=self._on_wrap,
        )

    def _on_wrap(self, result: WrapResult | None) -> None:
        if result is None or self.session_id is None:
            return
        try:
            save_wrap(self.db, self.project, self.session_id, result)
        except OSError as error:
            self._show_error("NEXT.md", f"Could not save NEXT.md: {error}")
            return
        end_session(self.db, self.session_id, datetime.now().astimezone())
        self.session_id = None
        self._exit_now()

    def _exit_now(self) -> None:
        # Otherwise exit() waits until a running model call has finished.
        self.workers.cancel_group(self, "briefing")
        self.provider.cancel()
        self.exit()
