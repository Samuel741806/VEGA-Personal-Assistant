"""Natural-language task planning backed by SQLite.

Understands English, Tamil and Tanglish phrasing for adding, listing and
completing tasks, including relative dates ("tomorrow", "நாளை") and times
("10 AM", "மாலை 5 மணிக்கு").
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any

from .db import connect, now_iso, row_to_dict, rows_to_dicts

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
TAMIL_WEEKDAYS = {
    "திங்கள்": 0, "திங்கட்கிழமை": 0,
    "செவ்வாய்": 1, "செவ்வாய்க்கிழமை": 1,
    "புதன்": 2, "புதன்கிழமை": 2,
    "வியாழன்": 3, "வியாழக்கிழமை": 3,
    "வெள்ளி": 4, "வெள்ளிக்கிழமை": 4,
    "சனி": 5, "சனிக்கிழமை": 5,
    "ஞாயிறு": 6, "ஞாயிற்றுக்கிழமை": 6,
}

COMPLETE_RE = re.compile(
    r"\b(?:complete|completed|finish(?:ed)?|mark(?:\s+as)?\s+done|done|close)\b"
    r"|முடிந்தது|முடிச்சிட்டேன்|முடித்துவிட்டேன்|\bmudinjidhu\b|\bmudichitten\b|\bdone\s+aachu\b",
    re.IGNORECASE,
)
LIST_RE = re.compile(
    r"\b(?:show|list|display|what|which|any|my)\b[^.!?]*\b(?:tasks?|todos?|reminders?)\b"
    r"|\b(?:tasks?|todos?|reminders?)\b[^.!?]*\b(?:enna|irukku|iruku|list|kaatu|kattu|sollu|solu|காட்டு|என்ன|இருக்கு|சொல்|சொல்லு)\b"
    r"|இன்றைய\s+டாஸ்க்|நாளைய\s+டாஸ்க்",
    re.IGNORECASE,
)
ADD_RE = re.compile(
    r"\bremind\s+me\b|\bremember\s+to\b|\bset\s+(?:a\s+)?reminder\b|\b(?:add|create|make|set|schedule)\b[^.!?]*\b(?:task|todo|reminder)\b"
    r"|\b(?:task|reminder|todo)\b[^.!?]*\b(?:add|create|set|podu|podunga|சேர்|சேருங்கள்|வையுங்கள்|வை)\b"
    r"|\b(?:task|reminder)\s+(?:add|set)\s+pannu\b"
    r"|நினைவூட்டு|நினைவில்\s+வை|ரிமைண்டர்\s+(?:வை|சேர்)|டாஸ்க்\s+(?:சேர்|கூட்டு|போடு)",
    re.IGNORECASE,
)

TASK_WORDS = ("task", "tasks", "todo", "reminder", "reminders", "டாஸ்க்", "பணி", "நினைவூட்டல்")


def _next_weekday(now: datetime, weekday: int) -> date:
    delta = (weekday - now.weekday()) % 7
    if delta == 0:
        delta = 7
    return (now + timedelta(days=delta)).date()


def _parse_time(text: str) -> time | None:
    # 10 am / 10:30 pm
    match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", text, re.IGNORECASE)
    if match:
        hour = int(match.group(1)) % 12
        minute = int(match.group(2) or 0)
        if match.group(3).lower() == "pm":
            hour += 12
        return time(hour=hour, minute=minute)

    # 24-hour clock, e.g. "at 18:30"
    match = re.search(r"\b(?:at\s+)?([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if match:
        return time(hour=int(match.group(1)), minute=int(match.group(2)))

    # Tamil / Tanglish: "மாலை 5 மணிக்கு", "kaalai 10 mani"
    match = re.search(
        r"(காலை|மாலை|இரவு|நண்பகல்|kaalai|kaalay|saayangaalam|sayangalam|maalai|iravu)?"
        r"\s*(\d{1,2})(?::(\d{2}))?\s*(?:மணி|mani|manikku)\b",
        text,
        re.IGNORECASE,
    )
    if match:
        period = (match.group(1) or "").lower()
        hour = int(match.group(2))
        minute = int(match.group(3) or 0)
        if period in {"மாலை", "saayangaalam", "sayangalam", "maalai", "இரவு", "iravu"} and hour < 12:
            hour += 12
        elif period in {"காலை", "kaalai", "kaalay"} and hour == 12:
            hour = 0
        if 0 <= hour <= 23:
            return time(hour=hour, minute=minute)

    return None


def _parse_date(text: str, now: datetime) -> tuple[date | None, bool]:
    """Return (date, explicit_time_present)."""
    lowered = text.lower()

    if re.search(r"day\s+after\s+tomorrow|நாளை\s+மறுநாள்|naalai\s+marunaal", lowered):
        return now.date() + timedelta(days=2), False
    if re.search(r"\btomorrow\b|\btmrw\b|\bnaalai\b|\bnalai\b", lowered) or "நாளை" in text:
        return now.date() + timedelta(days=1), False
    if re.search(r"\btoday\b|\binniku\b|\binnaiku\b|\bindru\b", lowered) or "இன்று" in text or "இன்னிக்கு" in text:
        return now.date(), False
    if re.search(r"\bnext\s+week\b|அடுத்த\s+வாரம்", lowered):
        return now.date() + timedelta(days=7), False

    for name, weekday in WEEKDAYS.items():
        if re.search(rf"\b(?:next\s+)?{name}\b", lowered):
            return _next_weekday(now, weekday), False
    for name, weekday in TAMIL_WEEKDAYS.items():
        if name in text:
            return _next_weekday(now, weekday), False

    match = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3))), False
        except ValueError:
            pass

    match = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", text)
    if match:
        try:
            year = int(match.group(3)) if match.group(3) else now.year
            if year < 100:
                year += 2000
            return date(year, int(match.group(2)), int(match.group(1))), False
        except ValueError:
            pass

    return None, False


def parse_due(text: str, now: datetime | None = None) -> str | None:
    """Parse a due date/time from free text into an ISO string."""
    now = now or datetime.now()
    parsed_date, _ = _parse_date(text, now)
    parsed_time = _parse_time(text)

    if parsed_date is None and parsed_time is None:
        return None

    if parsed_date is None:
        candidate = datetime.combine(now.date(), parsed_time)  # type: ignore[arg-type]
        if candidate < now - timedelta(minutes=1):
            candidate += timedelta(days=1)
        return candidate.isoformat(timespec="minutes")

    if parsed_time is None:
        return parsed_date.isoformat()

    return datetime.combine(parsed_date, parsed_time).isoformat(timespec="minutes")


def parse_scope(text: str, now: datetime | None = None) -> str:
    """Date filter for list queries: today / tomorrow / week / all."""
    now = now or datetime.now()
    lowered = text.lower()
    if re.search(r"\btomorrow\b|\bnaalai\b|\bnalai\b", lowered) or "நாளை" in text:
        return "tomorrow"
    if re.search(r"\btoday\b|\binniku\b|\bindru\b", lowered) or "இன்று" in text or "இன்னிக்கு" in text:
        return "today"
    if re.search(r"\b(?:this|next)\s+week\b|இந்த\s+வாரம்", lowered):
        return "week"
    return "all"


def wants_completed(text: str) -> bool:
    return bool(re.search(r"\bcompleted?\b|\bdone\b|\bfinished\b|முடிந்த", text, re.IGNORECASE))


def clean_task_title(text: str) -> str:
    title = text.strip()
    patterns = [
        r"^(?:please|pls|kindly)\s+",
        r"^(?:(?:hey|hi|hello|ok|okay)\s+)?vega\b[\s,!.?:;-]*",
        r"^(?:ஹே\s+|வணக்கம்\s+)?(?:வேகா|வேகன்)[\s,!.?:;-]*",
        r"^(?:can you|could you|would you)\s+",
        r"^(?:add|create|make|set|schedule)\s+(?:a\s+|an\s+|new\s+)?(?:task|todo|reminder)\s*(?:to\s+|that\s+|saying\s+|:|-)?",
        r"^(?:remind\s+me\s+(?:to|that)\s+)",
        r"^(?:remember\s+to\s+)",
        r"^(?:set\s+(?:a\s+)?reminder\s+(?:to|for|that)\s+)",
        r"^(?:task|reminder|todo)\s+(?:add|create|set)\s+pannu\s*",
        r"^(?:task|reminder)\s+(?:சேர்|போடு|வை)\s*",
        r"^(?:நினைவூட்டு\s*[:,-]?\s*)",
        r"^(?:நினைவில்\s+வை\s*[:,-]?\s*)",
        r"^(?:i\s+(?:need|have)\s+to\s+)",
    ]
    for pattern in patterns:
        title = re.sub(pattern, "", title, count=1, flags=re.IGNORECASE).strip()

    # Remove a leading date/time that describes when, not what.
    title = re.sub(
        r"^(?:for\s+)?(?:tomorrow|today|tmrw|naalai|nalai|inniku|innaiku|இன்று|இன்றைக்கு|நாளை|நாளைக்கு)"
        r"\s*[,:-]?\s*",
        "",
        title,
        flags=re.IGNORECASE,
    )
    title = re.sub(
        r"^(?:(?:காலை|மாலை)\s*)?(?:at\s+)?\d{1,2}(?::\d{2})?\s*(?:am|pm|மணிக்கு|மணி|mani)\s*[,:-]?\s*",
        "",
        title,
        flags=re.IGNORECASE,
    )
    title = re.sub(
        r"\s*(?:task|todo|reminder)\s+(?:வை|சேர்|போடு|add|set|podu|pannu)\b.*$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()

    # Drop trailing phrasing describing the due date.
    title = re.sub(
        r"\s*(?:,|—|-)?\s*(?:for\s+|on\s+|by\s+)?(?:tomorrow|today|tmrw|naalai|nalai|inniku|innaiku|இன்று|இன்றைக்கு|நாளை|நாளைக்கு)"
        r"(?:\s+(?:at|காலை|மாலை)\s*[^,.;]+)?\s*[.!]?$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    title = re.sub(
        r"\s*(?:,|—|-)?\s*(?:at|காலை|மாலை)?\s*\d{1,2}(?::\d{2})?\s*(?:am|pm|மணிக்கு|மணி|mani)\b.*$",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()
    title = re.sub(r"^(?:to\s+)", "", title, flags=re.IGNORECASE).strip(" ,.-—:")

    if len(title) > 160:
        title = title[:157].rstrip() + "…"
    return title or "New task"


def add_task(title: str, due_at: str | None = None, priority: str = "normal", notes: str = "") -> dict[str, Any]:
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks(title, notes, due_at, priority, status, created_at) VALUES (?, ?, ?, ?, 'todo', ?)",
            (title, notes, due_at, priority, now_iso()),
        )
        task_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return dict(row)  # type: ignore[arg-type]


def get_task(task_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return row_to_dict(row)


def list_tasks(scope: str = "all", status: str = "open", limit: int = 100) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    today = date.today()

    if status == "open":
        clauses.append("status = 'todo'")
    elif status == "completed":
        clauses.append("status = 'done'")

    if scope == "today":
        clauses.append("date(due_at) = date(?)")
        params.append(today.isoformat())
    elif scope == "tomorrow":
        clauses.append("date(due_at) = date(?)")
        params.append((today + timedelta(days=1)).isoformat())
    elif scope == "week":
        clauses.append("due_at IS NOT NULL AND date(due_at) BETWEEN date(?) AND date(?)")
        params.extend([today.isoformat(), (today + timedelta(days=7)).isoformat()])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    query = f"""
        SELECT * FROM tasks {where}
        ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at ASC, id DESC
        LIMIT ?
    """
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return rows_to_dicts(rows)


def update_task(
    task_id: int,
    *,
    title: str | None = None,
    due_at: str | None = None,
    priority: str | None = None,
    status: str | None = None,
) -> dict[str, Any] | None:
    sets: list[str] = []
    params: list[Any] = []
    if title is not None:
        sets.append("title = ?")
        params.append(title)
    if due_at is not None:
        sets.append("due_at = ?")
        params.append(due_at or None)
    if priority is not None:
        sets.append("priority = ?")
        params.append(priority)
    if status is not None:
        sets.append("status = ?")
        params.append(status)
        sets.append("completed_at = ?")
        params.append(now_iso() if status == "done" else None)
    if not sets:
        return get_task(task_id)
    params.append(task_id)
    with connect() as conn:
        conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return row_to_dict(row)


def complete_task(task_id: int, done: bool = True) -> dict[str, Any] | None:
    return update_task(task_id, status="done" if done else "todo")


def delete_task(task_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cursor.rowcount > 0


def find_open_task(text: str) -> dict[str, Any] | None:
    match = re.search(r"(?:#|\btask\s*)(\d+)\b", text, re.IGNORECASE)
    if match:
        task = get_task(int(match.group(1)))
        if task and task["status"] == "todo":
            return task
        return None

    open_tasks = list_tasks(status="open")
    if not open_tasks:
        return None

    words = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z']{2,}", text) if w.lower() not in {
        "the", "task", "complete", "completed", "finish", "finished", "mark", "done",
        "please", "and", "for", "that", "this", "with", "from",
    }}
    best: tuple[int, dict[str, Any]] | None = None
    for task in open_tasks:
        title_words = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z']{2,}", task["title"])}
        score = len(words & title_words)
        if score and (best is None or score > best[0]):
            best = (score, task)
    if best:
        return best[1]

    if len(open_tasks) == 1:
        return open_tasks[0]
    return None


def format_due(iso: str | None, lang: str = "en") -> str:
    if not iso:
        return ""
    try:
        if len(iso) == 10:
            parsed = datetime.fromisoformat(iso)
            has_time = False
        else:
            parsed = datetime.fromisoformat(iso)
            has_time = True
    except ValueError:
        return iso

    delta_days = (parsed.date() - date.today()).days
    labels_en = {0: "Today", 1: "Tomorrow", 2: "Day after tomorrow", -1: "Yesterday"}
    labels_ta = {0: "இன்று", 1: "நாளை", 2: "நாளை மறுநாள்", -1: "நேற்று"}
    label = (labels_ta if lang == "ta" else labels_en).get(delta_days)
    if label is None:
        label = parsed.strftime("%d %b %Y")

    if has_time:
        return f"{label} {parsed.strftime('%I:%M %p').lstrip('0')}"
    return label


def task_line(task: dict[str, Any], index: int, lang: str = "en") -> str:
    due = format_due(task.get("due_at"), lang)
    suffix = f" — {due}" if due else ""
    marker = "✓" if task["status"] == "done" else f"{index}."
    return f"{marker} {task['title']}{suffix}"
