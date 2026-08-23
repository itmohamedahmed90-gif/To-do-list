"""Lightweight Streamlit To-Do List with local SQLite persistence."""

from __future__ import annotations

import html
from datetime import date, datetime
from typing import Literal, TypedDict, cast

import streamlit as st

import auth
import database as db

Priority = Literal["High", "Medium", "Low"]

PRIORITY_LABELS: dict[Priority, str] = {
    "High": "High 🔴",
    "Medium": "Medium 🟡",
    "Low": "Low 🟢",
}
PRIORITY_ORDER: dict[Priority, int] = {"High": 0, "Medium": 1, "Low": 2}
DEFAULT_PRIORITY: Priority = "Medium"


class Task(TypedDict):
    description: str
    completed: bool
    priority: Priority
    completed_at: str | None


def load_tasks() -> list[Task]:
    """Load tasks from SQLite into session state."""
    return cast(list[Task], db.load_tasks())


def save_tasks() -> None:
    """Write the current in-memory task list to SQLite."""
    db.save_tasks(st.session_state.tasks)


def init_session_state() -> None:
    """Initialize session state, loading persisted tasks on first load."""
    if "tasks" not in st.session_state:
        st.session_state.tasks = load_tasks()

    st.session_state.setdefault("new_task", "")
    st.session_state.setdefault("new_task_priority", DEFAULT_PRIORITY)
    st.session_state.setdefault("editing_task_index", None)
    st.session_state.setdefault("editing_task_text", "")


def handle_edit_query_param() -> None:
    """Open edit mode when a task description is double-clicked."""
    edit_task = st.query_params.get("edit_task")
    if edit_task is None:
        return

    try:
        index = int(edit_task)
        if 0 <= index < len(st.session_state.tasks):
            start_editing(index)
    except ValueError:
        pass

    del st.query_params["edit_task"]


def start_editing(index: int) -> None:
    """Enter edit mode for the task at the given index."""
    st.session_state.editing_task_index = index
    st.session_state.editing_task_text = st.session_state.tasks[index]["description"]


def cancel_editing() -> None:
    """Leave edit mode without saving changes."""
    st.session_state.editing_task_index = None
    st.session_state.editing_task_text = ""


def save_editing() -> None:
    """Save the edited description and leave edit mode."""
    index = st.session_state.editing_task_index
    if index is None:
        return

    description = st.session_state.editing_task_text.strip()
    if description:
        st.session_state.tasks[index]["description"] = description
        save_tasks()

    st.session_state.editing_task_index = None
    st.session_state.editing_task_text = ""


def add_task() -> None:
    """Append a new active task, persist to disk, and clear the input field."""
    description = st.session_state.new_task.strip()
    if not description:
        return

    task: Task = {
        "description": description,
        "completed": False,
        "priority": st.session_state.new_task_priority,
        "completed_at": None,
    }
    st.session_state.tasks.append(task)
    save_tasks()
    # Reset widget-bound input so the field clears after adding
    st.session_state.new_task = ""


def set_task_completed(index: int, *, completed: bool) -> None:
    """Update completion status for the task at the given index."""
    task = st.session_state.tasks[index]
    task["completed"] = completed
    # Record when a task was finished so daily progress can be calculated
    task["completed_at"] = datetime.now().isoformat(timespec="seconds") if completed else None
    save_tasks()


def was_completed_today(task: Task, *, today: date | None = None) -> bool:
    """Return True if the task was marked complete on the given date."""
    if not task["completed"] or not task.get("completed_at"):
        return False

    today = today or date.today()
    try:
        return datetime.fromisoformat(task["completed_at"]).date() == today
    except ValueError:
        return False


def get_today_progress(tasks: list[Task]) -> tuple[int, int, float]:
    """Return completed today, total relevant today, and completion ratio."""
    today = date.today()
    completed_today = sum(1 for task in tasks if was_completed_today(task, today=today))
    total_today = sum(
        1 for task in tasks if not task["completed"] or was_completed_today(task, today=today)
    )
    ratio = completed_today / total_today if total_today else 0.0
    return completed_today, total_today, ratio


def render_progress_bar() -> None:
    """Show today's completion progress at the top of the app."""
    completed_today, total_today, ratio = get_today_progress(st.session_state.tasks)
    percent = int(ratio * 100)

    st.progress(ratio, text=f"Today's progress: {percent}%")
    if total_today:
        st.caption(f"{completed_today} of {total_today} tasks completed today")
    else:
        st.caption("Add a task to start tracking today's progress")


def clear_completed_tasks() -> None:
    """Remove all completed tasks from the list and persist the change."""
    st.session_state.tasks = [
        task for task in st.session_state.tasks if not task["completed"]
    ]
    save_tasks()


def render_input_section() -> None:
    """Render the task input field, priority dropdown, and add button."""
    st.subheader("Add a Task")
    col_input, col_priority, col_button = st.columns([3, 1, 1])

    with col_input:
        st.text_input(
            "New task",
            placeholder="What do you need to do?",
            key="new_task",
            label_visibility="collapsed",
        )

    with col_priority:
        st.selectbox(
            "Priority",
            options=list(PRIORITY_LABELS.keys()),
            format_func=lambda value: PRIORITY_LABELS[value],
            key="new_task_priority",
            label_visibility="collapsed",
        )

    with col_button:
        st.button("Add Task", on_click=add_task, use_container_width=True)


def render_task_description(index: int, task: Task) -> None:
    """Render a task description; double-click opens edit mode."""
    label = f"{PRIORITY_LABELS[task['priority']]} — {task['description']}"
    safe_label = html.escape(label)
    st.html(
        f"""
        <div
            id="task-desc-{index}"
            title="Double-click to edit"
            style="padding: 0.45rem 0; cursor: pointer; user-select: none; line-height: 1.4;"
        >
            {safe_label}
        </div>
        <script>
            document.getElementById("task-desc-{index}").addEventListener(
                "dblclick",
                () => {{
                    const url = new URL(window.location.href);
                    url.searchParams.set("edit_task", "{index}");
                    window.location.assign(url.toString());
                }}
            );
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def render_task_row(index: int, task: Task, *, completed: bool, tab_prefix: str) -> None:
    """Render a single task row with complete, edit, and save/cancel actions."""
    if st.session_state.editing_task_index == index:
        st.text_input(
            "Edit task",
            key="editing_task_text",
            label_visibility="collapsed",
            placeholder="Update task description",
        )
        save_col, cancel_col = st.columns(2)
        with save_col:
            st.button(
                "Save",
                key=f"save_{tab_prefix}_{index}",
                on_click=save_editing,
                use_container_width=True,
                type="primary",
            )
        with cancel_col:
            st.button(
                "Cancel",
                key=f"cancel_{tab_prefix}_{index}",
                on_click=cancel_editing,
                use_container_width=True,
            )
        return

    check_col, desc_col, edit_col = st.columns([0.6, 4.4, 0.8])

    with check_col:
        st.checkbox(
            "Complete task",
            value=completed,
            key=f"{tab_prefix}_{index}",
            label_visibility="collapsed",
            on_change=set_task_completed,
            kwargs={"index": index, "completed": not completed},
        )

    with desc_col:
        render_task_description(index, task)

    with edit_col:
        st.button(
            "Edit",
            key=f"edit_{tab_prefix}_{index}",
            on_click=start_editing,
            args=(index,),
            use_container_width=True,
        )


def render_active_tasks() -> None:
    """Display incomplete tasks with checkboxes to mark them done."""
    active = [
        (index, task)
        for index, task in enumerate(st.session_state.tasks)
        if not task["completed"]
    ]
    # High priority tasks appear first, then Medium, then Low
    active.sort(key=lambda item: PRIORITY_ORDER[item[1]["priority"]])

    if not active:
        st.info("No active tasks! Add one above to get started.")
        return

    for index, task in active:
        render_task_row(index, task, completed=False, tab_prefix="active")


def render_completed_tasks() -> None:
    """Display completed tasks with checkboxes to move them back to active."""
    completed = [
        (index, task)
        for index, task in enumerate(st.session_state.tasks)
        if task["completed"]
    ]

    if not completed:
        st.info("No completed tasks yet.")
        return

    for index, task in completed:
        render_task_row(index, task, completed=True, tab_prefix="completed")

    st.button(
        "Clear All Completed Tasks",
        on_click=clear_completed_tasks,
        type="secondary",
    )


def main() -> None:
    st.set_page_config(page_title="To-Do List", page_icon="✅", layout="centered")

    st.title("To-Do List")
    st.caption(
        "Tasks are saved locally in a SQLite database. Double-click a description or use Edit to fix typos."
    )

    init_session_state()
    handle_edit_query_param()
    render_progress_bar()
    render_input_section()

    active_tab, completed_tab = st.tabs(["Active Tasks", "Completed Tasks"])

    with active_tab:
        render_active_tasks()

    with completed_tab:
        render_completed_tasks()


auth.run_with_auth(main)
