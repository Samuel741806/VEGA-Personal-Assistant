"""Persistent user memory: profile fields plus free-form facts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .db import connect, now_iso, row_to_dict, rows_to_dicts

NAME_RE = re.compile(
    r"\b(?:(?:my\s+name\s+is)|(?:call\s+me)|(?:i'?m\s+called))\s+"
    r"([A-Za-z][A-Za-z .'’-]{1,40})",
    re.IGNORECASE,
)
TAMIL_NAME_RE = re.compile(r"(?:என்\s+பேர்|என்னோட\s+பேர்)\s*([\u0B80-\u0BFF ]{2,40})")
TANGLISH_NAME_RE = re.compile(r"\b(?:en\s+peru|en\s+peyar)\s+([A-Za-z][A-Za-z .'’-]{1,40})", re.IGNORECASE)

GOAL_RE = re.compile(
    r"\b(?:i\s+(?:want|would\s+like|plan|hope)\s+to\s+(?:become|be)|my\s+goal\s+is(?:\s+to\s+become|\s+to\s+be)?|"
    r"i'?m\s+aiming\s+to\s+(?:become|be))\s+(.+?)(?:[.!?]|$)",
    re.IGNORECASE,
)
TAMIL_GOAL_RE = re.compile(r"(.{2,60}?)\s+ஆக\s*(?:ணும்|வேண்டும்|விரும்புகிறேன்)")
TANGLISH_GOAL_RE = re.compile(r"(.{2,60}?)\s+(?:aaganum|aaganum|aaga\s+venum)\b", re.IGNORECASE)

CITY_RE = re.compile(
    r"\b(?:i\s+(?:live|am\s+based)\s+in|i'?m\s+from|i\s+am\s+from)\s+([A-Za-z][A-Za-z .'-]{1,30})",
    re.IGNORECASE,
)
TAMIL_CITY_RE = re.compile(r"நான்\s+([\u0B80-\u0BFF ]{2,30}?)(?:ல|ல்|இல்)?\s+இருந்து")

REMEMBER_RE = re.compile(
    r"\b(?:remember|note|keep\s+in\s+mind)\s+(?:that\s+|this\s*[:,-]\s*)?(.+)",
    re.IGNORECASE,
)
TAMIL_REMEMBER_RE = re.compile(r"(?:நினைவில்\s+வை(?:த்துக்கொள்|த்துக்\s+கொள்)?|நினைவூட்டு)\s*[:,-]?\s*(.+)")
PREFERENCE_RE = re.compile(r"\b(?:i\s+(?:like|love|prefer|enjoy))\s+(.+)", re.IGNORECASE)
TAMIL_PREFERENCE_RE = re.compile(r"எனக்கு\s+(.+?)\s+பிடிக்கும்")

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "what", "about",
    "know", "remember", "tell", "me", "my", "your", "have", "does", "do",
    "is", "are", "was", "were", "you", "i", "a", "an", "of", "to", "in",
}


@dataclass
class MemoryUpdate:
    handled: bool = False
    profile_updates: dict[str, str] = field(default_factory=dict)
    facts_added: list[dict[str, Any]] = field(default_factory=list)
    fact_texts: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.profile_updates or self.facts_added)


def get_profile() -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM profile").fetchall()
    profile = {row["key"]: row["value"] for row in rows}
    profile.setdefault("name", "")
    profile.setdefault("goal", "")
    profile.setdefault("city", "Chennai")
    profile.setdefault("reply_style", "auto")
    return profile


def set_profile(**updates: str) -> dict[str, str]:
    allowed = {"name", "goal", "city", "reply_style"}
    with connect() as conn:
        for key, value in updates.items():
            if key not in allowed or value is None:
                continue
            conn.execute(
                """
                INSERT INTO profile(key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value).strip(), now_iso()),
            )
    return get_profile()


def add_fact(text: str, tags: str = "") -> dict[str, Any] | None:
    text = text.strip()
    if len(text) < 3:
        return None
    with connect() as conn:
        existing = conn.execute(
            "SELECT * FROM facts WHERE lower(text) = lower(?)", (text,)
        ).fetchone()
        if existing:
            return dict(existing)
        cursor = conn.execute(
            "INSERT INTO facts(text, tags, created_at) VALUES (?, ?, ?)",
            (text, tags, now_iso()),
        )
        row = conn.execute("SELECT * FROM facts WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


def list_facts(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM facts ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return rows_to_dicts(rows)


def delete_fact(fact_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
    return cursor.rowcount > 0


def _clean_value(value: str) -> str:
    value = re.split(r"\s+(?:and|but|because)\s+|[,.;!?]", value, maxsplit=1)[0]
    return value.strip(" .'\"-")


def _clean_goal(value: str) -> str:
    value = re.split(r"[.!?\n]", value, maxsplit=1)[0].strip(" .'\"-")
    value = re.sub(r"^(?:a|an|the)\s+", "", value, flags=re.IGNORECASE)
    return value[:120]


def apply_memory(text: str) -> MemoryUpdate:
    """Extract and persist profile details / explicit memories."""
    result = MemoryUpdate()

    name = NAME_RE.search(text) or TAMIL_NAME_RE.search(text) or TANGLISH_NAME_RE.search(text)
    if name:
        value = _clean_value(name.group(1))
        if value and len(value) <= 40:
            result.profile_updates["name"] = value

    goal = GOAL_RE.search(text) or TAMIL_GOAL_RE.search(text) or TANGLISH_GOAL_RE.search(text)
    if goal:
        value = _clean_goal(goal.group(1))
        if value:
            result.profile_updates["goal"] = value

    city = CITY_RE.search(text) or TAMIL_CITY_RE.search(text)
    if city:
        value = re.sub(r"^(?:a|an|the)\s+", "", _clean_value(city.group(1)), flags=re.IGNORECASE)
        if value and value.lower() not in {"meeting", "meetings", "office"}:
            result.profile_updates["city"] = value

    remembered = REMEMBER_RE.search(text) or TAMIL_REMEMBER_RE.search(text)
    if remembered:
        fact_text = remembered.group(1).strip(" .")
        fact = add_fact(fact_text, tags="explicit")
        if fact:
            result.facts_added.append(fact)
            result.fact_texts.append(fact_text)
        result.handled = True

    preference = PREFERENCE_RE.search(text) or TAMIL_PREFERENCE_RE.search(text)
    if preference and not remembered:
        fact_text = preference.group(0).strip(" .")
        fact = add_fact(fact_text, tags="preference")
        if fact and fact["text"] == fact_text:
            result.facts_added.append(fact)
            result.fact_texts.append(fact_text)

    if result.profile_updates:
        set_profile(**result.profile_updates)
        result.handled = True

    return result


def search_facts(query: str, limit: int = 4) -> list[dict[str, Any]]:
    facts = list_facts(limit=100)
    if not facts:
        return []
    tokens = {
        token
        for token in re.findall(r"[\w\u0B80-\u0BFF]+", query.lower())
        if len(token) > 2 and token not in STOPWORDS
    }

    scored: list[tuple[int, dict[str, Any]]] = []
    for fact in facts:
        lower = fact["text"].lower()
        score = sum(1 for token in tokens if token in lower)
        if score:
            scored.append((score, fact))
    scored.sort(key=lambda item: (-item[0], -item[1]["id"]))
    if scored:
        return [fact for _, fact in scored[:limit]]
    return facts[: min(limit, 3)]


def memory_context(query: str) -> str:
    profile = get_profile()
    facts = search_facts(query)
    lines = [
        f"Name: {profile['name'] or 'unknown'}",
        f"Goal: {profile['goal'] or 'unknown'}",
        f"City: {profile['city'] or 'unknown'}",
        f"Preferred reply style: {profile['reply_style'] or 'auto'}",
    ]
    if facts:
        lines.append("Known facts:")
        lines.extend(f"- {fact['text']}" for fact in facts)
    return "\n".join(lines)


def summary() -> dict[str, Any]:
    profile = get_profile()
    facts = list_facts()
    return {
        "profile": profile,
        "facts": facts,
        "stats": {
            "facts": len(facts),
            "has_name": bool(profile.get("name")),
            "has_goal": bool(profile.get("goal")),
        },
    }
