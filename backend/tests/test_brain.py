from __future__ import annotations

import asyncio

from app import search, weather
from app.brain import brain


def run(coro):
    return asyncio.run(coro)


def fake_weather(city: str):
    async def _fake(_city: str):
        return {
            "city": _city,
            "resolved_name": _city,
            "country": "India",
            "live": True,
            "reason": "",
            "current": {"temp": 31, "feels_like": 34, "code": 2, "desc_en": "partly cloudy", "desc_ta": "பகுதி மேகமூட்டம்"},
            "today": {"high": 33, "low": 26, "rain": 45, "desc_en": "partly cloudy", "desc_ta": "பகுதி மேகமூட்டம்"},
            "evening_rain": 45,
            "tomorrow": {"high": 32, "low": 27, "rain": 60, "desc_en": "rain", "desc_ta": "மழை"},
        }

    return _fake


def test_greeting(database):
    result = run(brain.process("Vanakkam VEGA"))
    assert result.intent == "greeting"
    assert "VEGA" in result.reply


def test_identity_uses_vega_name(database):
    result = run(brain.process("What is your name?"))
    assert result.intent == "capabilities"
    assert "VEGA" in result.reply


def test_system_open_tamil(database, monkeypatch):
    from app import system_control

    monkeypatch.setattr(
        system_control,
        "launch",
        lambda target: {"target": target, "label": "Google Chrome"},
    )
    result = run(brain.process("Chrome-ஐ திற"))
    assert result.intent == "system_open"
    assert "Google Chrome" in result.reply


def test_task_flow(database):
    added = run(brain.process("Add a task to submit AI assignment tomorrow at 5 PM"))
    assert added.intent == "task_add"
    assert added.actions and added.actions[0]["type"] == "task_created"

    listing = run(brain.process("Tomorrow என்ன tasks இருக்குனு சொல்லு"))
    assert listing.intent == "task_list"
    assert "AI assignment" in listing.reply

    completed = run(brain.process("Complete the AI assignment task"))
    assert completed.intent == "task_complete"
    assert "✓" in completed.reply


def test_memory_flow(database):
    update = run(brain.process("My name is Karthik"))
    assert update.intent == "memory_update"
    assert "Karthik" in update.reply

    summary = run(brain.process("What do you know about me?"))
    assert summary.intent == "memory_query"
    assert "Karthik" in summary.reply


def test_weather_mixed(database, monkeypatch):
    monkeypatch.setattr(weather, "get_weather", fake_weather("Chennai"))
    result = run(brain.process("VEGA, இன்று Chennai weather எப்படி இருக்கு?"))
    assert result.intent == "weather"
    assert "31°C" in result.reply
    assert "45%" in result.reply


def test_roadmap_offline(database):
    result = run(brain.process("AI Engineer ஆகணும். Give me a roadmap."))
    assert result.intent == "roadmap"
    assert "Phase 1" in result.reply
    assert "AI Engineer" in result.reply


def test_search_with_sources(database, monkeypatch):
    async def fake_search(query: str):
        return {
            "provider": "test",
            "ok": True,
            "answer": "",
            "results": [
                {"title": "AI news roundup", "url": "https://example.com/ai", "snippet": "New models released this week."},
            ],
        }

    monkeypatch.setattr(search, "search_web", fake_search)
    result = run(brain.process("Latest AI news சொல்லு"))
    assert result.intent == "search"
    assert result.sources
    assert "AI news roundup" in result.reply
