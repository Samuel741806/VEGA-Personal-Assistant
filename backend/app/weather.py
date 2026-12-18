"""Live weather via Open-Meteo (no API key required), with an offline demo."""

from __future__ import annotations

from typing import Any

import httpx

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_DESCRIPTIONS: dict[int, tuple[str, str]] = {
    0: ("clear skies", "வானம் தெளிவாக"),
    1: ("mainly clear", "பெரும்பாலும் தெளிவு"),
    2: ("partly cloudy", "பகுதி மேகமூட்டம்"),
    3: ("overcast", "முழு மேகமூட்டம்"),
    45: ("foggy", "பனிமூட்டம்"),
    48: ("freezing fog", "கடும் பனிமூட்டம்"),
    51: ("light drizzle", "லேசான தூறல்"),
    53: ("drizzle", "தூறல்"),
    55: ("heavy drizzle", "கனமான தூறல்"),
    56: ("freezing drizzle", "உறையும் தூறல்"),
    57: ("heavy freezing drizzle", "கனமான உறையும் தூறல்"),
    61: ("light rain", "லேசான மழை"),
    63: ("rain", "மழை"),
    65: ("heavy rain", "கனமழை"),
    66: ("freezing rain", "உறையும் மழை"),
    67: ("heavy freezing rain", "கனமான உறையும் மழை"),
    71: ("light snow", "லேசான பனிப்பொழிவு"),
    73: ("snow", "பனிப்பொழிவு"),
    75: ("heavy snow", "கனமான பனிப்பொழிவு"),
    77: ("snow grains", "பனித்துகள்கள்"),
    80: ("light rain showers", "லேசான மழைத்தூறல்"),
    81: ("rain showers", "மழைத்தூறல்"),
    82: ("violent rain showers", "கடும் மழைத்தூறல்"),
    85: ("snow showers", "பனிப்பொழிவு"),
    86: ("heavy snow showers", "கனமான பனிப்பொழிவு"),
    95: ("a thunderstorm", "இடியுடன் கூடிய மழை"),
    96: ("a thunderstorm with hail", "இடியுடன் கூடிய மழை, ஆலங்கட்டியுடன்"),
    99: ("a severe thunderstorm with hail", "கடும் இடியுடன் கூடிய மழை, ஆலங்கட்டியுடன்"),
}


def describe_code(code: int) -> tuple[str, str]:
    if code in WEATHER_DESCRIPTIONS:
        return WEATHER_DESCRIPTIONS[code]
    if 51 <= code <= 67:
        return ("rain", "மழை")
    if 71 <= code <= 79:
        return ("snow", "பனிப்பொழிவு")
    if 80 <= code <= 82:
        return ("rain showers", "மழைத்தூறல்")
    if code >= 95:
        return ("a thunderstorm", "இடியுடன் கூடிய மழை")
    return ("mixed conditions", "மாறுபட்ட வானிலை")


DEMO_CITIES: dict[str, tuple[int, int, int, int]] = {
    "chennai": (31, 33, 26, 45),
    "coimbatore": (27, 29, 22, 55),
    "madurai": (32, 35, 25, 35),
    "bengaluru": (24, 27, 19, 60),
    "hyderabad": (29, 32, 23, 30),
    "mumbai": (29, 31, 26, 65),
    "delhi": (22, 26, 15, 10),
}


def _demo_weather(city: str, reason: str = "unreachable") -> dict[str, Any]:
    key = city.lower()
    current, high, low, rain = DEMO_CITIES.get(key, (30, 32, 25, 40))
    desc_en, desc_ta = describe_code(2)
    return {
        "city": city,
        "resolved_name": city,
        "country": "India",
        "live": False,
        "reason": reason,
        "current": {
            "temp": current,
            "feels_like": current + 2,
            "code": 2,
            "desc_en": desc_en,
            "desc_ta": desc_ta,
        },
        "today": {"high": high, "low": low, "rain": rain, "desc_en": desc_en, "desc_ta": desc_ta},
        "evening_rain": rain,
        "tomorrow": {"high": high, "low": low, "rain": rain, "desc_en": desc_en, "desc_ta": desc_ta},
    }


def _first(value: Any, default: int = 0) -> int:
    if isinstance(value, list) and value:
        try:
            return round(float(value[0]))
        except (TypeError, ValueError):
            return default
    return default


async def get_weather(city: str) -> dict[str, Any]:
    city = (city or "Chennai").strip()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            geo_res = await client.get(
                GEO_URL,
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            geo_res.raise_for_status()
            geo = geo_res.json()
            if not geo.get("results"):
                return _demo_weather(city, reason="city-not-found")

            place = geo["results"][0]
            latitude, longitude = place["latitude"], place["longitude"]
            resolved_name = place.get("name", city)
            country = place.get("country", "")

            forecast_res = await client.get(
                FORECAST_URL,
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,apparent_temperature,weather_code",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "hourly": "precipitation_probability",
                    "timezone": "auto",
                    "forecast_days": 2,
                },
            )
            forecast_res.raise_for_status()
            data = forecast_res.json()
    except (httpx.HTTPError, ValueError, KeyError):
        return _demo_weather(city)

    current_data = data.get("current", {})
    daily = data.get("daily", {})
    hourly = data.get("hourly", {})

    code = int(current_data.get("weather_code", 0) or 0)
    desc_en, desc_ta = describe_code(code)
    current = {
        "temp": round(float(current_data.get("temperature_2m", 0) or 0)),
        "feels_like": round(float(current_data.get("apparent_temperature", 0) or 0)),
        "code": code,
        "desc_en": desc_en,
        "desc_ta": desc_ta,
    }

    today = {
        "high": _first(daily.get("temperature_2m_max")),
        "low": _first(daily.get("temperature_2m_min")),
        "rain": _first(daily.get("precipitation_probability_max")),
        "desc_en": desc_en,
        "desc_ta": desc_ta,
    }
    tomorrow = {
        "high": 0,
        "low": 0,
        "rain": 0,
        "desc_en": desc_en,
        "desc_ta": desc_ta,
    }
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    rains = daily.get("precipitation_probability_max") or []
    codes = daily.get("weather_code") or []
    if len(highs) > 1:
        t_code = int(codes[1]) if len(codes) > 1 else code
        t_desc_en, t_desc_ta = describe_code(t_code)
        tomorrow = {
            "high": round(float(highs[1])),
            "low": round(float(lows[1])) if len(lows) > 1 else 0,
            "rain": round(float(rains[1])) if len(rains) > 1 else 0,
            "desc_en": t_desc_en,
            "desc_ta": t_desc_ta,
        }

    # Highest rain chance between 4 PM and 9 PM today.
    evening_rain = today["rain"]
    times = hourly.get("time") or []
    probabilities = hourly.get("precipitation_probability") or []
    today_iso = str(daily.get("time", [""])[0]) if daily.get("time") else ""
    if today_iso:
        evening_values = [
            prob for stamp, prob in zip(times, probabilities)
            if stamp.startswith(today_iso) and 16 <= int(stamp[11:13]) <= 21 and prob is not None
        ]
        if evening_values:
            evening_rain = round(float(max(evening_values)))

    return {
        "city": city,
        "resolved_name": resolved_name,
        "country": country,
        "live": True,
        "reason": "",
        "current": current,
        "today": today,
        "evening_rain": evening_rain,
        "tomorrow": tomorrow,
    }
