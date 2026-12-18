#!/usr/bin/env python3
"""Reproducible evaluation harness for VEGA's routing and language behaviour.

The harness runs a labelled corpus of English, Tamil, mixed and Tanglish
utterances through the real `VegaBrain` in demo mode (no LLM, no network),
with weather, web search and app launching mocked so the measurement isolates
the agent's own decision-making.

Each case starts from an identical seeded database, so task and memory
behaviour is deterministic and repeatable.

Usage:
    python evaluation/run_eval.py --label baseline
    python evaluation/run_eval.py --label final \
        --json evaluation/results_final.json \
        --report evaluation/report_final.md
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import platform
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

EVAL_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EVAL_DIR.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

# Keep the run hermetic: temp database, demo brain, no optional providers.
DB_PATH = EVAL_DIR / ".eval.sqlite"
os.environ["VEGA_DB_PATH"] = str(DB_PATH)
for _key in ("OPENAI_API_KEY", "TAVILY_API_KEY", "SERPER_API_KEY"):
    os.environ[_key] = ""

from app import memory, planner, search, system_control, weather  # noqa: E402
from app.brain import brain  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.language import detect_language, strip_wake_word  # noqa: E402

TAMIL_CHAR = re.compile(r"[\u0B80-\u0BFF]")
LATIN_CHAR = re.compile(r"[A-Za-z]")
STYLES = ("en", "ta", "mixed", "tanglish")
STRICT_STYLES = ("en", "ta", "mixed")


# --------------------------------------------------------------------- mocks

async def fake_weather(city: str) -> dict[str, Any]:
    city = (city or "Chennai").strip()
    temperature = {"Chennai": 31, "Madurai": 33, "Coimbatore": 27}.get(city, 29)
    return {
        "city": city,
        "resolved_name": city,
        "country": "India",
        "live": True,
        "current": {
            "temp": temperature,
            "feels_like": temperature + 2,
            "code": 2,
            "desc_en": "partly cloudy",
            "desc_ta": "பகுதி மேகமூட்டம்",
        },
        "today": {"high": temperature + 3, "low": temperature - 5, "rain": 40},
        "evening_rain": 40,
        "tomorrow": {"high": temperature + 2, "low": temperature - 6, "rain": 30},
    }


async def fake_search(query: str) -> dict[str, Any]:
    return {
        "provider": "mock",
        "answer": "",
        "ok": True,
        "results": [
            {
                "title": "AI news: a mocked result for evaluation",
                "url": "https://example.com/ai-news",
                "snippet": "Mocked snippet about artificial intelligence developments.",
            },
            {
                "title": "ChatGPT and Gemini comparison",
                "url": "https://example.com/compare",
                "snippet": "Mocked comparison of two assistants.",
            },
        ],
    }


def fake_launch(raw: str) -> dict[str, Any]:
    label = system_control.APP_LABELS.get(raw, raw)
    return {"target": raw, "label": label}


def install_mocks() -> None:
    weather.get_weather = fake_weather
    search.search_web = fake_search
    system_control.launch = fake_launch


# --------------------------------------------------------------------- state

def reset_state() -> None:
    """Return the database to the same seeded state before every case."""
    now = datetime.now()
    tomorrow = (now + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
    today = now.replace(hour=10, minute=0, second=0, microsecond=0)
    yesterday = (now - timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)

    with connect() as conn:
        for table in ("messages", "facts", "tasks", "profile"):
            conn.execute(f"DELETE FROM {table}")
        try:
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('tasks', 'facts', 'messages')")
        except Exception:
            pass

    memory.set_profile(name="Karthik", goal="AI Engineer", city="Chennai", reply_style="auto")
    planner.add_task("Submit AI assignment", due_at=tomorrow.isoformat(timespec="minutes"))
    planner.add_task("Project review", due_at=today.isoformat(timespec="minutes"))
    done = planner.add_task("Old report", due_at=yesterday.isoformat(timespec="minutes"))
    planner.complete_task(int(done["id"]))


# --------------------------------------------------------------------- metrics

def response_language_ok(style: str, reply: str) -> bool:
    tamil = bool(TAMIL_CHAR.search(reply))
    latin = bool(LATIN_CHAR.search(reply))
    if style == "en":
        return not tamil
    if style == "ta":
        return tamil
    if style == "mixed":
        return tamil and latin
    return tamil  # tanglish: any Tamil signal is acceptable


def sentence_language_ok(style: str, detected: str) -> bool:
    if style == "tanglish":
        return detected in {"ta", "mixed"}
    return detected == style


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[int(position)]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def pct(correct: int, total: int) -> float:
    return round(100.0 * correct / total, 1) if total else 0.0


def md_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


# --------------------------------------------------------------------- runner

async def run(dataset_path: Path, label: str) -> dict[str, Any]:
    raw = dataset_path.read_bytes()
    cases = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    install_mocks()
    init_db()
    if DB_PATH.exists():
        DB_PATH.unlink()
    init_db()

    results: list[dict[str, Any]] = []
    for case in cases:
        reset_state()
        text = case["text"]
        lang_for_detection = detect_language(strip_wake_word(text))
        started = time.perf_counter()
        outcome = await brain.process(text)
        latency_ms = (time.perf_counter() - started) * 1000

        expected = case.get("expect", [])
        content_ok = all(term.lower() in outcome.reply.lower() for term in expected)
        intent_ok = outcome.intent == case["intent"]
        response_ok = response_language_ok(case["style"], outcome.reply)

        results.append(
            {
                "id": case["id"],
                "style": case["style"],
                "text": text,
                "expected_intent": case["intent"],
                "actual_intent": outcome.intent,
                "intent_ok": intent_ok,
                "expected_lang": case["style"],
                "detected_lang": lang_for_detection,
                "language_ok": sentence_language_ok(case["style"], lang_for_detection),
                "response_lang_ok": response_ok,
                "expect": expected,
                "content_ok": content_ok,
                "reply": outcome.reply,
                "latency_ms": round(latency_ms, 2),
                "actions": outcome.actions,
                "sources": outcome.sources,
                "demo": outcome.demo,
                "used_llm": outcome.used_llm,
            }
        )

    total = len(results)
    intent_correct = sum(item["intent_ok"] for item in results)
    content_cases = [item for item in results if item["expect"]]
    content_correct = sum(item["content_ok"] for item in content_cases)
    response_correct = sum(item["response_lang_ok"] for item in results)
    end_to_end = sum(item["intent_ok"] and item["content_ok"] for item in results)
    strict = [item for item in results if item["style"] in STRICT_STYLES]
    strict_lang_correct = sum(item["language_ok"] for item in strict)
    tanglish = [item for item in results if item["style"] == "tanglish"]
    tanglish_lang_correct = sum(item["language_ok"] for item in tanglish)
    latencies = [item["latency_ms"] for item in results]

    by_style: dict[str, dict[str, Any]] = {}
    for style in STYLES:
        subset = [item for item in results if item["style"] == style]
        if not subset:
            continue
        by_style[style] = {
            "total": len(subset),
            "intent_correct": sum(item["intent_ok"] for item in subset),
            "intent_accuracy": pct(sum(item["intent_ok"] for item in subset), len(subset)),
            "response_correct": sum(item["response_lang_ok"] for item in subset),
            "response_accuracy": pct(sum(item["response_lang_ok"] for item in subset), len(subset)),
            "language_accuracy": (
                pct(sum(item["language_ok"] for item in subset), len(subset))
                if style in STRICT_STYLES
                else pct(
                    sum(item["detected_lang"] in {"ta", "mixed"} for item in subset),
                    len(subset),
                )
            ),
        }

    by_intent: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "correct": 0})
    for item in results:
        by_intent[item["expected_intent"]]["total"] += 1
        by_intent[item["expected_intent"]]["correct"] += int(item["intent_ok"])

    confusion: dict[str, Counter[str]] = {style: Counter() for style in STRICT_STYLES}
    for item in strict:
        confusion[item["expected_lang"]][item["detected_lang"]] += 1

    failures = [
        item
        for item in results
        if not (item["intent_ok"] and item["content_ok"] and item["response_lang_ok"])
    ]

    return {
        "meta": {
            "label": label,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "dataset": dataset_path.name,
            "dataset_sha256": hashlib.sha256(raw).hexdigest(),
            "cases": total,
            "llm": "demo (no API key)",
            "tools": "weather, search and app launch mocked",
            "database": "temporary SQLite seeded per case",
        },
        "summary": {
            "cases": total,
            "intent_correct": intent_correct,
            "intent_accuracy": pct(intent_correct, total),
            "content_cases": len(content_cases),
            "content_correct": content_correct,
            "content_accuracy": pct(content_correct, len(content_cases)),
            "response_language_correct": response_correct,
            "response_language_accuracy": pct(response_correct, total),
            "language_correct": strict_lang_correct,
            "language_accuracy": pct(strict_lang_correct, len(strict)),
            "tanglish_usable": tanglish_lang_correct,
            "tanglish_cases": len(tanglish),
            "tanglish_usable_accuracy": pct(tanglish_lang_correct, len(tanglish)),
            "end_to_end_correct": end_to_end,
            "end_to_end_accuracy": pct(end_to_end, total),
            "latency_p50_ms": round(percentile(latencies, 0.50), 2),
            "latency_p95_ms": round(percentile(latencies, 0.95), 2),
        },
        "by_style": by_style,
        "by_intent": dict(sorted(by_intent.items())),
        "confusion": {style: dict(counter) for style, counter in confusion.items()},
        "failures": failures,
        "results": results,
    }


# --------------------------------------------------------------------- report

def build_report(payload: dict[str, Any], report_path: Path, json_path: Path) -> str:
    meta = payload["meta"]
    summary = payload["summary"]
    lines: list[str] = []
    add = lines.append

    add(f"# VEGA evaluation — {meta['label']}")
    add("")
    add(f"Generated: {meta['timestamp']} · Python {meta['python']} · {meta['cases']} cases")
    add("")
    add(
        "Hermetic run: demo brain (no LLM), mocked weather/search/app-launch, "
        "temporary SQLite reset and reseeded before every case."
    )
    add("")
    add("## Headline")
    add("")
    add("| Metric | Result |")
    add("|---|---|")
    add(f"| Intent accuracy | {summary['intent_accuracy']}% ({summary['intent_correct']}/{summary['cases']}) |")
    add(
        f"| Content checks | {summary['content_accuracy']}% "
        f"({summary['content_correct']}/{summary['content_cases']}) |"
    )
    add(
        f"| Response-language adherence | {summary['response_language_accuracy']}% "
        f"({summary['response_language_correct']}/{summary['cases']}) |"
    )
    add(
        f"| Language ID (scripted EN/TA/mixed) | {summary['language_accuracy']}% "
        f"({summary['language_correct']}/{summary['cases'] - summary['tanglish_cases']}) |"
    )
    add(
        f"| Tanglish usable detection (TA or mixed) | {summary['tanglish_usable_accuracy']}% "
        f"({summary['tanglish_usable']}/{summary['tanglish_cases']}) |"
    )
    add(
        f"| End-to-end (intent + content) | {summary['end_to_end_accuracy']}% "
        f"({summary['end_to_end_correct']}/{summary['cases']}) |"
    )
    add(f"| Routing latency p50 / p95 | {summary['latency_p50_ms']} ms / {summary['latency_p95_ms']} ms |")
    add("")

    add("## Accuracy by input style")
    add("")
    add("| Style | Cases | Intent | Response language | Language ID |")
    add("|---|---|---|---|---|")
    labels = {"en": "English", "ta": "Tamil script", "mixed": "Mixed (Tamil + English)", "tanglish": "Tanglish (romanised)"}
    for style in STYLES:
        row = payload["by_style"].get(style)
        if not row:
            continue
        lang_label = f"{row['language_accuracy']}%" if style in STRICT_STYLES else f"{row['language_accuracy']}% (usable)"
        add(
            f"| {labels[style]} | {row['total']} | {row['intent_accuracy']}% "
            f"({row['intent_correct']}/{row['total']}) | {row['response_accuracy']}% | {lang_label} |"
        )
    add("")

    add("## Intent breakdown")
    add("")
    add("| Intent | Cases | Correct | Accuracy |")
    add("|---|---|---|---|")
    for intent, row in payload["by_intent"].items():
        add(f"| `{intent}` | {row['total']} | {row['correct']} | {pct(row['correct'], row['total'])}% |")
    add("")

    add("## Language detection confusion (scripted styles)")
    add("")
    add("| Expected ↓ / detected → | en | ta | mixed |")
    add("|---|---|---|---|")
    for style in STRICT_STYLES:
        counts = payload["confusion"].get(style, {})
        add(f"| {style} | {counts.get('en', 0)} | {counts.get('ta', 0)} | {counts.get('mixed', 0)} |")
    add("")
    add(
        "Tanglish is scored separately because romanised Tamil is inherently ambiguous; "
        "both `ta` and `mixed` produce an acceptable Tamil-first response."
    )
    add("")

    add("## Failures")
    add("")
    if not payload["failures"]:
        add("No failures in this run.")
    else:
        add("| ID | Style | Utterance | Expected | Got | Issue |")
        add("|---|---|---|---|---|---|")
        for item in payload["failures"][:40]:
            issues = []
            if not item["intent_ok"]:
                issues.append("intent")
            if not item["content_ok"]:
                issues.append("content")
            if not item["response_lang_ok"]:
                issues.append("response language")
            add(
                f"| {item['id']} | {item['style']} | {md_escape(item['text'])[:70]} | "
                f"`{item['expected_intent']}` | `{item['actual_intent']}` | {', '.join(issues)} |"
            )
        if len(payload["failures"]) > 40:
            add(f"| … | | {len(payload['failures']) - 40} more in the JSON | | | |")
    add("")

    add("## Methodology")
    add("")
    add(
        "- The corpus contains English, Tamil-script, code-switched Tamil+English "
        "and romanised Tanglish utterances across greetings, weather, tasks, memory, "
        "roadmaps, time, app control, search, coding and fallback."
    )
    add(
        "- Tools are mocked so results measure routing, planning and language policy "
        "rather than external API uptime."
    )
    add(
        "- Every case runs against the same seeded state (Karthik / AI Engineer / "
        "Chennai, two open tasks, one completed task), which makes task completion and "
        "memory answers repeatable."
    )
    add(
        "- Latency is in-process routing latency, excluding real network and speech "
        "recognition. It is a comparative signal, not an end-to-end SLA."
    )
    add(
        "- `intent` is the agent's own route label; content checks assert that the reply "
        "actually contains the requested city, task, name or roadmap target."
    )
    add("")
    add(f"Raw results: `{json_path.name}` · Dataset hash: `{meta['dataset_sha256'][:16]}…`")
    add("")

    text = "\n".join(lines)
    report_path.write_text(text, encoding="utf-8")
    return text


# --------------------------------------------------------------------- entry

def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Evaluate VEGA routing and language behaviour.")
    parser.add_argument("--dataset", type=Path, default=EVAL_DIR / "dataset.jsonl")
    parser.add_argument("--json", type=Path, default=EVAL_DIR / "results.json")
    parser.add_argument("--report", type=Path, default=EVAL_DIR / "report.md")
    parser.add_argument("--label", default="run")
    args = parser.parse_args()

    args.json = args.json if args.json.is_absolute() else Path.cwd() / args.json
    args.report = args.report if args.report.is_absolute() else Path.cwd() / args.report
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)

    payload = asyncio.run(run(args.dataset, args.label))
    args.json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    build_report(payload, args.report, args.json)

    summary = payload["summary"]
    print(f"\nVEGA evaluation — {args.label}")
    print(f"  intent accuracy      {summary['intent_accuracy']:>5}%  ({summary['intent_correct']}/{summary['cases']})")
    print(f"  content checks       {summary['content_accuracy']:>5}%  ({summary['content_correct']}/{summary['content_cases']})")
    print(f"  response language    {summary['response_language_accuracy']:>5}%")
    print(f"  language ID          {summary['language_accuracy']:>5}%  (scripted)")
    print(f"  end-to-end           {summary['end_to_end_accuracy']:>5}%")
    print(f"  latency p50/p95      {summary['latency_p50_ms']} / {summary['latency_p95_ms']} ms")
    print(f"  failures             {len(payload['failures'])}")
    print(f"\n  report: {args.report}")
    print(f"  json:   {args.json}")

    if DB_PATH.exists():
        DB_PATH.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
