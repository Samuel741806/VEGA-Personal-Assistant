"""Tamil / English / Tanglish detection and text helpers."""

from __future__ import annotations

import re

TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z']*")

# Common romanised Tamil words used in everyday Tanglish. These are strong
# enough signals that the speaker is mixing Tamil into English.
ROMAN_TAMIL = {
    "aama", "aamaa", "adhu", "adhu", "allla", "amma", "anuppu", "aprom",
    "appuram", "avan", "aval", "avanga", "enna", "ennaku", "enakku",
    "enna", "epdi", "eppadi", "eppo", "epavum", "ethu", "edhu", "evlo",
    "evvalavu", "illa", "illai", "indru", "inniku", "innaiku", "ippo",
    "ippove", "irukku", "iruku", "irundhu", "irunthu", "kaatu", "kattu",
    "kekkanum", "kekanum", "konjam", "mudiyuma", "mudinjidhu", "mudiyum",
    "naalai", "nalai", "naan", "nalla", "nalladhu", "namma", "nandri",
    "neenga", "oru", "pannu", "pannunga", "panra", "podhum", "podu",
    "podunga", "poitu", "poga", "puriyala", "puriyuthu", "romba", "sari",
    "sekiram", "seikiram", "seeram", "seri", "sollu", "sollunga",
    "solliten", "tambi", "thambi", "theriyuma", "theriyala", "un", "unga",
    "vanakkam", "vandhu", "vanthu", "vendaam", "venum", "yaaru", "yaru",
    "yen", "yenna", "yepdi", "epdi", "evanga", "illaya", "irukka",
}

# Tamil-script city names -> English city used by the weather API.
CITY_ALIASES = {
    "சென்னை": "Chennai",
    "கோயம்புத்தூர்": "Coimbatore",
    "கோவை": "Coimbatore",
    "மதுரை": "Madurai",
    "திருச்சி": "Tiruchirappalli",
    "திருச்சிராப்பள்ளி": "Tiruchirappalli",
    "சேலம்": "Salem",
    "திருப்பத்தூர்": "Tirupathur",
    "கிருஷ்ணகிரி": "Krishnagiri",
    "பெங்களூரு": "Bengaluru",
    "பெங்களூர்": "Bengaluru",
    "ஹைதராபாத்": "Hyderabad",
    "ஹைதராபாது": "Hyderabad",
    "மும்பை": "Mumbai",
    "டெல்லி": "Delhi",
    "கொல்கத்தா": "Kolkata",
    "புனே": "Pune",
    "தமிழ்நாடு": "Tamil Nadu",
    "இந்தியா": "India",
    "லண்டன்": "London",
    "நியூயார்க்": "New York",
}

CITY_WORD_ALIASES = {
    "madras": "Chennai",
    "bombay": "Mumbai",
    "bangalore": "Bengaluru",
    "trichy": "Tiruchirappalli",
    "covai": "Coimbatore",
    "kovai": "Coimbatore",
}

_ALIAS_PATTERN = re.compile(
    "|".join(sorted((re.escape(k) for k in CITY_ALIASES), key=len, reverse=True))
)

_ENGLISH_CITY_RE = re.compile(
    r"(?:weather|forecast|temperature|வானிலை)\s+(?:in|at|for|of)?\s*([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)"
)
_ENGLISH_CITY_RE_2 = re.compile(
    r"\b(?:in|at|for)\s+([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)\b"
)


def detect_language(text: str) -> str:
    """Return ``ta``, ``en`` or ``mixed`` for a user utterance.

    Handles Tamil script, English, and romanised Tamil (Tanglish).
    """
    if not text or not text.strip():
        return "en"

    tamil_chars = len(TAMIL_RE.findall(text))
    latin_words = LATIN_WORD_RE.findall(text)
    lower_words = [word.lower() for word in latin_words]
    roman_tokens = [word for word in lower_words if word in ROMAN_TAMIL]

    if tamil_chars and latin_words:
        return "mixed"
    if tamil_chars:
        return "ta"
    if not latin_words:
        return "en"

    if roman_tokens:
        ratio = len(roman_tokens) / len(latin_words)
        if len(roman_tokens) >= 2 and ratio >= 0.25:
            return "mixed" if ratio < 0.7 else "ta"
        if ratio >= 0.2:
            return "ta"

    return "en"


def is_tamil(text: str) -> bool:
    return bool(TAMIL_RE.search(text))


def strip_wake_word(text: str) -> str:
    cleaned = re.sub(
        r"^(?:(?:hey|hi|hello|ok|okay)\s+)?vega\b[\s,!.?:;-]*",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^(?:ஹே\s+|வணக்கம்\s+)?(?:வேகா|வேகன்)[\s,!.?:;-]*", "", cleaned)
    return cleaned.strip() or text.strip()


def find_city(text: str, default: str = "Chennai") -> str:
    alias = _ALIAS_PATTERN.search(text)
    if alias:
        return CITY_ALIASES[alias.group(0)]

    for word, city in CITY_WORD_ALIASES.items():
        if re.search(rf"\b{word}\b", text, re.IGNORECASE):
            return city

    match = _ENGLISH_CITY_RE.search(text) or _ENGLISH_CITY_RE_2.search(text)
    if match:
        candidate = match.group(1).strip()
        # Avoid grabbing generic words such as "weather in the morning".
        if candidate.lower() not in {"the", "a", "an", "this", "that", "my"}:
            return candidate

    return default or "Chennai"


def contains_any(text: str, words: list[str] | tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in words)
