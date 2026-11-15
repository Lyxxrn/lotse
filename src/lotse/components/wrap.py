from collections.abc import Callable
from datetime import datetime
from typing import Any, ClassVar, Literal

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static, TextArea
from textual.worker import get_current_worker

from lotse.components.loading import LoadingStatic
from lotse.config import TIMEOUT_S
from lotse.providers.base import Provider, ProviderError, Reply
from lotse.ui.theme import TEXT
from lotse.wrap import WrapResult, make_draft, template_draft

type Step = Literal["notes", "drafting", "review", "editing"]
# Logs a finished model call and returns the id of its row in calls.
type CallLogger = Callable[[datetime, Reply | ProviderError], int]

HINTS: dict[Step, str] = {
    "notes": "Enter to continue · esc back to the session",
    "drafting": "esc back to the session",
    "review": "e to edit · Enter to save and quit · esc back to the session",
    "editing": "esc to finish editing",
}


class WrapScreen(ModalScreen[WrapResult]):
    """Closes the session: takes notes for next time, then drafts NEXT.md."""

    DEFAULT_CSS = """
    WrapScreen {
        background: transparent;
        align: center middle;
    }
    #wrap {
        width: 80;
        max-width: 90%;
        height: auto;
        max-height: 90%;
        background: $background;
        border: round $accent;
        padding: 1 2;
    }
    #wrap-title {
        text-style: bold;
        margin-bottom: 1;
    }
    #draft-edit {
        height: 14;
    }
    #wrap-hint {
        color: $muted;
        margin-top: 1;
    }
    """
    # Typed text goes to the focused Input or TextArea first, so these only
    # fire while the draft is shown and nothing is focused.
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("e", "edit", show=False),
        Binding("enter", "confirm", show=False),
        Binding("escape", "back", show=False),
    ]

    def __init__(
        self, snapshot: dict[str, Any], provider: Provider, on_call: CallLogger
    ) -> None:
        super().__init__()
        self._snapshot = snapshot
        self._provider = provider
        self._on_call = on_call
        self._step: Step = "notes"
        self._notes = ""
        self._draft = ""
        self._draft_call_id: int | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="wrap"):
            yield Static("Wrap up", id="wrap-title")
            yield Input(placeholder="Notes for the next session (optional)", id="notes")
            yield LoadingStatic(id="draft-view")
            yield TextArea(id="draft-edit", soft_wrap=True)
            yield Static(id="wrap-hint")

    def on_mount(self) -> None:
        self.app.screen_stack[0].add_class("-choosing")
        self._set_step("notes")

    def on_unmount(self) -> None:
        self.app.screen_stack[0].remove_class("-choosing")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in ("edit", "confirm"):
            return self._step == "review"
        return True

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._notes = event.value.strip()
        self._set_step("drafting")
        self.query_one("#draft-view", LoadingStatic).show_loading("Drafting NEXT.md")
        self._load_draft()

    # A thread, because the call blocks for seconds and would freeze the dialog.
    @work(thread=True, exclusive=True, group="wrap")
    def _load_draft(self) -> None:
        called_at = datetime.now().astimezone()
        result: Reply | ProviderError
        try:
            result = make_draft(self._snapshot, self._notes, self._provider, TIMEOUT_S)
        except ProviderError as error:
            result = error
        if not get_current_worker().is_cancelled:
            self.app.call_from_thread(self._show_draft, called_at, result)

    def _show_draft(self, called_at: datetime, result: Reply | ProviderError) -> None:
        call_id = self._on_call(called_at, result)
        if isinstance(result, ProviderError):
            self._draft = template_draft(self._snapshot, self._notes)
            self.notify(
                f"{result}\nUsing a template instead.",
                title="Draft failed",
                severity="error",
                markup=False,
                timeout=10,
            )
        else:
            self._draft = result.data["next_md"]
            self._draft_call_id = call_id
        self.query_one("#draft-edit", TextArea).text = self._draft
        self._set_step("review")

    def action_edit(self) -> None:
        self._set_step("editing")

    def action_confirm(self) -> None:
        self.dismiss(
            WrapResult(
                notes=self._notes,
                next_md=self.query_one("#draft-edit", TextArea).text,
                draft=self._draft,
                draft_call_id=self._draft_call_id,
            )
        )

    def action_back(self) -> None:
        if self._step == "editing":
            self._set_step("review")
            return
        self.workers.cancel_group(self, "wrap")
        self._provider.cancel()
        self.dismiss(None)

    def _set_step(self, step: Step) -> None:
        self._step = step
        notes = self.query_one("#notes", Input)
        view = self.query_one("#draft-view", LoadingStatic)
        editor = self.query_one("#draft-edit", TextArea)
        notes.display = step == "notes"
        view.display = step in ("drafting", "review")
        editor.display = step == "editing"
        if step == "notes":
            notes.focus()
        elif step == "editing":
            editor.focus()
        else:
            # Without focus, e and Enter reach the screen bindings.
            self.set_focus(None)
            if step == "review":
                view.show(Text(editor.text, style=TEXT))
        self.query_one("#wrap-hint", Static).update(HINTS[step])
        self.refresh_bindings()
