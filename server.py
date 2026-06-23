"""
Task Manager MCP Server
=======================
Demonstrates all 3 MCP primitives:
  - Tools      (model-controlled): create, complete, delete, list tasks
  - Resources  (app-controlled):   expose task list + individual tasks as readable URIs
  - Prompts    (user-controlled):  pre-crafted daily planning & review templates
"""

import json
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# MCP uses stdio for communication — any stray text on stdout breaks the JSON
# protocol. Redirect all logging to stderr so the channel stays clean.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

DATA_FILE = Path("tasks/tasks.json")
DATA_FILE.parent.mkdir(exist_ok=True)

def load_tasks() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    return {}

def save_tasks(tasks: dict) -> None:
    DATA_FILE.write_text(json.dumps(tasks, indent=2))

mcp = FastMCP("Task Manager", instructions="A task manager that demonstrates MCP tools, resources, and prompts.")

# ---------------------------------------------------------------------------
# PRIMITIVE 1 — TOOLS  (model-controlled actions)
# ---------------------------------------------------------------------------

@mcp.tool()
def create_task(
    title: str,
    priority: str = "medium",
    due_date: str = "",
    notes: str = ""
) -> str:
    """
    Create a new task.

    Args:
        title:     Short description of the task (required)
        priority:  'low', 'medium', or 'high'  (default: medium)
        due_date:  Optional due date, e.g. '2025-07-01'
        notes:     Any extra context or notes
    """
    if priority not in ("low", "medium", "high"):
        return "Error: priority must be 'low', 'medium', or 'high'."

    tasks = load_tasks()
    task_id = str(uuid.uuid4())[:8]

    tasks[task_id] = {
        "id": task_id,
        "title": title,
        "priority": priority,
        "due_date": due_date,
        "notes": notes,
        "status": "pending",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "completed_at": None,
    }
    save_tasks(tasks)
    return f"Task created — ID: {task_id} | '{title}' [{priority} priority]"


@mcp.tool()
def complete_task(task_id: str) -> str:
    """
    Mark a task as completed.

    Args:
        task_id: The task ID returned when the task was created
    """
    tasks = load_tasks()
    if task_id not in tasks:
        return f"Error: no task found with ID '{task_id}'."
    if tasks[task_id]["status"] == "completed":
        return f"Task '{task_id}' is already completed."

    tasks[task_id]["status"] = "completed"
    tasks[task_id]["completed_at"] = datetime.now().isoformat(timespec="seconds")
    save_tasks(tasks)
    return f"Task '{tasks[task_id]['title']}' marked as completed."


@mcp.tool()
def delete_task(task_id: str) -> str:
    """
    Permanently delete a task.

    Args:
        task_id: The task ID to delete
    """
    tasks = load_tasks()
    if task_id not in tasks:
        return f"Error: no task found with ID '{task_id}'."

    title = tasks.pop(task_id)["title"]
    save_tasks(tasks)
    return f"Task '{title}' (ID: {task_id}) has been deleted."


@mcp.tool()
def list_tasks(filter_status: str = "all", filter_priority: str = "all") -> str:
    """
    List tasks with optional filters.

    Args:
        filter_status:   'all', 'pending', or 'completed'
        filter_priority: 'all', 'low', 'medium', or 'high'
    """
    tasks = load_tasks()
    if not tasks:
        return "No tasks found. Use create_task to add one!"

    results = []
    for task in tasks.values():
        if filter_status != "all" and task["status"] != filter_status:
            continue
        if filter_priority != "all" and task["priority"] != filter_priority:
            continue

        due = f" | due {task['due_date']}" if task["due_date"] else ""
        status_icon = "✓" if task["status"] == "completed" else "○"
        results.append(
            f"{status_icon} [{task['priority'].upper()}] {task['title']} (ID: {task['id']}){due}"
        )

    if not results:
        return f"No tasks match status='{filter_status}' priority='{filter_priority}'."
    return "\n".join(results)


@mcp.tool()
def update_task(task_id: str, title: str = "", priority: str = "", due_date: str = "", notes: str = "") -> str:
    """
    Update fields on an existing task. Pass only the fields you want to change.

    Args:
        task_id:   The task ID to update
        title:     New title (optional)
        priority:  New priority: 'low', 'medium', or 'high' (optional)
        due_date:  New due date (optional)
        notes:     New notes (optional)
    """
    tasks = load_tasks()
    if task_id not in tasks:
        return f"Error: no task found with ID '{task_id}'."

    task = tasks[task_id]
    changes = []

    if title:
        task["title"] = title
        changes.append(f"title → '{title}'")
    if priority:
        if priority not in ("low", "medium", "high"):
            return "Error: priority must be 'low', 'medium', or 'high'."
        task["priority"] = priority
        changes.append(f"priority → '{priority}'")
    if due_date:
        task["due_date"] = due_date
        changes.append(f"due_date → '{due_date}'")
    if notes:
        task["notes"] = notes
        changes.append("notes updated")

    if not changes:
        return "No changes provided — pass at least one field to update."

    save_tasks(tasks)
    return f"Task '{task_id}' updated: {', '.join(changes)}"


# ---------------------------------------------------------------------------
# PRIMITIVE 2 — RESOURCES  (app-controlled, read-only data)
# ---------------------------------------------------------------------------

@mcp.resource("tasks://all")
def get_all_tasks() -> str:
    """
    Exposes the full task list as a readable resource.
    URI: tasks://all
    """
    tasks = load_tasks()
    if not tasks:
        return "No tasks yet."
    return json.dumps(list(tasks.values()), indent=2)


@mcp.resource("tasks://summary")
def get_task_summary() -> str:
    """
    Exposes a summary report: counts by status and priority.
    URI: tasks://summary
    """
    tasks = load_tasks()
    total = len(tasks)
    pending = sum(1 for t in tasks.values() if t["status"] == "pending")
    completed = total - pending

    by_priority = {"high": 0, "medium": 0, "low": 0}
    for t in tasks.values():
        by_priority[t["priority"]] += 1

    overdue = []
    today = datetime.now().date().isoformat()
    for t in tasks.values():
        if t["due_date"] and t["due_date"] < today and t["status"] == "pending":
            overdue.append(t["title"])

    summary = {
        "total": total,
        "pending": pending,
        "completed": completed,
        "by_priority": by_priority,
        "overdue_tasks": overdue,
    }
    return json.dumps(summary, indent=2)


@mcp.resource("tasks://{task_id}")
def get_task_by_id(task_id: str) -> str:
    """
    Exposes a single task as a templated resource.
    URI: tasks://<task_id>
    """
    tasks = load_tasks()
    if task_id not in tasks:
        return json.dumps({"error": f"No task found with ID '{task_id}'"})
    return json.dumps(tasks[task_id], indent=2)


# ---------------------------------------------------------------------------
# PRIMITIVE 3 — PROMPTS  (user-controlled, pre-crafted templates)
# ---------------------------------------------------------------------------

@mcp.prompt()
def daily_planning() -> str:
    """
    A structured morning planning prompt. Reads live task data and
    asks Claude to help the user prioritise their day.
    """
    tasks = load_tasks()
    pending = [t for t in tasks.values() if t["status"] == "pending"]

    today = datetime.now().strftime("%A, %d %B %Y")
    task_lines = "\n".join(
        f"  - [{t['priority'].upper()}] {t['title']}"
        + (f" (due {t['due_date']})" if t["due_date"] else "")
        for t in pending
    ) or "  (no pending tasks)"

    return f"""Good morning! Today is {today}.

Here are your pending tasks:
{task_lines}

Please help me plan my day:
1. Which tasks should I tackle first based on priority and due dates?
2. Are there any tasks I should break down into smaller steps?
3. What's a realistic goal for today — what can I actually complete?
"""


@mcp.prompt()
def end_of_day_review() -> str:
    """
    An evening review prompt. Summarises what was completed today
    and surfaces what's still outstanding.
    """
    tasks = load_tasks()
    today = datetime.now().date().isoformat()

    completed_today = [
        t for t in tasks.values()
        if t["status"] == "completed" and (t["completed_at"] or "").startswith(today)
    ]
    still_pending = [t for t in tasks.values() if t["status"] == "pending"]

    done_lines = "\n".join(f"  ✓ {t['title']}" for t in completed_today) or "  (nothing completed today)"
    pending_lines = "\n".join(
        f"  ○ [{t['priority'].upper()}] {t['title']}" for t in still_pending
    ) or "  (all clear!)"

    return f"""End of day review — {today}

Completed today:
{done_lines}

Still pending:
{pending_lines}

Please help me reflect:
1. What did I accomplish today? Was it a productive day?
2. Are there any pending high-priority tasks I should move to tomorrow?
3. Any tasks I should drop or delegate?
"""


@mcp.prompt()
def weekly_summary() -> str:
    """
    A weekly summary prompt for team stand-ups or personal retrospectives.
    """
    tasks = load_tasks()

    completed = [t for t in tasks.values() if t["status"] == "completed"]
    pending = [t for t in tasks.values() if t["status"] == "pending"]
    high_priority = [t for t in pending if t["priority"] == "high"]

    return f"""Weekly Task Summary

Stats this week:
  - Total tasks: {len(tasks)}
  - Completed: {len(completed)}
  - Still pending: {len(pending)}
  - High-priority pending: {len(high_priority)}

High-priority items still open:
{chr(10).join(f"  ! {t['title']}" for t in high_priority) or "  (none — great work!)"}

Please give me:
1. A brief stand-up style summary (3 sentences max)
2. The top 3 priorities for next week
3. Any patterns you notice in what's getting done vs. what's being deferred
"""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()