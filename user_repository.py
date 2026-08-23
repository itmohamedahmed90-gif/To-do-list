"""SQLite user storage for authentication."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from typing import Any

from database import DB_PATH, get_connection, init_db

CREATE_USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL
);
"""

PBKDF2_ITERATIONS = 100_000


def init_user_store() -> None:
    """Create the users table if it does not exist."""
    with get_connection() as conn:
        conn.execute(CREATE_USERS_TABLE_SQL)
        conn.commit()


def _hash_password(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return digest.hex()


def create_user(username: str, password: str) -> tuple[bool, str]:
    """Register a new user. Returns success flag and message."""
    username = username.strip()
    password = password.strip()

    if not username or not password:
        return False, "Username and password are required."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."

    salt = secrets.token_hex(16)
    password_hash = _hash_password(password, salt)

    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, salt)
                VALUES (?, ?, ?)
                """,
                (username, password_hash, salt),
            )
            conn.commit()
    except sqlite3.IntegrityError:
        return False, "That username is already taken."

    return True, "Account created. You can sign in now."


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """Validate credentials and return the user record, or None."""
    username = username.strip()
    password = password.strip()

    if not username or not password:
        return None

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, username, password_hash, salt
            FROM users
            WHERE username = ?
            """,
            (username,),
        ).fetchone()

    if row is None:
        return None

    expected_hash = _hash_password(password, row["salt"])
    if not secrets.compare_digest(expected_hash, row["password_hash"]):
        return None

    return {"id": row["id"], "username": row["username"]}


def get_user_count() -> int:
    """Return the number of registered users."""
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def claim_orphan_tasks(user_id: int) -> None:
    """Assign legacy tasks without an owner to the given user."""
    init_db()  # Ensure tasks table (and its user_id column) exist first
    with get_connection() as conn:
        conn.execute(
            "UPDATE tasks SET user_id = ? WHERE user_id IS NULL",
            (user_id,),
        )
        conn.commit()
