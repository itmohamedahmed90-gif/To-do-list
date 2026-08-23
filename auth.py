"""Authentication gate and login UI for the To-Do List application."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

import auth_context
import user_repository as users


def init_auth() -> None:
    """Initialize auth storage and session defaults."""
    users.init_user_store()
    st.session_state.setdefault("authenticated", False)
    st.session_state.setdefault("user_id", None)
    st.session_state.setdefault("username", "")


def is_authenticated() -> bool:
    """Return True when the current session belongs to a signed-in user."""
    return bool(st.session_state.get("authenticated") and st.session_state.get("user_id"))


def _login(user_id: int, username: str) -> None:
    """Persist authenticated session state for the active user."""
    st.session_state.authenticated = True
    st.session_state.user_id = user_id
    st.session_state.username = username
    auth_context.set_user_id(user_id)

    if users.get_user_count() == 1:
        users.claim_orphan_tasks(user_id)

    # Clear task cache so the next app load pulls this user's data
    st.session_state.pop("tasks", None)


def _logout() -> None:
    """Clear authentication and in-memory task state."""
    st.session_state.authenticated = False
    st.session_state.user_id = None
    st.session_state.username = ""
    auth_context.set_user_id(None)

    for key in (
        "tasks",
        "new_task",
        "new_task_priority",
        "editing_task_index",
        "editing_task_text",
    ):
        st.session_state.pop(key, None)


def _attempt_login() -> None:
    """Validate login form input and sign the user in."""
    user = users.authenticate_user(
        st.session_state.auth_login_username,
        st.session_state.auth_login_password,
    )
    if user is None:
        st.session_state.auth_message = ("error", "Invalid username or password.")
        return

    _login(user["id"], user["username"])
    st.session_state.auth_message = None


def _attempt_register() -> None:
    """Create a new account from the registration form."""
    success, message = users.create_user(
        st.session_state.auth_register_username,
        st.session_state.auth_register_password,
    )
    st.session_state.auth_message = ("success" if success else "error", message)
    if success:
        st.session_state.auth_register_password = ""


def render_auth_page() -> None:
    """Render the standalone login and registration screen."""
    st.title("Sign In")
    st.caption("Sign in to access your personal to-do list.")

    message = st.session_state.get("auth_message")
    if message:
        level, text = message
        if level == "error":
            st.error(text)
        else:
            st.success(text)

    login_tab, register_tab = st.tabs(["Login", "Register"])

    with login_tab:
        st.text_input("Username", key="auth_login_username")
        st.text_input("Password", type="password", key="auth_login_password")
        st.button("Sign In", on_click=_attempt_login, type="primary", use_container_width=True)

    with register_tab:
        st.text_input("Username", key="auth_register_username")
        st.text_input("Password", type="password", key="auth_register_password")
        st.button(
            "Create Account",
            on_click=_attempt_register,
            use_container_width=True,
        )


def render_logout_control() -> None:
    """Show a sidebar control for signing out."""
    with st.sidebar:
        st.markdown(f"Signed in as **{st.session_state.username}**")
        st.button("Sign Out", on_click=_logout, use_container_width=True)


def run_with_auth(app_main: Callable[[], None]) -> None:
    """Run the app only after the user has authenticated."""
    init_auth()

    if not is_authenticated():
        st.set_page_config(page_title="To-Do List", page_icon="✅", layout="centered")
        render_auth_page()
        return

    auth_context.set_user_id(st.session_state.user_id)
    app_main()
    render_logout_control()
