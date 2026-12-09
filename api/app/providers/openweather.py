from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.weather_codes import group_from_any, group_from_text

TEHRAN = ZoneInfo("Asia/Tehran")
CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"


def _owm_group(weather: dict | None) -> str | None:
    """OpenWeatherMap reports numeric ids, but its free forecast is easiest to
    classify from the text description it already includes."""
    text = ((weather or {}).get("description") or "")
    return group_from_text(text) or group_from_any((weather or {}).get("id"))


async def _fetch_daily(client: httpx.AsyncClient, lat: float, lon: float, key: str) -> list[dict]:
    r = await client.get(
        FORECAST_URL,
        params={"lat": lat, "lon": lon, "appid": key, "units": "metric"},
    )
    if r.status_code >= 400:
        return []
    entries = r.json().get("list") or []
    by_day: dict[str, dict] = {}
    groups: dict[str, Counter] = {}
    for entry in entries:
        try:
            local = datetime.fromtimestamp(entry["dt"], TEHRAN)
        except (KeyError, TypeError, ValueError, OSError):
            continue
        date = local.date().isoformat()
        main = entry.get("main") or {}
        temp = main.get("temp")
        weather = (entry.get("weather") or [{}])[0]
        bucket = by_day.setdefault(
            date,
            {"date": date, "temp_max_c": None, "temp_min_c": None, "precip_mm": 0.0},
        )
        if temp is not None:
            bucket["temp_max_c"] = temp if bucket["temp_max_c"] is None else max(bucket["temp_max_c"], temp)
            bucket["temp_min_c"] = temp if bucket["temp_min_c"] is None else min(bucket["temp_min_c"], temp)
        rain = (entry.get("rain") or {}).get("3h") or 0.0
        snow = (entry.get("snow") or {}).get("3h") or 0.0
        bucket["precip_mm"] = round((bucket["precip_mm"] or 0.0) + rain + snow, 2)
        group = _owm_group(weather)
        if group:
            groups.setdefault(date, Counter())[group] += 1

    out: list[dict] = []
    for date, bucket in sorted(by_day.items()):
        counter = groups.get(date)
        group = counter.most_common(1)[0][0] if counter else None
        bucket["group"] = group
        bucket["weather_code"] = None
        out.append(bucket)
    return out


async def fetch(lat: float, lon: float, member: str | None = None) -> dict:
    key = settings.openweathermap_api_key
    if not key:
        return {
            "service": "openweathermap",
            "member": member or "openweathermap",
            "current": None,
            "daily": [],
            "error": "no key",
        }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(
            CURRENT_URL,
            params={"lat": lat, "lon": lon, "appid": key, "units": "metric"},
        )
        if r.status_code >= 400:
            current = None
            error = f"HTTP {r.status_code}"
            daily: list[dict] = []
        else:
            data = r.json()
            main = data.get("main") or {}
            weather = (data.get("weather") or [{}])[0]
            current = {
                "temp_c": main.get("temp"),
                "feels_like_c": main.get("feels_like"),
                "humidity": main.get("humidity"),
                "pressure_hpa": main.get("pressure"),
                "visibility_km": (data.get("visibility") or 0) / 1000.0
                if data.get("visibility") is not None
                else None,
                "wind_kmh": (data.get("wind", {}).get("speed") or 0) * 3.6
                if data.get("wind", {}).get("speed") is not None
                else None,
                "wind_dir": (data.get("wind") or {}).get("deg"),
                "weather_code": None,
                "group": _owm_group(weather),
                "observed_at": datetime.fromtimestamp(data["dt"], TEHRAN).isoformat()
                if data.get("dt")
                else None,
            }
            error = None
            daily = await _fetch_daily(client, lat, lon, key)
    return {
        "service": "openweathermap",
        "member": member or "openweathermap",
        "current": current,
        "daily": daily,
        "observed_at": (current or {}).get("observed_at"),
        "error": error,
    }
