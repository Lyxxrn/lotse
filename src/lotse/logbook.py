"""SQLite logbook of sessions."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Literal, NamedTuple

type Energy = Literal["light", "deep"]

# The schema version is the list index + 1. Only append new entries: existing
# databases have already run the old ones.
MIGRATIONS = [
    """
    CREATE TABLE sessions (
        id            INTEGER PRIMARY KEY,
        started_at    TEXT NOT NULL,
        ended_at      TEXT,
        planned_min   INTEGER NOT NULL,
        energy        TEXT NOT NULL CHECK (energy IN ('light', 'deep')),
        ticket        TEXT,
        -- A session without an end (crash, kill) is aborted, not given a guessed end.
        aborted       INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE calls (
        id            INTEGER PRIMARY KEY,
        session_id    INTEGER REFERENCES sessions (id),
        called_at     TEXT NOT NULL,
        purpose       TEXT NOT NULL,        -- what the call was for, e.g. 'brief'
        provider      TEXT NOT NULL,
        model         TEXT,
        seconds       REAL,
        cost_usd      REAL,                 -- as reported, also on the subscription
        ok            INTEGER NOT NULL,
        error         TEXT,
        factcheck_ok  INTEGER,              -- NULL when there was no reply to check
        -- How much of a model draft the user kept: 1.0 unchanged, 0.0 rewritten.
        edit_ratio    REAL
    );
    """,
]


def default_db_path() -> Path:
    return Path.home() / ".lotse" / "logbook.db"


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, script in enumerate(MIGRATIONS[current:], start=current + 1):
        # PRAGMA takes no ? placeholders; version is our own int, not user input.
        conn.executescript(f"BEGIN; {script} PRAGMA user_version = {version}; COMMIT;")


def _timestamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def start_session(
    conn: sqlite3.Connection, started_at: datetime, planned_min: int, energy: Energy
) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO sessions (started_at, planned_min, energy) VALUES (?, ?, ?)",
            (_timestamp(started_at), planned_min, energy),
        )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT did not return a row id")
    return cursor.lastrowid


def end_session(conn: sqlite3.Connection, session_id: int, ended_at: datetime) -> None:
    with conn:
        cursor = conn.execute(
            "UPDATE sessions SET ended_at = ? WHERE id = ? AND ended_at IS NULL",
            (_timestamp(ended_at), session_id),
        )
    if cursor.rowcount == 0:
        raise ValueError(f"no running session with id {session_id}")


def last_session(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, started_at, ended_at, planned_min, energy"
        " FROM sessions ORDER BY id DESC LIMIT 1"
    ).fetchone()


def last_finished_session(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """The newest session with an end, so a session that just started is skipped."""
    return conn.execute(
        "SELECT id, started_at, ended_at, planned_min, energy, ticket"
        " FROM sessions WHERE ended_at IS NOT NULL ORDER BY id DESC LIMIT 1"
    ).fetchone()


def abort_orphaned_sessions(conn: sqlite3.Connection) -> int:
    """Mark sessions that never ended as aborted and return how many there were."""
    with conn:
        cursor = conn.execute(
            "UPDATE sessions SET aborted = 1 WHERE ended_at IS NULL AND aborted = 0"
        )
    return cursor.rowcount


def log_call(
    conn: sqlite3.Connection,
    called_at: datetime,
    session_id: int | None,
    purpose: str,
    provider: str,
    *,
    model: str | None = None,
    seconds: float | None = None,
    cost_usd: float | None = None,
    error: str | None = None,
    factcheck_ok: bool | None = None,
) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO calls (session_id, called_at, purpose, provider, model,"
            " seconds, cost_usd, ok, error, factcheck_ok)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                _timestamp(called_at),
                purpose,
                provider,
                model,
                seconds,
                cost_usd,
                error is None,
                error,
                factcheck_ok,
            ),
        )
    if cursor.lastrowid is None:
        raise RuntimeError("INSERT did not return a row id")
    return cursor.lastrowid


def set_edit_ratio(conn: sqlite3.Connection, call_id: int, ratio: float) -> None:
    with conn:
        conn.execute("UPDATE calls SET edit_ratio = ? WHERE id = ?", (ratio, call_id))


def set_ticket(conn: sqlite3.Connection, session_id: int, ticket: str) -> None:
    with conn:
        conn.execute(
            "UPDATE sessions SET ticket = ? WHERE id = ?", (ticket, session_id)
        )


class FinishedSession(NamedTuple):
    start: datetime
    end: datetime
    ticket: str | None

    @property
    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600


def finished_sessions(conn: sqlite3.Connection) -> list[FinishedSession]:
    """Every session that ended normally, oldest first."""
    rows = conn.execute(
        "SELECT started_at, ended_at, ticket FROM sessions"
        " WHERE ended_at IS NOT NULL AND aborted = 0 ORDER BY id"
    ).fetchall()
    return [
        FinishedSession(
            datetime.fromisoformat(row["started_at"]),
            datetime.fromisoformat(row["ended_at"]),
            row["ticket"],
        )
        for row in rows
    ]
