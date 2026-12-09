from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.weather_codes import group_from_text

TEHRAN = ZoneInfo("Asia/Tehran")


def _group(conditions: str | None, icon: str | None = None) -> str | None:
    group = group_from_text(conditions)
    if group:
        return group
    # Visual Crossing also exposes an icon name such as "rain" / "snow".
    return group_from_text(icon)


async def fetch(lat: float, lon: float, member: str | None = None) -> dict:
    key = settings.visualcrossing_api_key
    if not key:
        return {
            "service": "visualcrossing",
            "member": member or "visualcrossing",
            "current": None,
            "daily": [],
            "error": "no key",
        }
    loc = f"{lat},{lon}"
    url = f"https://weather.visualcrossing.com/VisualCrossingWebServices/rest/services/timeline/{loc}/today"
    params = {
        "unitGroup": "metric",
        "key": key,
        "include": "current,days",
        "contentType": "json",
    }
    async with httpx.AsyncClient(timeout=25.0) as client:
        r = await client.get(url, params=params)
        if r.status_code >= 400:
            return {
                "service": "visualcrossing",
                "member": member or "visualcrossing",
                "current": None,
                "daily": [],
                "error": f"HTTP {r.status_code}",
            }
        data = r.json()

    conditions = data.get("currentConditions") or {}
    current = {
        "temp_c": conditions.get("temp"),
        "feels_like_c": conditions.get("feelslike"),
        "humidity": conditions.get("humidity"),
        "wind_kmh": conditions.get("windspeed"),
        "wind_dir": conditions.get("winddir"),
        "pressure_hpa": conditions.get("pressure"),
        "visibility_km": conditions.get("visibility"),
        "uv_index": conditions.get("uvindex"),
        "weather_code": None,
        "group": _group(conditions.get("conditions"), conditions.get("icon")),
        "observed_at": (
            datetime.fromtimestamp(conditions["datetimeEpoch"], TEHRAN).isoformat()
            if isinstance(conditions.get("datetimeEpoch"), (int, float))
            else None
        ),
    }

    daily: list[dict] = []
    for day in data.get("days") or []:
        daily.append(
            {
                "date": day.get("datetime"),
                "weather_code": None,
                "group": _group(day.get("conditions"), day.get("icon")),
                "temp_max_c": day.get("tempmax"),
                "temp_min_c": day.get("tempmin"),
                "precip_mm": day.get("precip"),
            }
        )

    return {
        "service": "visualcrossing",
        "member": member or "visualcrossing",
        "current": current,
        "daily": daily,
        "observed_at": current["observed_at"],
        "error": None,
    }
