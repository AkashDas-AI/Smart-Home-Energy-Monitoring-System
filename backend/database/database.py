"""SQLite path configuration and connection management foundation (Phase 9 Task 2).

Uses Python's built-in ``sqlite3`` module. Importing this module never creates
a database file or mutates the filesystem.

Ownership model:
    Callers (future storage coordinator / repositories) own connection
    lifetime and transaction boundaries via ``managed_connection()``. Do not
    share a single SQLite connection across threads.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

DB_PATH_ENV_VAR = "SQLITE_DB_PATH"
DEFAULT_DB_RELATIVE_PATH = Path("data") / "energy_monitoring.db"
DEFAULT_TIMEOUT_S = 5.0
DEFAULT_BUSY_TIMEOUT_MS = 5000

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class DatabaseError(RuntimeError):
    """Raised when SQLite configuration, migration, or initialization fails."""


def resolve_database_path(
    db_path: str | Path | None = None,
    *,
    project_root: Path | None = None,
) -> Path:
    """Resolve and validate the SQLite database file path.

    - If ``db_path`` is ``None``, reads ``SQLITE_DB_PATH`` from the environment.
    - Falls back to ``<project_root>/data/energy_monitoring.db`` when unset/empty.
    - Relative paths are resolved against ``project_root`` (never an arbitrary CWD).
    """
    raw: str | Path | None = db_path
    if raw is None:
        env_val = os.environ.get(DB_PATH_ENV_VAR)
        raw = env_val.strip() if env_val and env_val.strip() else DEFAULT_DB_RELATIVE_PATH

    if isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned or "\x00" in cleaned:
            raise DatabaseError("Database path must be a non-empty valid file path")
        if cleaned == ":memory:":
            raise DatabaseError(
                "In-memory ':memory:' path is not a file path; pass it directly to connect_sqlite()"
            )
        candidate = Path(cleaned)
    elif isinstance(raw, Path):
        if not str(raw).strip() or "\x00" in str(raw):
            raise DatabaseError("Database path must be a non-empty valid file path")
        candidate = raw
    else:
        raise DatabaseError("Database path must be a string, pathlib.Path, or None")

    root = project_root.resolve() if project_root is not None else _PROJECT_ROOT
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()

    if resolved.exists() and resolved.is_dir():
        raise DatabaseError("Configured database path points to a directory, not a file")

    return resolved


def connect_sqlite(
    db_path: str | Path | None = None,
    *,
    project_root: Path | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    enable_wal: bool = True,
    create_parent: bool = False,
) -> sqlite3.Connection:
    """Open a configured SQLite connection with foreign keys and busy timeout enabled."""
    if timeout_s <= 0:
        raise DatabaseError("timeout_s must be greater than 0")
    if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 0:
        raise DatabaseError("busy_timeout_ms must be an integer >= 0")

    is_memory = isinstance(db_path, str) and db_path.strip() == ":memory:"
    target: str | Path
    if is_memory:
        target = ":memory:"
    else:
        resolved = resolve_database_path(db_path, project_root=project_root)
        if create_parent:
            resolved.parent.mkdir(parents=True, exist_ok=True)
        target = resolved

    conn = sqlite3.connect(
        str(target),
        timeout=timeout_s,
        isolation_level=None,  # Explicit transaction control for reliable migrations
    )
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(f"PRAGMA busy_timeout = {busy_timeout_ms};")
        if enable_wal and not is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
    except sqlite3.Error as exc:
        conn.close()
        raise DatabaseError(f"Failed to configure SQLite connection: {exc}") from exc

    return conn


@contextmanager
def managed_connection(
    db_path: str | Path | None = None,
    *,
    project_root: Path | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    enable_wal: bool = True,
    create_parent: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Context manager opening and deterministically closing a SQLite connection."""
    conn = connect_sqlite(
        db_path,
        project_root=project_root,
        timeout_s=timeout_s,
        busy_timeout_ms=busy_timeout_ms,
        enable_wal=enable_wal,
        create_parent=create_parent,
    )
    try:
        yield conn
    finally:
        conn.close()
