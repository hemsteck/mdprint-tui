"""Item 235: project and GTD planner generator."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


def _priority(value):
    return {
        "high": "High",
        "h": "High",
        "medium": "Medium",
        "m": "Medium",
        "low": "Low",
        "l": "Low",
    }.get(str(value or "").lower(), "Medium")


def normalize_tasks(tasks):
    result = []
    for index, task in enumerate(tasks or []):
        if isinstance(task, str):
            task = {"title": task}
        result.append(
            {
                "id": task.get("id", f"T{index + 1}"),
                "title": str(task.get("title", task.get("name", "Untitled task"))),
                "status": str(task.get("status", "todo")),
                "priority": _priority(task.get("priority", "medium")),
                "due": str(task.get("due", "")),
                "owner": str(task.get("owner", "")),
                "notes": str(task.get("notes", "")),
            }
        )
    return result


def normalize_milestones(milestones):
    result = []
    for index, item in enumerate(milestones or []):
        if isinstance(item, str):
            item = {"name": item}
        result.append(
            {
                "name": str(item.get("name", item.get("title", f"Milestone {index + 1}"))),
                "date": str(item.get("date", "")),
                "status": str(item.get("status", "planned")),
                "owner": str(item.get("owner", "")),
                "notes": str(item.get("notes", "")),
            }
        )
    return result


def _binding_meta(binding):
    binding = binding or {}
    return {
        "binding_edge": binding.get("edge", "left"),
        "duplex": bool(binding.get("duplex", True)),
        "gutter_mm": float(binding.get("gutter_mm", 12.0)),
    }


def kanban_lines(tasks, columns=None):
    columns = list(columns or ["inbox", "todo", "doing", "waiting", "done"])
    lines = []
    grouped = {column: [] for column in columns}
    for task in tasks:
        status = task["status"].lower()
        if status not in grouped:
            grouped[status] = []
            columns.append(status)
        grouped[status].append(task)
    lines.append("| " + " | ".join(column.replace("_", " ").title() for column in columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    height = max([len(grouped[column]) for column in columns] + [1])
    for row in range(height):
        cells = []
        for column in columns:
            items = grouped[column]
            if row < len(items):
                task = items[row]
                label = f"{task['id']} · {task['title']}"
                if task["priority"] == "High":
                    label = "**High** · " + label
                if task["due"]:
                    label += f" (due {task['due']})"
                if task["owner"]:
                    label += f" · @{task['owner']}"
                cells.append(label)
            else:
                cells.append("")
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def generate_project_planner(
    project="Project",
    *,
    owner="",
    start_date="",
    due_date="",
    vision="",
    goals=None,
    milestones=None,
    tasks=None,
    kanban_columns=None,
    weeks=4,
    meeting_count=2,
    review_count=2,
    include_brief=True,
    include_inbox=True,
    include_index=True,
    dividers=True,
    binding=None,
):
    """Generate a printable project/GTD planner with briefs, boards, meetings and reviews."""
    tasks = normalize_tasks(tasks)
    milestones = normalize_milestones(milestones)
    goals = list(goals or [])
    binding_meta = _binding_meta(binding)
    base_date = dt.date.today()
    if start_date:
        base_date = dt.date.fromisoformat(str(start_date))
    due_date = str(due_date or "")
    sections = []
    if include_index:
        index_lines = [f"# {project} · GTD planner", "", "## Contents", ""]
        section_titles = []
        if include_brief:
            section_titles.append("Project brief")
        if include_inbox:
            section_titles.append("Inbox capture")
        section_titles += [
            "Task list & Kanban board",
            "Milestones & timeline",
            "Meeting notes",
            "Weekly reviews",
        ]
        if dividers:
            section_titles += ["Section dividers"]
        for number, label in enumerate(section_titles, 1):
            index_lines.append(f"{number}. {label}")
        index_lines += [
            "",
            f"Owner: {owner or '—'} · Start: {start_date or '—'} · Due: {due_date or '—'}",
            "",
        ]
        sections.append(index_lines)
    if include_brief:
        sections.append(
            [
                f"## Project brief · {project}",
                "",
                f"**Owner:** {owner or '________'}  ",
                f"**Start:** {start_date or '________'}  ",
                f"**Target due:** {due_date or '________'}",
                "",
                "### Vision",
                "",
                vision or "Describe the outcome this project creates.",
                "",
                "### Goals / success criteria",
                "",
            ]
            + [f"- [ ] {goal}" for goal in (goals or ["Goal 1", "Goal 2", "Goal 3"])]
            + [
                "",
                "### Stakeholders & constraints",
                "",
                "- ",
                "- ",
                "",
                "### Risks & mitigations",
                "",
                "| Risk | Impact | Mitigation |",
                "| --- | --- | --- |",
                "|  |  |  |",
                "|  |  |  |",
                "",
            ]
        )
    if include_inbox:
        sections.append(
            [
                "## Inbox capture",
                "",
                "Quick capture — process into tasks, projects or references.",
                "",
                "| Date | Capture | Next action? |",
                "| --- | --- | --- |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "",
                "## Waiting for",
                "",
                "| Person / team | What | Follow-up date |",
                "| --- | --- | --- |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "",
            ]
        )
    task_lines = [
        "## Task list",
        "",
        "| ID | Task | Status | Priority | Due | Owner |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for task in tasks or normalize_tasks(
        ["Clarify project scope", "Plan next actions", "Review progress"]
    ):
        task_lines.append(
            f"| {task['id']} | {task['title']} | {task['status']} | {task['priority']} | {task['due']} | {task['owner']} |"
        )
    task_lines += ["", "## Kanban board", ""] + kanban_lines(
        tasks or normalize_tasks(["Clarify project scope", "Plan next actions", "Review progress"]),
        kanban_columns,
    )
    sections.append(task_lines)
    ms_lines = [
        "## Milestones & timeline",
        "",
        "| Milestone | Target date | Status | Owner | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for milestone in milestones or [
        {"name": "Kick-off", "date": start_date, "status": "planned", "owner": owner, "notes": ""},
        {"name": "Completion", "date": due_date, "status": "planned", "owner": owner, "notes": ""},
    ]:
        ms_lines.append(
            f"| {milestone['name']} | {milestone['date']} | {milestone['status']} | {milestone['owner']} | {milestone['notes']} |"
        )
    ms_lines += ["", "### Timeline bars", ""]
    for index, milestone in enumerate(milestones, 1):
        ms_lines.append(
            f"{index}. {milestone['name']} · {milestone['date'] or 'date TBD'} · [{milestone['status']}]"
        )
    sections.append(ms_lines)
    for meeting in range(1, int(meeting_count) + 1):
        sections.append(
            [
                f"## Meeting notes · {meeting}",
                "",
                f"**Date:** ________ · **Project:** {project} · **Attendees:** ________",
                "",
                "### Agenda",
                "1. ",
                "2. ",
                "3. ",
                "",
                "### Decisions",
                "- ",
                "",
                "### Action items",
                "| Action | Owner | Due |",
                "| --- | --- | --- |",
                "|  |  |  |",
                "|  |  |  |",
                "|  |  |  |",
                "",
            ]
        )
    for review in range(1, int(review_count) + 1):
        week_date = base_date + dt.timedelta(days=7 * review)
        sections.append(
            [
                f"## Weekly review · week {review} ({week_date.isoformat()})",
                "",
                "### Wins & progress",
                "- ",
                "- ",
                "",
                "### Stuck / waiting",
                "- ",
                "- ",
                "",
                "### Next week priorities",
                "1. ",
                "2. ",
                "3. ",
                "",
                "### Clear inbox & calendars",
                "- [ ] Inbox processed",
                "- [ ] Calendar reviewed",
                "- [ ] Next actions chosen",
                "",
            ]
        )
    if dividers:
        labels = ["Brief", "Inbox", "Tasks", "Milestones", "Meetings", "Reviews"]
        sections.append(
            ["# Section dividers", ""]
            + [f"## {label}\n\n```pagebreak\n\n# ▼ {label}" for label in labels]
        )
    lines = []
    for index, section in enumerate(sections):
        if index:
            lines += ["```pagebreak", ""]
        lines.extend(section)
        lines.append("")
    meta = {
        "project": project,
        "owner": owner,
        "start_date": start_date,
        "due_date": due_date,
        "tasks": len(tasks),
        "milestones": len(milestones),
        "pages": len(sections),
        "binding": binding_meta,
        "sections": len(sections),
    }
    return {"markdown": "\n".join(lines).rstrip() + "\n", "metadata": meta}


def write_project_planner(result, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result["markdown"], encoding="utf-8")
    job = {
        "inputs": [str(path)],
        "content": {"page_breaks": True},
        "sheet": {"paper": "A4"},
        "metadata": result["metadata"],
    }
    (path.with_suffix(".job.json")).write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    return {
        "markdown": str(path),
        "job": str(path.with_suffix(".job.json")),
        "pages": result["metadata"]["pages"],
    }


__all__ = [
    "generate_project_planner",
    "kanban_lines",
    "normalize_milestones",
    "normalize_tasks",
    "write_project_planner",
]
