from __future__ import annotations

import httpx

from app.config import settings
from app.weather_codes import group_from_text

REALTIME_URL = "https://api.tomorrow.io/v4/weather/realtime"
FORECAST_URL = "https://api.tomorrow.io/v4/weather/forecast"

_TOMORROW_GROUPS = {
    1000: "clear",
    1100: "clear",
    1101: "cloudy",
    1102: "cloudy",
    1001: "cloudy",
    2000: "fog",
    2100: "fog",
    4000: "drizzle",
    4001: "rain",
    4200: "rain",
    4201: "rain",
    5000: "snow",
    5001: "snow",
    5100: "snow",
    5101: "snow",
    6000: "drizzle",
    6200: "rain",
    6201: "rain",
    7000: "snow",
    7101: "snow",
    7102: "snow",
    8000: "storm",
}


def _group(code) -> str | None:
    try:
        return _TOMORROW_GROUPS.get(int(code))
    except (TypeError, ValueError):
        return group_from_text(str(code)) if code else None


async def _daily(client: httpx.AsyncClient, lat: float, lon: float, key: str) -> list[dict]:
    r = await client.get(
        FORECAST_URL,
        params={
            "location": f"{lat},{lon}",
            "apikey": key,
            "units": "metric",
            "timesteps": "1d",
        },
    )
    if r.status_code >= 400:
        return []
    timelines = (r.json().get("timelines") or {}).get("daily") or []
    out: list[dict] = []
    for entry in timelines:
        values = entry.get("values") or {}
        rain = values.get("rainAccumulationSum") or 0.0
        snow = values.get("snowAccumulationSum") or 0.0
        code = values.get("weatherCodeMax", values.get("weatherCode"))
        time = entry.get("time") or ""
        out.append(
            {
                "date": time[:10] if isinstance(time, str) else None,
                "weather_code": None,
                "group": _group(code),
                "temp_max_c": values.get("temperatureMax"),
                "temp_min_c": values.get("temperatureMin"),
                "precip_mm": round(float(rain) + float(snow), 2),
            }
        )
    return [d for d in out if d.get("date")]


async def fetch(lat: float, lon: float, member: str | None = None) -> dict:
    key = settings.tomorrow_api_key
    if not key:
        return {
            "service": "tomorrow",
            "member": member or "tomorrow",
            "current": None,
            "daily": [],
            "error": "no key",
        }
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(
            REALTIME_URL,
            params={"location": f"{lat},{lon}", "apikey": key, "units": "metric"},
        )
        if r.status_code >= 400:
            return {
                "service": "tomorrow",
                "member": member or "tomorrow",
                "current": None,
                "daily": [],
                "error": f"HTTP {r.status_code}",
            }
        payload = r.json()
        vals = (payload.get("data") or {}).get("values") or {}
        observed = (payload.get("data") or {}).get("time")
        current = {
            "temp_c": vals.get("temperature"),
            "feels_like_c": vals.get("temperatureApparent"),
            "humidity": vals.get("humidity"),
            "wind_kmh": vals.get("windSpeed"),
            "wind_dir": vals.get("windDirection"),
            "pressure_hpa": vals.get("pressureSeaLevel"),
            "visibility_km": vals.get("visibility"),
            "uv_index": vals.get("uvIndex"),
            "weather_code": vals.get("weatherCode"),
            "group": _group(vals.get("weatherCode")),
            "observed_at": observed,
        }
        daily = await _daily(client, lat, lon, key)

    return {
        "service": "tomorrow",
        "member": member or "tomorrow",
        "current": current,
        "daily": daily,
        "observed_at": observed,
        "error": None,
    }
