from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.weather_codes import group_from_code

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
TEHRAN = ZoneInfo("Asia/Tehran")

CURRENT_FIELDS = (
    "temperature_2m,apparent_temperature,relative_humidity_2m,"
    "weather_code,wind_speed_10m,wind_direction_10m,pressure_msl"
)
DAILY_FIELDS = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "precipitation_sum,sunrise,sunset,uv_index_max"
)


def _at(values: list, index: int):
    return values[index] if isinstance(values, list) and index < len(values) else None


async def fetch_point(lat: float, lon: float, models: str | None = None, member: str | None = None) -> dict:
    """Normalized current + daily forecast for a single point.

    `models` lets the aggregator pull individual Open-Meteo model runs
    (ECMWF / GFS / ICON) as separate ensemble members.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": CURRENT_FIELDS,
        "hourly": "visibility,uv_index",
        "daily": DAILY_FIELDS,
        "timezone": "Asia/Tehran",
        "forecast_days": 7,
        "wind_speed_unit": "kmh",
    }
    if models:
        params["models"] = models
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        data = r.json()

    current_raw = data.get("current") or {}
    hourly = data.get("hourly") or {}
    daily_raw = data.get("daily") or {}

    # Visibility / UV only exist hourly; pick the hour closest to now.
    now = datetime.now(TEHRAN).replace(tzinfo=None)
    hourly_times = hourly.get("time") or []
    nearest = 0
    best_delta = None
    for i, raw_time in enumerate(hourly_times):
        try:
            moment = datetime.fromisoformat(raw_time)
        except (TypeError, ValueError):
            continue
        delta = abs((moment - now).total_seconds())
        if best_delta is None or delta < best_delta:
            best_delta = delta
            nearest = i

    code = current_raw.get("weather_code")
    current = {
        "temp_c": current_raw.get("temperature_2m"),
        "feels_like_c": current_raw.get("apparent_temperature"),
        "humidity": current_raw.get("relative_humidity_2m"),
        "wind_kmh": current_raw.get("wind_speed_10m"),
        "wind_dir": current_raw.get("wind_direction_10m"),
        "pressure_hpa": current_raw.get("pressure_msl"),
        "visibility_km": (
            _at(hourly.get("visibility") or [], nearest) / 1000.0
            if _at(hourly.get("visibility") or [], nearest) is not None
            else None
        ),
        "uv_index": _at(hourly.get("uv_index") or [], nearest),
        "weather_code": code,
        "group": group_from_code(code),
        "observed_at": current_raw.get("time"),
    }

    daily: list[dict] = []
    for i, date in enumerate(daily_raw.get("time") or []):
        day_code = _at(daily_raw.get("weather_code") or [], i)
        daily.append(
            {
                "date": date,
                "weather_code": day_code,
                "group": group_from_code(day_code),
                "temp_max_c": _at(daily_raw.get("temperature_2m_max") or [], i),
                "temp_min_c": _at(daily_raw.get("temperature_2m_min") or [], i),
                "precip_mm": _at(daily_raw.get("precipitation_sum") or [], i),
            }
        )

    return {
        "service": "open-meteo",
        "member": member or "open-meteo",
        "current": current,
        "daily": daily,
        "sunrise": _at(daily_raw.get("sunrise") or [], 0),
        "sunset": _at(daily_raw.get("sunset") or [], 0),
        "uv_index": _at(daily_raw.get("uv_index_max") or [], 0),
        "observed_at": current["observed_at"],
        "error": None,
    }


async def fetch_forecast_batch(cities: list[dict]) -> dict:
    """Batch current + daily for many lat/lon pairs."""
    lats = ",".join(str(c["lat"]) for c in cities)
    lons = ",".join(str(c["lon"]) for c in cities)
    params = {
        "latitude": lats,
        "longitude": lons,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset,uv_index_max",
        "timezone": "Asia/Tehran",
        "forecast_days": 7,
        "wind_speed_unit": "kmh",
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        data = r.json()
    # Single city returns object; multi returns list
    if isinstance(data, dict) and "latitude" in data and not isinstance(data.get("latitude"), list):
        return {"results": [data]}
    # Multi-location: open-meteo returns parallel arrays or list depending on version
    if isinstance(data, list):
        return {"results": data}
    # Newer multi: top-level arrays
    n = len(cities)
    results = []
    for i in range(n):
        item = {}
        for key, val in data.items():
            if isinstance(val, list) and len(val) == n and key not in ("daily", "current", "hourly"):
                item[key] = val[i]
            elif key in ("daily", "current", "hourly") and isinstance(val, dict):
                nested = {}
                for nk, nv in val.items():
                    if isinstance(nv, list) and len(nv) == n and isinstance(nv[0], list):
                        nested[nk] = nv[i]
                    elif isinstance(nv, list) and len(nv) == n and not isinstance(nv[0], list):
                        # current scalars per location
                        nested[nk] = nv[i]
                    else:
                        nested[nk] = nv
                item[key] = nested
            else:
                item[key] = val
        results.append(item)
    return {"results": results}


async def fetch_hourly(lat: float, lon: float, hours: int = 24) -> list[dict]:
    """Next `hours` of hourly temp / weather / precip / wind for one point."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,weather_code,precipitation,wind_speed_10m",
        "timezone": "Asia/Tehran",
        "forecast_hours": hours,
        "wind_speed_unit": "kmh",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        data = r.json()
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    out: list[dict] = []
    for i, t in enumerate(times[:hours]):
        out.append(
            {
                "time": t,
                "temp_c": (hourly.get("temperature_2m") or [None])[i]
                if i < len(hourly.get("temperature_2m") or [])
                else None,
                "weather_code": (hourly.get("weather_code") or [None])[i]
                if i < len(hourly.get("weather_code") or [])
                else None,
                "precip_mm": (hourly.get("precipitation") or [None])[i]
                if i < len(hourly.get("precipitation") or [])
                else None,
                "wind_kmh": (hourly.get("wind_speed_10m") or [None])[i]
                if i < len(hourly.get("wind_speed_10m") or [])
                else None,
            }
        )
    return out


async def fetch_air_quality(lat: float, lon: float) -> dict | None:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "european_aqi,pm2_5",
        "timezone": "Asia/Tehran",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(AIR_QUALITY_URL, params=params)
        if r.status_code >= 400:
            return None
        return r.json()


async def fetch_archive_sample(lat: float, lon: float, start: str, end: str) -> dict | None:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start,
        "end_date": end,
        "daily": "temperature_2m_mean,precipitation_sum",
        "timezone": "Asia/Tehran",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(ARCHIVE_URL, params=params)
        if r.status_code >= 400:
            return None
        return r.json()