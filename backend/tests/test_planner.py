from __future__ import annotations

from datetime import datetime, timedelta

from app import planner


def test_parse_relative_due():
    now = datetime(2026, 12, 16, 9, 0)
    due = planner.parse_due("tomorrow at 10 am", now=now)
    assert due == (now + timedelta(days=1)).replace(hour=10, minute=0).isoformat(timespec="minutes")


def test_parse_tamil_due():
    now = datetime(2026, 12, 16, 9, 0)
    due = planner.parse_due("நாளை மாலை 5 மணிக்கு", now=now)
    assert due == (now + timedelta(days=1)).replace(hour=17, minute=0).isoformat(timespec="minutes")


def test_clean_title():
    title = planner.clean_task_title("Tomorrow 10 AM project review task add pannu")
    assert "project review" in title.lower()
    assert "tomorrow" not in title.lower()


def test_task_crud(database):
    task = planner.add_task("Submit AI assignment", due_at="2026-12-17T17:00", priority="high")
    assert task["status"] == "todo"

    tasks = planner.list_tasks(status="open")
    assert len(tasks) == 1

    completed = planner.complete_task(task["id"])
    assert completed is not None and completed["status"] == "done"
    assert planner.list_tasks(status="open") == []

    assert planner.delete_task(task["id"]) is True
    assert planner.get_task(task["id"]) is None


def test_find_open_task_by_name(database):
    planner.add_task("Project review")
    planner.add_task("Buy groceries")

    found = planner.find_open_task("complete the project review")
    assert found is not None
    assert found["title"] == "Project review"
