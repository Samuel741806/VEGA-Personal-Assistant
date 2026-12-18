"""The VEGA agent brain.

Routes an utterance through language detection, memory, task planning, live
tools and (when configured) an LLM. Every path has a deterministic offline
fallback so the project demos cleanly without paid API keys.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import llm, memory, planner, search, system_control, weather
from .config import settings
from .db import connect, now_iso
from .language import detect_language, find_city, strip_wake_word

logger = logging.getLogger("vega.brain")

TAMIL_CITIES = {
    "Chennai": "சென்னை",
    "Coimbatore": "கோயம்புத்தூர்",
    "Madurai": "மதுரை",
    "Tiruchirappalli": "திருச்சி",
    "Salem": "சேலம்",
    "Tirupathur": "திருப்பத்தூர்",
    "Krishnagiri": "கிருஷ்ணகிரி",
    "Bengaluru": "பெங்களூரு",
    "Hyderabad": "ஹைதராபாத்",
    "Mumbai": "மும்பை",
    "Delhi": "டெல்லி",
    "Kolkata": "கொல்கத்தா",
    "Pune": "புனே",
    "London": "லண்டன்",
    "New York": "நியூயார்க்",
}

TAMIL_DAYS = ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"]

SYSTEM_OPEN_RE = re.compile(
    r"\b(?:open|launch|start)\b|திற|open\s+pannu|open\s+panu|open\s+பண்ணு",
    re.IGNORECASE,
)
SYSTEM_TARGETS: tuple[tuple[str, str], ...] = (
    ("vscode", r"\bvs\s*code\b|\bvscode\b|\bvisual\s+studio\s+code\b|\bcode\s+editor\b"),
    ("chrome", r"\bchrome\b|குரோம்"),
    ("edge", r"\bedge\b|\bms\s*edge\b|மைக்ரோசாப்ட்\s+எட்ஜ்"),
    ("notepad", r"\bnote\s*pad\b|நோட்பேட்"),
    ("calculator", r"\bcalculator\b|\bcalc\b|கால்குலேட்டர்"),
    ("explorer", r"\bfile\s+explorer\b|\bexplorer\b|\bfile\s+manager\b|கோப்பு\s+எக்ஸ்ப்ளோரர்"),
    ("documents", r"\bdocuments?\b|ஆவணங்கள்"),
    ("downloads", r"\bdownloads?\b|பதிவிறக்கங்கள்"),
    ("desktop", r"\bdesktop\b|டெஸ்க்டாப்"),
)


def tri(lang: str, *, ta: str, en: str, mixed: str | None = None) -> str:
    """Pick a response for Tamil, English or mixed-language input."""
    if lang == "ta":
        return ta
    if lang == "en":
        return en
    return mixed if mixed is not None else f"{ta}\n\n{en}"


@dataclass
class ChatResult:
    reply: str
    lang: str
    intent: str
    actions: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    used_llm: bool = False
    demo: bool = False


def save_message(role: str, content: str, lang: str, intent: str = "") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages(role, content, lang, intent, created_at) VALUES (?, ?, ?, ?, ?)",
            (role, content, lang, intent, now_iso()),
        )


def recent_messages(limit: int = 8) -> list[dict[str, str]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


class VegaBrain:
    def __init__(self) -> None:
        self.llm_enabled = settings.llm_configured

    async def process(self, message: str, lang_hint: str | None = None) -> ChatResult:
        message = message.strip()
        clean = strip_wake_word(message)
        lang = detect_language(clean)
        save_message("user", message, lang)

        try:
            result = await self._route(clean, lang)
        except Exception:  # pragma: no cover - defensive: never 500 the chat
            logger.exception("Brain routing failed for: %s", clean[:120])
            result = ChatResult(
                reply=tri(
                    lang,
                    ta="மன்னிக்கவும், அந்த request-ஐ process பண்ண முடியலை. இன்னொரு முறை சொல்லுங்க.",
                    en="Sorry — I couldn't process that request. Please try again.",
                    mixed="Sorry, அந்த request-ஐ process பண்ண முடியலை. Try once more?",
                ),
                lang=lang,
                intent="error",
            )

        save_message("assistant", result.reply, result.lang, result.intent)
        return result

    # ------------------------------------------------------------------ routing

    async def _route(self, text: str, lang: str) -> ChatResult:
        if not text:
            return ChatResult(
                reply=tri(lang, ta="சொல்லுங்க — நான் கேட்டுக்கொண்டிருக்கிறேன்.", en="I'm listening — go ahead."),
                lang=lang,
                intent="empty",
            )

        profile = memory.get_profile()

        if self._is_greeting(text):
            return self._greeting(lang, profile)
        if self._is_thanks(text):
            return self._thanks(lang, profile)
        if self._is_identity(text):
            return self._capabilities(lang, profile)

        task_result = self._handle_tasks(text, lang)
        if task_result:
            return task_result

        if re.search(r"\bweather\b|\bforecast\b|\btemperature\b|வானிலை|மழை|rain|climate", text, re.IGNORECASE):
            return await self._handle_weather(text, lang, profile)

        if re.search(r"\broadmap\b|learning\s+path|\bhow\s+to\s+become\b|எப்படி\s+ஆகலாம்|ஆகுவதற்கான\s+திட்டம்", text, re.IGNORECASE):
            return await self._handle_roadmap(text, lang, profile)

        memory_result = self._handle_memory(text, lang, profile)
        if memory_result:
            return memory_result

        if re.search(r"\bwhat\s+time\b|\bwhat'?s\s+the\s+date\b|\bwhat\s+day\b|நேரம்|தேதி|என்ன\s+நாள்", text, re.IGNORECASE):
            return self._handle_time(lang)

        system_result = self._handle_system(text, lang)
        if system_result:
            return system_result

        if self._wants_search(text):
            return await self._handle_search(text, lang, profile)

        if self._looks_like_coding(text):
            return await self._handle_coding(text, lang)

        return await self._handle_general(text, lang, profile)

    # ------------------------------------------------------------------ intents

    def _is_greeting(self, text: str) -> bool:
        lowered = text.lower().strip(" .!?,")
        return bool(
            len(lowered) <= 60
            and re.match(
                r"^(?:hi|hii|hello|hey|vanakkam|namaste|good\s+(?:morning|afternoon|evening)|"
                r"வணக்கம்|ஹாய்|ஹலோ|காலை\s+வணக்கம்)\b",
                lowered,
            )
        ) or lowered in {"vanakkam", "வணக்கம்"}

    def _is_thanks(self, text: str) -> bool:
        lowered = text.lower().strip(" .!?,")
        return bool(re.match(r"^(?:thanks|thank\s+you|super|nice|great|nandri|நன்றி|bye|goodbye|good\s+night)\b", lowered)) and len(lowered) < 60

    def _is_identity(self, text: str) -> bool:
        return bool(
            re.search(
                r"who\s+are\s+you|what\s+can\s+you\s+do|what\s+are\s+your\s+features|"
                r"what(?:'s|\s+is)\s+your\s+name|who\s+is\s+vega|^\s*help\s*$|"
                r"உன்னை\s+பற்றி|நீ\s+யார்|வேகா\s+யார்|உன்\s+பெயர்|என்ன\s+செய்ய\s+முடியும்",
                text,
                re.IGNORECASE,
            )
        )

    def _greeting(self, lang: str, profile: dict[str, str]) -> ChatResult:
        name = profile.get("name", "")
        who = f" {name}" if name else ""
        reply = tri(
            lang,
            ta=f"வணக்கம்{who}! VEGA தயார். Weather, tasks, memory, internet research, roadmap — எதுவும் கேளுங்க.",
            en=f"Vanakkam{who}! VEGA online. Ask me about weather, tasks, what I remember, web research or a learning roadmap — in English or Tamil.",
            mixed=f"வணக்கம்{who}! VEGA online. Weather, tasks, memory, research, roadmap — எதை வேண்டுமானாலும் கேளுங்க.",
        )
        return ChatResult(reply=reply, lang=lang, intent="greeting", demo=not self.llm_enabled)

    def _thanks(self, lang: str, profile: dict[str, str]) -> ChatResult:
        name = profile.get("name", "")
        reply = tri(
            lang,
            ta=f"பரவாயில்லை{(' ' + name) if name else ''}! வேறு எதுவும் தேவைப்பட்டா சொல்லுங்க.",
            en="Anytime! Ping me whenever you need something else.",
            mixed="Anytime! வேற எதுவும் தேவைப்பட்டா சொல்லுங்க.",
        )
        return ChatResult(reply=reply, lang=lang, intent="thanks", demo=not self.llm_enabled)

    def _capabilities(self, lang: str, profile: dict[str, str]) -> ChatResult:
        reply = tri(
            lang,
            ta=(
                "நான் VEGA — calm, bilingual personal AI agent. இப்போ இவை work ஆகும்:\n\n"
                "- **Weather** — live Open-Meteo data (key தேவையில்லை)\n"
                "- **Tasks** — add, list, complete (\"நாளைக்கு reminder வை\")\n"
                "- **Memory** — பெயர், goal, preferences நினைவில் வைப்பேன்\n"
                "- **Web research** — live search + sources\n"
                "- **Roadmaps** — AI Engineer, Data Scientist, Full Stack\n"
                "- **Voice** — browser mic; Whisper mixed Tamil/English (key)\n"
                "- **Screen vision** — screenshot படித்துச் சொல்லும் (key)\n"
                "- **Computer control** — Chrome, VS Code, folders (local only)\n\n"
                "LLM key set பண்ணினா open-ended reasoning, coding, vision எல்லாம் சேரும்."
            ),
            en=(
                "I'm VEGA — a calm, bilingual personal AI agent. What works right now:\n\n"
                "- **Weather** — live Open-Meteo data (no key needed)\n"
                "- **Tasks** — add, list and complete in English or Tamil\n"
                "- **Memory** — your name, goal and preferences persist in SQLite\n"
                "- **Web research** — live search with sources\n"
                "- **Roadmaps** — AI Engineer, Data Scientist, Full Stack\n"
                "- **Voice** — browser mic, plus Whisper mixed Tamil/English with a key\n"
                "- **Screen vision** — screenshot understanding with a vision model\n"
                "- **Computer control** — open Chrome, VS Code and folders locally\n\n"
                "Add an LLM key for open-ended reasoning, code generation and screen vision."
            ),
            mixed=(
                "நான் VEGA — calm, bilingual personal AI agent. Right now:\n\n"
                "- **Weather** — live data, no API key\n"
                "- **Tasks** — add / list / complete, Tamil-லயும்\n"
                "- **Memory** — name, goal, preferences save ஆகும்\n"
                "- **Search** — live results + sources\n"
                "- **Roadmap** — AI Engineer / Data Scientist / Full Stack\n"
                "- **Voice** — browser mic + Whisper mixed Tamil/English\n"
                "- **Screen vision** — screenshot analysis (LLM key)\n"
                "- **Computer control** — Chrome / VS Code / folders, local only\n\n"
                "LLM key இருந்தா coding, reasoning, vision எல்லாம் extra."
            ),
        )
        return ChatResult(reply=reply, lang=lang, intent="capabilities", demo=not self.llm_enabled)

    # ------------------------------------------------------------------ tasks

    def _handle_tasks(self, text: str, lang: str) -> ChatResult | None:
        lowered = text.lower().strip()
        open_tasks = planner.list_tasks(status="open")
        taskish = bool(re.search(r"\b(?:task|tasks|todo|reminder|reminders)\b|டாஸ்க்|பணி|நினைவூட்ட", text, re.IGNORECASE))

        wants_list = bool(planner.LIST_RE.search(text)) or lowered in {"tasks", "task list", "todo"}
        wants_complete = bool(planner.COMPLETE_RE.search(text)) and (
            taskish or bool(re.search(r"#\d+", text)) or len(open_tasks) == 1
        )
        wants_add = bool(planner.ADD_RE.search(text))

        # "show completed tasks" should list, not complete.
        if wants_list and re.search(r"\b(show|list|display|what|which|any)\b", lowered):
            wants_complete = False

        if wants_complete and not wants_add:
            return self._complete_task_reply(text, lang)
        if wants_list:
            return self._list_tasks_reply(text, lang)
        if wants_add:
            return self._add_task_reply(text, lang)
        return None

    def _add_task_reply(self, text: str, lang: str) -> ChatResult:
        due_at = planner.parse_due(text)
        title = planner.clean_task_title(text)
        priority = "high" if re.search(r"\burgent\b|\bimportant\b|முக்கியம்|அவசரம்", text, re.IGNORECASE) else "normal"

        if len(title) < 2 or title.lower() in {"task", "new task", "reminder", "todo"}:
            reply = tri(
                lang,
                ta="சரி — என்ன task சேர்க்கணும்? உதாரணம்: \"நாளைக்கு 10 மணிக்கு project review task வை\".",
                en="Sure — what should I add? Try: \"Add a task for tomorrow at 10 AM to review the project.\"",
                mixed="சரி — task என்ன? Example: \"Tomorrow 10 AM project review task add pannu\".",
            )
            return ChatResult(reply=reply, lang=lang, intent="task_add_clarify", demo=not self.llm_enabled)

        task = planner.add_task(title, due_at=due_at, priority=priority)
        due_en = planner.format_due(due_at, "en")
        due_ta = planner.format_due(due_at, "ta")
        due_text_en = f" for {due_en}" if due_en else ""
        due_text_ta = f" — {due_ta}" if due_ta else ""
        reply = tri(
            lang,
            ta=f"சரி — “{title}” task சேர்க்கப்பட்டது{due_text_ta}.",
            en=f"Done — “{title}” added{due_text_en}.",
            mixed=f"சரி, “{title}” task add ஆனது{(' — ' + due_en) if due_en else ''}.",
        )
        return ChatResult(
            reply=reply,
            lang=lang,
            intent="task_add",
            actions=[{"type": "task_created", "task": task}],
        )

    def _list_tasks_reply(self, text: str, lang: str) -> ChatResult:
        scope = planner.parse_scope(text)
        show_completed = planner.wants_completed(text)
        status = "completed" if show_completed else "open"
        tasks = planner.list_tasks(scope=scope, status=status)
        scope_labels = {
            "today": ("இன்றைய", "today's"),
            "tomorrow": ("நாளைய", "tomorrow's"),
            "week": ("இந்த வார", "this week's"),
            "all": ("உங்கள்", "your"),
        }
        ta_label, en_label = scope_labels[scope]
        status_label = ("முடிந்த", "completed") if show_completed else ("open", "open")

        if not tasks:
            reply = tri(
                lang,
                ta=f"{ta_label} {status_label[0]} tasks எதுவும் இல்லை. புதுசா ஒண்ணு சேர்க்கணுமா?",
                en=f"No {status_label[1]} tasks for {en_label} right now. Want to add one?",
                mixed=f"{en_label.capitalize()} {status_label[1]} tasks எதுவும் இல்லை. Add பண்ணலாமா?",
            )
            return ChatResult(reply=reply, lang=lang, intent="task_list", demo=not self.llm_enabled)

        lines = [planner.task_line(task, index, lang if lang != "mixed" else "en") for index, task in enumerate(tasks, start=1)]
        body = "\n".join(lines)
        if lang == "ta":
            header = f"{ta_label} {status_label[0]} tasks:"
            reply = f"{header}\n{body}\n\nமுடிந்ததும் \"complete task <பெயர்>\"-னு சொல்லுங்க."
        elif lang == "en":
            header = f"Here are {en_label} {status_label[1]} tasks:"
            reply = f"{header}\n{body}\n\nWhen one is done, say \"complete <task>\"."
        else:
            header = f"சரி — {en_label} {status_label[1]} tasks இதோ:"
            reply = f"{header}\n{body}\n\nDone ஆனதும் \"complete <task>\" சொல்லுங்க."
        return ChatResult(reply=reply, lang=lang, intent="task_list", demo=not self.llm_enabled)

    def _complete_task_reply(self, text: str, lang: str) -> ChatResult:
        task = planner.find_open_task(text)
        if not task:
            open_tasks = planner.list_tasks(status="open")
            if not open_tasks:
                reply = tri(
                    lang,
                    ta="Open tasks எதுவும் இல்லை. புதுசா ஒண்ணு சேர்க்கலாம்.",
                    en="You have no open tasks to complete. Want to add one?",
                    mixed="Open tasks எதுவும் இல்லை — new task add பண்ணலாமா?",
                )
            else:
                listing = "\n".join(planner.task_line(item, index, "en") for index, item in enumerate(open_tasks[:5], start=1))
                reply = tri(
                    lang,
                    ta=f"எந்த task முடிந்தது? இதில் ஒண்ணு சொல்லுங்க:\n{listing}",
                    en=f"Which one is done? Pick from:\n{listing}",
                    mixed=f"எந்த task complete ஆனது? இதுல ஒண்ணு சொல்லுங்க:\n{listing}",
                )
            return ChatResult(reply=reply, lang=lang, intent="task_complete_clarify", demo=not self.llm_enabled)

        updated = planner.complete_task(int(task["id"]))
        reply = tri(
            lang,
            ta=f"✓ “{task['title']}” முடிந்தது. Nice work!",
            en=f"✓ “{task['title']}” marked complete. Nice work!",
            mixed=f"✓ “{task['title']}” complete ஆகிவிட்டது. Super!",
        )
        return ChatResult(
            reply=reply,
            lang=lang,
            intent="task_complete",
            actions=[{"type": "task_updated", "task": updated}],
        )

    # ------------------------------------------------------------------ weather

    async def _handle_weather(self, text: str, lang: str, profile: dict[str, str]) -> ChatResult:
        default_city = profile.get("city") or "Chennai"
        city = find_city(text, default_city)
        data = await weather.get_weather(city)

        display_city = data.get("resolved_name") or city
        tamil_city = TAMIL_CITIES.get(display_city, TAMIL_CITIES.get(city, display_city))
        current = data["current"]
        today = data["today"]
        tomorrow = data["tomorrow"]
        evening = data.get("evening_rain", today["rain"])

        if lang == "ta":
            reply = (
                f"{tamil_city}-ல் இப்போது {current['temp']}°C (உணர்வு {current['feels_like']}°C), {current['desc_ta']}. "
                f"இன்று அதிகபட்சம் {today['high']}°C, குறைந்தபட்சம் {today['low']}°C; "
                f"மாலையில் மழை வாய்ப்பு {evening}%. "
                f"நாளை {tomorrow['high']}°C / {tomorrow['low']}°C, மழை வாய்ப்பு {tomorrow['rain']}%."
            )
        elif lang == "en":
            reply = (
                f"{display_city}: {current['temp']}°C right now (feels like {current['feels_like']}°C), {current['desc_en']}. "
                f"Today's high is {today['high']}°C with a low of {today['low']}°C; rain chance peaks at {evening}% in the evening. "
                f"Tomorrow: {tomorrow['high']}°C / {tomorrow['low']}°C with {tomorrow['rain']}% rain."
            )
        else:
            reply = (
                f"{tamil_city}-ல் இப்போது {current['temp']}°C, {current['desc_en']}. "
                f"இன்று high {today['high']}°C / low {today['low']}°C, evening rain chance {evening}%. "
                f"Tomorrow {tomorrow['rain']}% chance, {tomorrow['high']}°C வரை."
            )

        if not data.get("live"):
            note = tri(
                lang,
                ta="⚠ Live weather service-ஐ reach பண்ண முடியலை — இது sample data.",
                en="⚠ Live weather service is unreachable — showing sample data.",
                mixed="⚠ Live weather service reach ஆகலை — sample data.",
            )
            reply += f"\n\n{note}"

        return ChatResult(
            reply=reply,
            lang=lang,
            intent="weather",
            demo=not data.get("live"),
            sources=(
                [{"title": f"Open-Meteo forecast for {display_city}", "url": "https://open-meteo.com/"}]
                if data.get("live")
                else []
            ),
        )

    # ------------------------------------------------------------------ memory

    def _handle_memory(self, text: str, lang: str, profile: dict[str, str]) -> ChatResult | None:
        query = bool(
            re.search(
                r"what\s+do\s+you\s+(?:know|remember)\s+about\s+me|what\s+do\s+you\s+remember|"
                r"who\s+am\s+i|what(?:'s| is)\s+my\s+goal|my\s+goal\s*\?|"
                r"what(?:'s| is)\s+my\s+name|my\s+name\s*\?|"
                r"என்னைப்\s+பற்றி|என்\s+goal\s*(?:என்ன|\?|$)|என்\s+பேர்\s+என்ன",
                text,
                re.IGNORECASE,
            )
        )
        if query:
            return self._memory_summary_reply(lang, profile)

        update = memory.apply_memory(text)
        if not update.changed:
            return None

        actions: list[dict[str, Any]] = []
        if update.profile_updates:
            actions.append({"type": "profile_updated", "profile": memory.get_profile()})
        for fact in update.facts_added:
            actions.append({"type": "fact_added", "fact": fact})

        name = update.profile_updates.get("name") or profile.get("name", "")
        goal = update.profile_updates.get("goal") or profile.get("goal", "")
        parts_en: list[str] = []
        parts_ta: list[str] = []
        parts_mixed: list[str] = []

        if "name" in update.profile_updates:
            parts_en.append(f"I'll remember your name is {name}.")
            parts_ta.append(f"உங்கள் பெயர் {name} — நினைவில் வைத்துக்கொள்கிறேன்.")
            parts_mixed.append(f"உங்க பேர் {name} — noted!")
        if "goal" in update.profile_updates:
            parts_en.append(f"Your goal “{goal}” is saved — I'll tailor future answers around it.")
            parts_ta.append(f"உங்கள் goal “{goal}” save ஆகிவிட்டது. அதுக்கு ஏத்த மாதிரி பதில் சொல்வேன்.")
            parts_mixed.append(f"Goal “{goal}” save ஆகிவிட்டது. Roadmap கேளுங்க!")
        if "city" in update.profile_updates:
            city = update.profile_updates["city"]
            parts_en.append(f"Default city set to {city} for weather.")
            parts_ta.append(f"Weather-க்கு default city {city} ஆக set ஆகிவிட்டது.")
            parts_mixed.append(f"Weather default city: {city}.")
        for fact_text in update.fact_texts:
            parts_en.append(f"Noted: “{fact_text}”")
            parts_ta.append(f"நினைவில் வைத்துக்கொண்டேன்: “{fact_text}”")
            parts_mixed.append(f"Noted: “{fact_text}”")

        reply = tri(lang, ta=" ".join(parts_ta), en=" ".join(parts_en), mixed=" ".join(parts_mixed))
        return ChatResult(reply=reply, lang=lang, intent="memory_update", actions=actions)

    def _memory_summary_reply(self, lang: str, profile: dict[str, str]) -> ChatResult:
        facts = memory.list_facts(limit=6)
        name = profile.get("name") or ""
        goal = profile.get("goal") or ""
        city = profile.get("city") or ""

        lines_en = []
        lines_ta = []
        if name:
            lines_en.append(f"- **Name:** {name}")
            lines_ta.append(f"- **பெயர்:** {name}")
        if goal:
            lines_en.append(f"- **Goal:** {goal}")
            lines_ta.append(f"- **லட்சியம்:** {goal}")
        if city:
            lines_en.append(f"- **City:** {city}")
            lines_ta.append(f"- **நகரம்:** {city}")
        if facts:
            fact_lines_en = "\n".join(f"- {fact['text']}" for fact in facts)
            fact_lines_ta = "\n".join(f"- {fact['text']}" for fact in facts)
            lines_en.append(f"- **Other memories:**\n{fact_lines_en}")
            lines_ta.append(f"- **மற்ற நினைவுகள்:**\n{fact_lines_ta}")

        if not any([name, goal, facts]):
            reply = tri(
                lang,
                ta="இப்போ வரைக்கும் உங்களைப் பற்றி அதிகம் தெரியலை. \"என் பேர் Karthik\"-னு சொல்லுங்க, நினைவில் வைப்பேன்.",
                en="I don't know much about you yet. Try “My name is Karthik” or “Remember that I'm preparing for placements.”",
                mixed="இப்போ வரைக்கும் details இல்லை. \"My name is Karthik\"-னு சொல்லுங்க — memory-ல save ஆகும்.",
            )
            return ChatResult(reply=reply, lang=lang, intent="memory_query", demo=not self.llm_enabled)

        body = "\n".join(lines_ta if lang == "ta" else lines_en)
        reply = tri(
            lang,
            ta=f"உங்களைப் பற்றி நான் நினைவில் வைத்திருப்பது:\n{body}\n\nவேற details சேர்க்க \"remember that …\" சொல்லுங்க.",
            en=f"Here's what I remember about you:\n{body}\n\nSay “remember that …” to teach me something new.",
            mixed=f"உங்களைப் பற்றி memory-ல இருப்பது:\n{body}\n\nAdd பண்ண \"remember that …\" சொல்லுங்க.",
        )
        return ChatResult(reply=reply, lang=lang, intent="memory_query", demo=not self.llm_enabled)

    # ------------------------------------------------------------------ roadmap

    async def _handle_roadmap(self, text: str, lang: str, profile: dict[str, str]) -> ChatResult:
        target = self._extract_target(text)
        if not target:
            target = profile.get("goal", "")

        if not target:
            reply = tri(
                lang,
                ta=(
                    "சரி! எந்த field-க்கு roadmap வேண்டும்? உதாரணம்:\n"
                    "- AI Engineer\n- Data Scientist\n- Full Stack Developer\n\n"
                    "\"AI Engineer ஆகணும். Give me a roadmap\"-னு கேளுங்க."
                ),
                en=(
                    "Happy to! Which path do you want a roadmap for?\n"
                    "- AI Engineer\n- Data Scientist\n- Full Stack Developer\n\n"
                    "Try: “I want to become an AI Engineer. Give me a roadmap.”"
                ),
                mixed="Sure! எந்த field-க்கு roadmap? AI Engineer / Data Scientist / Full Stack — சொல்லுங்க.",
            )
            return ChatResult(reply=reply, lang=lang, intent="roadmap_clarify", demo=not self.llm_enabled)

        target = re.sub(r"^(?:an?|the)\s+", "", target.strip(), flags=re.IGNORECASE)
        target = target.strip(" .,!?-")[:80]

        if profile.get("goal") != target:
            memory.set_profile(goal=target)

        kind = self._classify_target(target)
        if kind == "generic" and self.llm_enabled:
            roadmap = await self._llm_roadmap(target, lang, profile)
            if roadmap:
                return ChatResult(reply=roadmap, lang=lang, intent="roadmap", used_llm=True)

        reply = self._render_roadmap(kind, target, lang, profile)
        return ChatResult(
            reply=reply,
            lang=lang,
            intent="roadmap",
            actions=[{"type": "profile_updated", "profile": memory.get_profile()}],
        )

    def _extract_target(self, text: str) -> str:
        patterns = [
            r"(?:roadmap|learning\s+path|path)\s+(?:for|to\s+become|to)\s+(.+?)(?:[.?!\n]|$)",
            r"\b(?:how\s+to|want\s+to|plan\s+to)\s+become\s+(?:an?\s+|a\s+)?(.+?)(?:[.?!\n]|$)",
            r"\bbecome\s+(?:an?\s+|a\s+)?([A-Za-z][A-Za-z +#./-]{2,60})(?:[.?!\n]|$)",
            r"(.{2,60}?)\s+ஆக\s*(?:ணும்|வேண்டும்|விரும்புகிறேன்)",
            r"(.{2,60}?)\s+(?:aaganum|aaga\s+venum)\b",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                candidate = match.group(1).strip()
                candidate = re.sub(r"^(?:an?|the)\s+", "", candidate, flags=re.IGNORECASE)
                candidate = re.sub(r"\s+(?:give|please|சொல்லு).*$", "", candidate, flags=re.IGNORECASE).strip()
                if 2 <= len(candidate) <= 80:
                    return candidate
        return ""

    def _classify_target(self, target: str) -> str:
        lowered = target.lower()
        if re.search(r"\bai\b|artificial intelligence|machine learning|ml engineer|genai|llm", lowered):
            return "ai"
        if "data scien" in lowered or "data analyst" in lowered:
            return "data"
        if "full stack" in lowered or "web develop" in lowered or "frontend" in lowered or "front-end" in lowered:
            return "fullstack"
        return "generic"

    def _render_roadmap(self, kind: str, target: str, lang: str, profile: dict[str, str]) -> str:
        name = profile.get("name", "")
        address = f" {name}" if name else ""
        heading = {
            "ai": "AI Engineer",
            "data": "Data Scientist",
            "fullstack": "Full Stack Developer",
            "generic": target,
        }[kind]

        phases: list[tuple[str, str, str, list[str]]] = []
        if kind == "ai":
            phases = [
                ("Foundations", "அடிப்படைகள்", "Weeks 1–4", [
                    "Python, Git and command-line basics; 30 min of problem solving daily.",
                    "Linear algebra, probability and statistics — enough to read ML papers.",
                    "Ship a small CLI tool (e.g. expense tracker) to build coding muscle.",
                ]),
                ("Data + Machine Learning", "Data + ML", "Weeks 5–10", [
                    "NumPy, Pandas, Matplotlib; clean and explore a real dataset end to end.",
                    "scikit-learn: regression, classification, clustering, cross-validation and metrics.",
                    "Finish Kaggle Learn + one competition notebook; document what worked.",
                ]),
                ("Deep Learning", "Deep Learning", "Weeks 11–16", [
                    "PyTorch fundamentals; build a neural net from scratch, then CNN and transformer intuition.",
                    "Karpathy's “Neural Networks: Zero to Hero” + fast.ai practical deep learning.",
                    "Train an image classifier and a small text classifier; log experiments.",
                ]),
                ("GenAI + LLM Engineering", "GenAI + LLM Engineering", "Weeks 17–22", [
                    "Prompting, structured outputs, function calling and evaluation.",
                    "Embeddings, vector databases, RAG pipelines and agent tool use.",
                    "Serve a model with FastAPI; add streaming, logging and cost controls.",
                ]),
                ("Portfolio Projects", "Portfolio Projects", "Weeks 23–28", [
                    "Project 1: this bilingual VEGA assistant (voice + memory + tools).",
                    "Project 2: RAG document Q&A over Tamil/English PDFs, deployed publicly.",
                    "Project 3: fine-tune or evaluate a model; publish a clear report with metrics.",
                    "Every project: GitHub README, architecture diagram, demo video, live link.",
                ]),
                ("Job Readiness", "வேலைக்குத் தயாராதல்", "Weeks 29–32", [
                    "Resume + LinkedIn focused on shipped projects and measurable results.",
                    "Revise ML fundamentals, DSA and system-design basics for interviews.",
                    "Apply to 5 roles a week, do mock interviews, contribute to one open-source repo.",
                ]),
            ]
        elif kind == "data":
            phases = [
                ("Python + SQL", "Python + SQL", "Weeks 1–4", [
                    "Python, Pandas and SQL joins/window functions; practise on real tables.",
                    "Statistics: distributions, hypothesis testing, confidence intervals, A/B tests.",
                ]),
                ("Exploratory Analysis", "Data Analysis", "Weeks 5–8", [
                    "Clean messy data; build dashboards with Matplotlib/Seaborn or Power BI.",
                    "Write one strong analysis report with clear business recommendations.",
                ]),
                ("Machine Learning", "Machine Learning", "Weeks 9–14", [
                    "Supervised + unsupervised learning, feature engineering, model evaluation.",
                    "Use scikit-learn and XGBoost; track experiments and explain trade-offs.",
                ]),
                ("GenAI for Data Work", "GenAI for Data", "Weeks 15–18", [
                    "LLM-assisted EDA, text classification, embeddings and RAG over reports.",
                    "Add one GenAI project to show modern skills.",
                ]),
                ("Portfolio", "Portfolio", "Weeks 19–24", [
                    "Three end-to-end projects: prediction, analytics dashboard, RAG assistant.",
                    "Publish notebooks plus a short write-up aimed at a non-technical reader.",
                ]),
                ("Interviews", "Interviews", "Weeks 25–28", [
                    "SQL/Python rounds, case studies, ML theory and behavioural stories.",
                    "Apply weekly and iterate your resume based on responses.",
                ]),
            ]
        elif kind == "fullstack":
            phases = [
                ("Web Fundamentals", "Web அடிப்படைகள்", "Weeks 1–3", [
                    "HTML, CSS, JavaScript (ES6+), DOM, fetch and responsive layouts.",
                    "Git, GitHub and one deployed static site.",
                ]),
                ("React + Next.js", "React + Next.js", "Weeks 4–7", [
                    "Components, state, hooks, routing and forms; TypeScript basics.",
                    "Build a dashboard with API integration and loading/error states.",
                ]),
                ("Backend + Database", "Backend + Database", "Weeks 8–11", [
                    "Node/FastAPI, REST design, validation, authentication and SQL/ORM.",
                    "Add tests and seed data; document your API.",
                ]),
                ("Production Skills", "Production Skills", "Weeks 12–14", [
                    "Auth, file uploads, caching, logging and deployment (Vercel + Railway/Fly).",
                    "Set up CI, environment variables and basic monitoring.",
                ]),
                ("Projects", "Projects", "Weeks 15–20", [
                    "Three deployed projects: SaaS-style app, real-time feature, API product.",
                    "Polish UI, accessibility and performance; record demo videos.",
                ]),
                ("Job Readiness", "வேலைக்குத் தயாராதல்", "Weeks 21–24", [
                    "DSA, JavaScript/React interview questions, system design basics.",
                    "Portfolio site, resume, LinkedIn and weekly applications.",
                ]),
            ]
        else:
            phases = [
                ("Foundations", "அடிப்படைகள்", "Weeks 1–4", [
                    f"Map the core skills for {target}: talk to 3 people already doing it.",
                    "Pick one course or book; block two focused hours daily.",
                ]),
                ("Guided Practice", "Guided Practice", "Weeks 5–10", [
                    "Rebuild two small examples without copying; note every gap.",
                    "Join a community and ask one specific question per week.",
                ]),
                ("Build in Public", "Build in Public", "Weeks 11–18", [
                    f"Ship three small {target} projects with READMEs and demos.",
                    "Write short posts explaining decisions and lessons.",
                ]),
                ("Specialise", "Specialise", "Weeks 19–24", [
                    "Go deeper on one high-demand sub-skill and measure your improvement.",
                    "Redo a project with production-quality testing and documentation.",
                ]),
                ("Career Sprint", "Career Sprint", "Weeks 25–28", [
                    "Resume, portfolio and interview practice tailored to the role.",
                    "Apply consistently; treat rejections as feedback loops.",
                ]),
            ]

        intro = tri(
            lang,
            ta=f"சரி{address}. **{heading}** ஆக இதோ practical roadmap — இந்த வாரமே ஆரம்பிக்கலாம்.",
            en=f"Here's a practical **{heading}** roadmap you can start this week{',' + address if address else ''}.",
            mixed=f"சரி{address}, here's a step-by-step **{heading}** roadmap.",
        )

        phase_blocks: list[str] = []
        for index, (title_en, title_ta, weeks, bullets) in enumerate(phases, start=1):
            title = title_ta if lang == "ta" else title_en
            phase_blocks.append(f"**Phase {index} — {title} ({weeks})**\n" + "\n".join(f"- {bullet}" for bullet in bullets))

        closing = tri(
            lang,
            ta="ஒவ்வொரு phase முடிந்ததும் ஒரு project ship பண்ணுங்க. தினமும் 2 மணி நேரம் + weekly demo = சுமார் 6–8 months-ல் job-ready.",
            en="Ship one small project at the end of each phase. Two focused hours a day plus a weekly demo puts you at job-ready in roughly 6–8 months.",
            mixed="ஒவ்வொரு phase-லயும் ஒரு project ship பண்ணுங்க. Daily 2 hours + weekly demo = job-ready in ~6–8 months.",
        )

        header = f"### {heading} roadmap (2026)" if lang != "ta" else f"### {heading} ஆகுவதற்கான roadmap (2026)"
        return f"{intro}\n\n{header}\n\n" + "\n\n".join(phase_blocks) + f"\n\n{closing}"

    async def _llm_roadmap(self, target: str, lang: str, profile: dict[str, str]) -> str | None:
        language_rule = {
            "ta": "Write the full roadmap in Tamil, keeping technical terms in English.",
            "en": "Write the roadmap in clear English.",
            "mixed": "Use a natural Tamil-English mix: Tamil framing, English technical details.",
        }[lang]
        messages = [
            {
                "role": "system",
                "content": (
                    "You are VEGA, a practical career mentor. Create a 5-phase roadmap "
                    "with week ranges, concrete free resources and 2–3 portfolio projects. "
                    "Be specific and realistic, no fluff. " + language_rule
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Create a roadmap to become a {target}. "
                    f"Learner name: {profile.get('name') or 'unknown'}. Current date: {datetime.now():%B %Y}."
                ),
            },
        ]
        return await llm.complete(messages, temperature=0.6, max_tokens=900)

    # ------------------------------------------------------------------ time

    def _handle_time(self, lang: str) -> ChatResult:
        now = datetime.now()
        time_text = now.strftime("%I:%M %p").lstrip("0")
        reply = tri(
            lang,
            ta=f"இன்று {TAMIL_DAYS[now.weekday()]} கிழமை, {now:%d/%m/%Y}. இப்போது {time_text}.",
            en=f"It's {now:%A, %d %B %Y}, {time_text}.",
            mixed=f"இன்று {now:%A}, {now:%d %b %Y} — {time_text}.",
        )
        return ChatResult(reply=reply, lang=lang, intent="time")

    # ------------------------------------------------------------------ system

    def _handle_system(self, text: str, lang: str) -> ChatResult | None:
        if not SYSTEM_OPEN_RE.search(text):
            return None

        target = next(
            (
                name
                for name, pattern in SYSTEM_TARGETS
                if re.search(pattern, text, re.IGNORECASE)
            ),
            None,
        )
        if not target:
            if re.search(
                r"\b(?:app|application|program|folder|window)\b|செயலி|சாளரம்|கோப்புறை",
                text,
                re.IGNORECASE,
            ):
                supported = ", ".join(item["label"] for item in system_control.available_targets())
                reply = tri(
                    lang,
                    ta=f"எந்த app-ஐ திறக்கணும்? நான் இவற்றை திறக்க முடியும்: {supported}.",
                    en=f"Which app should I open? I can open {supported}.",
                    mixed=f"எந்த app open பண்ணணும்? {supported}.",
                )
                return ChatResult(
                    reply=reply,
                    lang=lang,
                    intent="system_open_clarify",
                    demo=not self.llm_enabled,
                )
            return None

        try:
            result = system_control.launch(target)
        except system_control.SystemControlError as exc:
            reply = tri(
                lang,
                ta=f"மன்னிக்கவும் — {exc}",
                en=f"Sorry — {exc}",
                mixed=f"Sorry — {exc}",
            )
            return ChatResult(
                reply=reply,
                lang=lang,
                intent="system_open_error",
                demo=not self.llm_enabled,
            )

        label = result["label"]
        reply = tri(
            lang,
            ta=f"சரி — {label} திறக்கிறேன்.",
            en=f"Opening {label} now.",
            mixed=f"சரி — {label} open பண்றேன்.",
        )
        return ChatResult(
            reply=reply,
            lang=lang,
            intent="system_open",
            actions=[{"type": "app_opened", **result}],
            demo=not self.llm_enabled,
        )

    # ------------------------------------------------------------------ search

    def _wants_search(self, text: str) -> bool:
        if re.search(
            r"\bsearch\b|\bgoogle\b|\bnews\b|latest|current|today'?s|compare\b|\bvs\.?\b|"
            r"\bjobs?\b|\bvacanc|\bprice\b|\bstock\b|\bscore\b|\bwho\s+is\b|\bwhat\s+is\b|"
            r"\bexplain\b|\bmeaning\b|செய்தி|தேடு|வேலை|விலை|யார்|என்பது\s+என்ன",
            text,
            re.IGNORECASE,
        ):
            return True
        if not self.llm_enabled and "?" in text and len(text.split()) >= 4:
            return True
        return False

    def _search_query(self, text: str) -> str:
        query = re.sub(
            r"^(?:hey\s+|hi\s+)?vega[,\s]*|^(?:ஹே\s+|வணக்கம்\s+)?(?:வேகா|வேகன்)[,\s]*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        query = re.sub(
            r"\b(?:search(?:\s+for)?|google|look\s+up|find(?:\s+me)?|tell\s+me|show\s+me)\b",
            " ",
            query,
            flags=re.IGNORECASE,
        )
        query = re.sub(r"சொல்லு|சொல்|பற்றி|என்பது\s+என்ன|தேடு", " ", query)
        query = re.sub(r"\s+", " ", query).strip(" ?.!,")
        if re.search(r"\bnews\b|செய்தி", query, re.IGNORECASE) and not query.lower().startswith("latest"):
            query = "latest " + query
        return query[:280] or text[:280]

    async def _handle_search(self, text: str, lang: str, profile: dict[str, str]) -> ChatResult:
        query = self._search_query(text)
        data = await search.search_web(query)
        results = data.get("results", [])
        sources = [{"title": item["title"], "url": item["url"]} for item in results[:4]]

        if not results and not data.get("answer"):
            reply = tri(
                lang,
                ta=(
                    "Live search-ஐ இப்போது reach பண்ண முடியலை. "
                    "TAVILY_API_KEY அல்லது SERPER_API_KEY set பண்ணினா reliable results கிடைக்கும். "
                    "அதுவரை weather, tasks, memory, roadmap offline-ஆ work ஆகும்."
                ),
                en=(
                    "I couldn't reach live search just now. Set TAVILY_API_KEY or SERPER_API_KEY for reliable results. "
                    "Meanwhile, weather, tasks, memory and roadmaps all work offline."
                ),
                mixed=(
                    "Live search reach ஆகலை. TAVILY_API_KEY / SERPER_API_KEY set பண்ணினா reliable results வரும். "
                    "Weather, tasks, memory, roadmap எல்லாம் இப்போவே work ஆகும்."
                ),
            )
            return ChatResult(reply=reply, lang=lang, intent="search", demo=True)

        if self.llm_enabled:
            context_lines = [f"[{index}] {item['title']} — {item['snippet']} ({item['url']})" for index, item in enumerate(results, start=1)]
            if data.get("answer"):
                context_lines.insert(0, f"Search answer: {data['answer']}")
            language_rule = {
                "ta": "Answer in Tamil, keeping product/technical names in English.",
                "en": "Answer in English.",
                "mixed": "Answer in a natural Tamil-English mix.",
            }[lang]
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are VEGA, a precise research assistant. Summarise the provided "
                        "search results in 3–5 short sentences. Cite claims with [1], [2] matching "
                        "the numbered results. Do not invent facts. " + language_rule
                    ),
                },
                {
                    "role": "user",
                    "content": f"Question: {text}\n\nSearch results:\n" + "\n".join(context_lines),
                },
            ]
            summary = await llm.complete(messages, temperature=0.3, max_tokens=500)
            if summary:
                return ChatResult(reply=summary, lang=lang, intent="search", sources=sources, used_llm=True, demo=False)

        header = tri(
            lang,
            ta=f"“{query}” பற்றி இணையத்தில் கிடைத்தது:",
            en=f"Here's what I found for “{query}”:",
            mixed=f"“{query}” — live results இதோ:",
        )
        if data.get("answer"):
            header += f"\n\n{data['answer']}"
        bullets = []
        for index, item in enumerate(results[:4], start=1):
            snippet = item["snippet"]
            if len(snippet) > 220:
                snippet = snippet[:217].rstrip() + "…"
            line = f"{index}. **{item['title']}**"
            if snippet:
                line += f" — {snippet}"
            bullets.append(line)
        reply = header + "\n\n" + "\n".join(bullets)
        reply += tri(
            lang,
            ta="\n\nSources கீழே கொடுத்திருக்கேன். Deeper summary வேணும்னா LLM key set பண்ணுங்க.",
            en="\n\nSources are linked below. Add an LLM key for a deeper, cited summary.",
            mixed="\n\nSources கீழே. Deeper summary-க்கு LLM key set பண்ணுங்க.",
        )
        return ChatResult(reply=reply, lang=lang, intent="search", sources=sources, demo=False)

    # ------------------------------------------------------------------ coding

    def _looks_like_coding(self, text: str) -> bool:
        return bool(
            re.search(
                r"\bcode\b|\bsnippet\b|\bimplement\b|\bfunction\b|\bcomponent\b|\bapi\b|"
                r"\breact\b|\bpython\s+program\b|\blogin\s+page\b|கோட்",
                text,
                re.IGNORECASE,
            )
        )

    async def _handle_coding(self, text: str, lang: str) -> ChatResult:
        if self.llm_enabled:
            language_rule = {
                "ta": "Explain briefly in Tamil, code comments in English.",
                "en": "Explain briefly in English.",
                "mixed": "Explain briefly in Tanglish, code comments in English.",
            }[lang]
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are VEGA, a senior software engineer. Provide complete, runnable code in a "
                        "single fenced block, then 3–5 bullets explaining setup and pitfalls. " + language_rule
                    ),
                },
                {"role": "user", "content": text},
            ]
            code = await llm.complete(messages, temperature=0.2, max_tokens=1200)
            if code:
                return ChatResult(reply=code, lang=lang, intent="coding", used_llm=True)

        if re.search(r"login", text, re.IGNORECASE) and re.search(r"react|next", text, re.IGNORECASE):
            intro = tri(
                lang,
                ta="இதோ ஒரு ready-to-run React + Tailwind login page:",
                en="Here's a ready-to-run React + Tailwind login page:",
                mixed="இதோ React + Tailwind login page — copy பண்ணி use பண்ணலாம்:",
            )
            code = '''"use client";

import { useState } from "react";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!email.includes("@") || password.length < 6) {
      setError("Enter a valid email and a password with 6+ characters.");
      return;
    }
    setLoading(true);
    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) throw new Error("Login failed");
      window.location.href = "/dashboard";
    } catch {
      setError("Could not sign in. Check your credentials.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 px-4">
      <form onSubmit={handleSubmit} className="w-full max-w-sm space-y-4 rounded-2xl border border-white/10 bg-slate-900/80 p-8">
        <h1 className="text-2xl font-semibold text-white">Sign in</h1>
        {error && <p className="rounded-lg bg-red-500/10 px-3 py-2 text-sm text-red-300">{error}</p>}
        <input
          type="email" value={email} onChange={(e) => setEmail(e.target.value)}
          placeholder="you@example.com" required
          className="w-full rounded-lg border border-white/10 bg-slate-950 px-3 py-2 text-white outline-none focus:border-cyan-400"
        />
        <input
          type="password" value={password} onChange={(e) => setPassword(e.target.value)}
          placeholder="Password" required
          className="w-full rounded-lg border border-white/10 bg-slate-950 px-3 py-2 text-white outline-none focus:border-cyan-400"
        />
        <button disabled={loading} className="w-full rounded-lg bg-cyan-400 px-4 py-2 font-medium text-slate-950 disabled:opacity-60">
          {loading ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}'''
            outro = tri(
                lang,
                ta="\n\n`/api/login` endpoint-ஐ உங்கள் backend-ல் implement பண்ணுங்க. Real app-ல் password hashing + HTTP-only session cookie use பண்ணுங்க.",
                en="\n\nImplement `/api/login` on your backend. In production, hash passwords and use HTTP-only session cookies.",
            )
            return ChatResult(reply=f"{intro}\n\n```tsx\n{code}\n```{outro}", lang=lang, intent="coding", demo=True)

        reply = tri(
            lang,
            ta=(
                "இந்த code request-க்கு LLM brain தேவை. `GEMINI_API_KEY`, `OPENAI_API_KEY` (அல்லது Ollama/OpenRouter) set பண்ணினா "
                "நான் complete code எழுதுவேன். Login page demo வேணும்னா \"React login page code\"-னு கேளுங்க — அது offline-லயே work ஆகும்."
            ),
            en=(
                "Arbitrary code generation needs the LLM brain. Set `GEMINI_API_KEY` or `OPENAI_API_KEY` (or point `OPENAI_BASE_URL` at Ollama/OpenRouter) "
                "and I'll write complete code. The React login page demo works offline — just ask for “React login page code”."
            ),
            mixed=(
                "Full code generation-க்கு LLM key தேவை (`GEMINI_API_KEY` / `OPENAI_API_KEY` / Ollama / OpenRouter). "
                "React login page demo offline-லயே work ஆகும் — அதைக் கேளுங்க."
            ),
        )
        return ChatResult(reply=reply, lang=lang, intent="coding", demo=True)

    # ------------------------------------------------------------------ general

    def _system_prompt(self, lang: str, profile: dict[str, str], memory_text: str) -> str:
        language_rule = {
            "ta": "Reply in Tamil. Keep technical terms (API, Python, GPU) in English.",
            "en": "Reply in English.",
            "mixed": (
                "Reply in natural Tanglish: Tamil sentence structure with English technical words, "
                "e.g. 'Chennai-ல் இன்று 32°C. Rain chance 40% in the evening.'"
            ),
        }[lang]
        name = profile.get("name") or "the user"
        return (
            "You are VEGA, a calm, professional bilingual personal AI assistant built as a final-year project in Tamil Nadu. "
            "You help with research, planning, learning and everyday tasks. "
            f"The user's name is {name}. Today is {datetime.now():%A, %d %B %Y}.\n\n"
            f"Language rule: {language_rule}\n"
            "Style: clear, polite, confident, concise and practical. Prefer under 180 words unless a plan or code is requested. "
            "Use markdown sparingly. Never claim to have taken actions you did not take. "
            "If asked for live data that is not in the context, say so honestly.\n\n"
            f"User memory:\n{memory_text}"
        )

    async def _handle_general(self, text: str, lang: str, profile: dict[str, str]) -> ChatResult:
        memory_text = memory.memory_context(text)

        if self.llm_enabled:
            history = recent_messages(limit=8)
            messages = [{"role": "system", "content": self._system_prompt(lang, profile, memory_text)}]
            for item in history:
                if item["role"] in {"user", "assistant"}:
                    messages.append(item)
            if not any(item["content"] == text for item in history[-2:]):
                messages.append({"role": "user", "content": text})

            answer = await llm.complete(messages, temperature=0.6, max_tokens=700)
            if answer:
                return ChatResult(reply=answer, lang=lang, intent="general", used_llm=True)

        if "?" in text or re.match(r"^(?:what|who|why|how|when|where|explain|tell\s+me)\b", text, re.IGNORECASE):
            search_result = await self._handle_search(text, lang, profile)
            if search_result.sources:
                return search_result

        capabilities_hint = tri(
            lang,
            ta=(
                "இந்தக் கேள்விக்கு offline brain-ல் துல்லியமான பதில் இல்லை. `GEMINI_API_KEY` அல்லது `OPENAI_API_KEY` set பண்ணினா full reasoning கிடைக்கும்.\n\n"
                "இப்போ வேண்டுமானா இதை try பண்ணுங்க: **\"AI Engineer ஆகணும். Give me a roadmap\"**, "
                "**\"இன்று Chennai weather\"**, அல்லது **\"நாளை task add பண்ணு\"**."
            ),
            en=(
                "I don't have a confident offline answer for that one. Add `GEMINI_API_KEY` or `OPENAI_API_KEY` for full reasoning.\n\n"
                "In the meantime try: **“Give me an AI Engineer roadmap”**, **“Chennai weather today”**, "
                "or **“Add a task for tomorrow”**."
            ),
            mixed=(
                "இதுக்கு offline brain-ல் confident answer இல்லை. `GEMINI_API_KEY` அல்லது `OPENAI_API_KEY` set பண்ணினா full reasoning கிடைக்கும்.\n\n"
                "Try: **\"AI Engineer ஆகணும். Give me a roadmap\"**, **\"Chennai weather\"**, or **\"நாளை task add பண்ணு\"**."
            ),
        )
        return ChatResult(reply=capabilities_hint, lang=lang, intent="fallback", demo=True)


brain = VegaBrain()
