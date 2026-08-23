"""SQLite persistence layer for the To-Do List application."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import auth_context

DB_PATH = Path(__file__).parent / "tasks.db"

VALID_PRIORITIES = {"High", "Medium", "Low"}
DEFAULT_PRIORITY = "Medium"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,
    priority TEXT NOT NULL DEFAULT 'Medium',
    completed_at TEXT,
    sort_order INTEGER NOT NULL,
    user_id INTEGER
);
"""


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection with row-friendly settings."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the tasks table, adding user_id to legacy databases if needed."""
    with get_connection() as conn:
        conn.execute(CREATE_TABLE_SQL)
        _ensure_user_id_column(conn)
        conn.commit()


def _ensure_user_id_column(conn: sqlite3.Connection) -> None:
    """Add the user_id column to a pre-existing tasks table if missing."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    if "user_id" not in columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER")


def _normalize_priority(priority: str) -> str:
    return priority if priority in VALID_PRIORITIES else DEFAULT_PRIORITY


def _row_to_task(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "description": row["description"],
        "completed": bool(row["completed"]),
        "priority": _normalize_priority(row["priority"]),
        "completed_at": row["completed_at"],
    }


def load_tasks() -> list[dict[str, Any]]:
    """Load all tasks for the current user from SQLite, preserving list order."""
    init_db()
    user_id = auth_context.get_user_id()

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT description, completed, priority, completed_at
            FROM tasks
            WHERE user_id IS ?
            ORDER BY sort_order, id
            """,
            (user_id,),
        ).fetchall()

    return [_row_to_task(row) for row in rows]


def save_tasks(tasks: list[dict[str, Any]], *, conn: sqlite3.Connection | None = None) -> None:
    """Persist the full in-memory task list for the current user to SQLite."""
    user_id = auth_context.get_user_id()

    if conn is None:
        init_db()
        with get_connection() as connection:
            _write_tasks(connection, tasks, user_id=user_id)
            connection.commit()
        return

    _write_tasks(conn, tasks, user_id=user_id)


def _write_tasks(
    conn: sqlite3.Connection,
    tasks: list[dict[str, Any]],
    *,
    user_id: int | None = None,
) -> None:
    """Replace stored tasks for the given user with the current ordered list."""
    conn.execute("DELETE FROM tasks WHERE user_id IS ?", (user_id,))

    for sort_order, task in enumerate(tasks):
        conn.execute(
            """
            INSERT INTO tasks (
                description, completed, priority, completed_at, sort_order, user_id
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                task["description"],
                int(task["completed"]),
                _normalize_priority(task.get("priority", DEFAULT_PRIORITY)),
                task.get("completed_at"),
                sort_order,
                user_id,
            ),
        )
