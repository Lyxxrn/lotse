"""The project backlog: models, rules, loading and the starter file."""

import re
import shutil
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from lotse.logbook import Energy

BACKLOG_FILE = "backlog.yaml"
PROJECT_KEY = r"^[A-Z][A-Z0-9]{1,9}$"

type PeriodKind = Literal["semester", "exams", "break"]
type IssueType = Literal["story", "task", "subtask", "bug"]
type Status = Literal["todo", "in_progress", "done", "blocked"]
type Size = Literal["S", "M", "L"]

# Blocked is not part of the flow: blocking and unblocking are their own decisions.
FLOW: tuple[Status, ...] = ("todo", "in_progress", "done")


class BacklogError(Exception):
    pass


class BacklogMissingError(BacklogError):
    pass


class Strict(BaseModel):
    # A typo like "blocked_reson" should fail instead of being silently dropped.
    model_config = ConfigDict(extra="forbid")


class Budget(Strict):
    """Planned hours per week, by period."""

    semester: float
    exams: float
    break_: float = Field(alias="break")  # "break" is a Python keyword


class Period(Strict):
    kind: PeriodKind
    start: date
    end: date


class Epic(Strict):
    key: str
    title: str
    start: date
    end: date
    hours: float


class Issue(Strict):
    key: str
    type: IssueType
    title: str
    status: Status
    size: Size
    energy: Energy
    epic: str | None = None
    parent: str | None = None
    rank: int | None = None
    blocked_reason: str | None = None

    @model_validator(mode="after")
    def check_links(self) -> Self:
        if self.type == "subtask" and self.parent is None:
            raise ValueError("a subtask needs a parent")
        if self.type != "subtask" and self.epic is None:
            raise ValueError(f"a {self.type} needs an epic")
        return self

    @model_validator(mode="after")
    def check_blocked(self) -> Self:
        if self.status == "blocked" and not self.blocked_reason:
            raise ValueError("blocked needs a blocked_reason")
        return self


class Backlog(Strict):
    project: str = Field(pattern=PROJECT_KEY)
    budget: Budget
    periods: list[Period] = []
    epics: list[Epic] = []
    issues: list[Issue] = []

    @model_validator(mode="after")
    def check_consistency(self) -> Self:
        # Collect everything, so one run shows all problems instead of the first.
        problems = self._key_problems() + self._reference_problems()
        problems += self._rank_problems()
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _key_problems(self) -> list[str]:
        epic_key = re.compile(rf"{self.project}-E\d+")
        issue_key = re.compile(rf"{self.project}-\d+")
        problems = [
            f"{epic.key}: epic keys look like {self.project}-E1"
            for epic in self.epics
            if not epic_key.fullmatch(epic.key)
        ]
        problems += [
            f"{issue.key}: issue keys look like {self.project}-1"
            for issue in self.issues
            if not issue_key.fullmatch(issue.key)
        ]
        keys = [item.key for item in [*self.epics, *self.issues]]
        problems += [
            f"{key}: key is used more than once"
            for key, count in Counter(keys).items()
            if count > 1
        ]
        return problems

    def _reference_problems(self) -> list[str]:
        epics = {epic.key for epic in self.epics}
        issues = {issue.key: issue for issue in self.issues}
        problems = []
        for issue in self.issues:
            if issue.epic is not None and issue.epic not in epics:
                problems.append(f"{issue.key}: unknown epic {issue.epic}")
            if issue.parent is not None:
                parent = issues.get(issue.parent)
                if parent is None:
                    problems.append(f"{issue.key}: unknown parent {issue.parent}")
                elif parent.type == "subtask":
                    problems.append(f"{issue.key}: parent cannot be a subtask")
        return problems

    def _rank_problems(self) -> list[str]:
        ranked = Counter(
            (issue.status, issue.rank)
            for issue in self.issues
            if issue.rank is not None
        )
        return [
            f"rank {rank} is used more than once in {status}"
            for (status, rank), count in ranked.items()
            if count > 1
        ]


def load_backlog(path: Path) -> Backlog:
    if not path.exists():
        raise BacklogMissingError(
            f"No {path.name} in {path.parent}. Run `lotse init` to create one."
        )
    try:
        raw = YAML().load(path)
    except YAMLError as error:
        raise BacklogError(f"{path.name} is not valid YAML:\n{error}") from error
    try:
        return Backlog.model_validate(raw)
    except ValidationError as error:
        lines = [line for detail in error.errors() for line in _describe(detail, raw)]
        raise BacklogError(f"{path.name} has problems:\n" + "\n".join(lines)) from error


def epic_of(backlog: Backlog, issue: Issue) -> str | None:
    """The epic key of an issue; a subtask takes its parent's epic."""
    if issue.epic or not issue.parent:
        return issue.epic
    parent = next((item for item in backlog.issues if item.key == issue.parent), None)
    return parent.epic if parent else None


def current_epic(backlog: Backlog) -> Epic | None:
    """The epic that ends first among those with open issues."""
    open_epics = {
        epic_of(backlog, issue) for issue in backlog.issues if issue.status != "done"
    }
    candidates = [epic for epic in backlog.epics if epic.key in open_epics]
    return min(candidates, key=lambda epic: epic.end, default=None)


def next_status(status: Status, step: int) -> Status:
    """One step along todo → in_progress → done. Blocked stays blocked."""
    if status == "blocked":
        return status
    index = FLOW.index(status)
    return FLOW[min(max(index + step, 0), len(FLOW) - 1)]


def _rewrite(path: Path, change: Callable[[Any], None]) -> Backlog:
    """Apply change to the raw YAML, save it and return the reloaded backlog.

    Comments and layout survive. The old file is kept as backlog.yaml.bak and
    put back if the result does not validate.
    """
    yaml = YAML()
    # Match the starter file ("  - key: ...") and never wrap long lines.
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.width = 4096
    raw = yaml.load(path)
    change(raw)

    backup = path.with_name(path.name + ".bak")
    shutil.copy2(path, backup)
    with path.open("w", encoding="utf-8") as file:
        yaml.dump(raw, file)
    try:
        return load_backlog(path)
    except BacklogError:
        shutil.copy2(backup, path)
        raise


def _next_rank(issues: list[Any], status: str, skip: Any = None) -> int:
    ranks = [
        item["rank"]
        for item in issues
        if item is not skip
        and item.get("status") == status
        and item.get("rank") is not None
    ]
    return max(ranks, default=0) + 1


def _next_number(keys: list[str], pattern: str) -> int:
    numbers = [int(m.group(1)) for key in keys if (m := re.fullmatch(pattern, key))]
    return max(numbers, default=0) + 1


def set_status(path: Path, key: str, status: Status) -> Backlog:
    """Change one issue's status in the file and return the reloaded backlog."""

    def change(raw: Any) -> None:
        issues = raw.get("issues") or []
        issue = next((item for item in issues if item.get("key") == key), None)
        if issue is None:
            raise BacklogError(f"{key}: not found in {path.name}")
        issue["status"] = status
        if issue.get("rank") is not None:
            # Ranks are unique per status, so the issue joins the end of its new column.
            issue["rank"] = _next_rank(issues, status, skip=issue)

    return _rewrite(path, change)


def add_issue(
    path: Path,
    title: str,
    type_: IssueType,
    size: Size,
    energy: Energy,
    link: str,
) -> tuple[Backlog, str]:
    """Add a todo issue at the end of the column; link is the epic, or the parent
    for a subtask. Returns the reloaded backlog and the new key."""
    added: list[str] = []

    def change(raw: Any) -> None:
        if raw.get("issues") is None:
            raw["issues"] = []
        issues = raw["issues"]
        project = raw["project"]
        number = _next_number([str(i.get("key")) for i in issues], rf"{project}-(\d+)")
        key = f"{project}-{number}"
        issues.append(
            {
                "key": key,
                "type": type_,
                "parent" if type_ == "subtask" else "epic": link,
                "title": title,
                "status": "todo",
                "size": size,
                "energy": energy,
                "rank": _next_rank(issues, "todo"),
            }
        )
        added.append(key)

    return _rewrite(path, change), added[0]


def update_project(
    path: Path,
    budget: dict[PeriodKind, float],
    new_epic: tuple[str, date, date, float] | None,
) -> Backlog:
    """Set the weekly budget and optionally add an epic (title, start, end, hours)."""

    def change(raw: Any) -> None:
        for kind, hours in budget.items():
            raw["budget"][kind] = int(hours) if hours.is_integer() else hours
        if new_epic is None:
            return
        if raw.get("epics") is None:
            raw["epics"] = []
        epics = raw["epics"]
        project = raw["project"]
        number = _next_number([str(e.get("key")) for e in epics], rf"{project}-E(\d+)")
        title, start, end, hours = new_epic
        epics.append(
            {
                "key": f"{project}-E{number}",
                "title": title,
                "start": start,
                "end": end,
                "hours": int(hours) if hours.is_integer() else hours,
            }
        )

    return _rewrite(path, change)


def _describe(detail: Any, raw: Any) -> list[str]:
    """Turn ('issues', 1, 'status') into 'issues › UD-32 › status'."""
    parts: list[str] = []
    node = raw
    for part in detail["loc"]:
        try:
            node = node[part]
        except KeyError, IndexError, TypeError:
            node = None
        if isinstance(part, int) and isinstance(node, dict) and "key" in node:
            parts.append(str(node["key"]))
        else:
            parts.append(str(part))
    prefix = f"{' › '.join(parts)}: " if parts else ""
    messages = detail["msg"].removeprefix("Value error, ").split("; ")
    return [f"  {prefix}{message}" for message in messages]


def suggest_key(name: str) -> str:
    """Derive a project key from a folder name: 'up-down' -> 'UPDOWN'."""
    letters = re.sub(r"[^A-Za-z0-9]", "", name).upper().lstrip("0123456789")
    return letters[:10] or "PROJ"


def ensure_no_backlog(path: Path) -> None:
    if path.exists():
        raise BacklogError(f"{path} already exists, not overwriting it.")


def create_backlog(path: Path, project: str, today: date) -> None:
    ensure_no_backlog(path)
    if not re.fullmatch(PROJECT_KEY, project):
        raise BacklogError(
            f"{project!r} is not a valid project key: 2-10 capital letters or digits,"
            " starting with a letter (e.g. UD)."
        )
    starter = STARTER.format(key=project, start=today, end=today + timedelta(weeks=4))
    path.write_text(starter, encoding="utf-8")


STARTER = """\
# Backlog for lotse. Edit by hand or in the Board tab.
project: {key}

# Planned hours per week, by period.
budget:
  semester: 5
  exams: 1
  break: 10

# Weeks outside these periods count as "semester".
periods: []
#  - {{kind: exams, start: 2027-01-25, end: 2027-02-14}}

epics:
  - key: {key}-E1
    title: First milestone
    start: {start}
    end: {end}
    hours: 10

# type: story | task | subtask | bug       status: todo | in_progress | done | blocked
# size: S (~20 min) | M (~90 min) | L (too big, split it)   energy: light | deep
# A subtask needs a parent, everything else an epic. Blocked needs a blocked_reason.
issues:
  - key: {key}-1
    type: task
    epic: {key}-E1
    title: Describe the first small step
    status: todo
    size: S
    energy: light
    rank: 1
"""
