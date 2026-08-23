"""Per-session holder for the currently authenticated user's id.

database.py reads the active user through get_user_id() so that
load_tasks()/save_tasks() can stay zero-argument functions while still
being scoped to the signed-in user. auth.py writes to this module on
login/logout via set_user_id().
"""

from __future__ import annotations

import streamlit as st

_SESSION_KEY = "_auth_context_user_id"


def set_user_id(user_id: int | None) -> None:
    """Record the active user id for the current session."""
    st.session_state[_SESSION_KEY] = user_id


def get_user_id() -> int | None:
    """Return the active user id for the current session, if any."""
    return st.session_state.get(_SESSION_KEY)
