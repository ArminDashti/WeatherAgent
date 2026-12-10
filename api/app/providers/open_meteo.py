from __future__ import annotations

import asyncio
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
    "precipitation_sum,precipitation_probability_max,sunrise,sunset,uv_index_max"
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
                "precip_probability_pct": _at(
                    daily_raw.get("precipitation_probability_max") or [], i
                ),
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
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,sunrise,sunset,uv_index_max",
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


async def _fetch_hourly_aqi(lat: float, lon: float, hours: int) -> dict[str, float | None]:
    """European AQI keyed by Tehran-local time string; {} when CAMS is down.

    The air-quality API has no ``forecast_hours``, so ask for whole days
    covering [today 00:00, last requested hour] and join on the time string.
    """
    try:
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": "european_aqi",
            "timezone": "Asia/Tehran",
            "forecast_days": hours // 24 + 2,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(AIR_QUALITY_URL, params=params)
            if r.status_code >= 400:
                return {}
            data = r.json()
    except Exception:  # noqa: BLE001 — AQI is an extra; hourly must not fail on it
        return {}
    hourly = data.get("hourly") or {}
    values = hourly.get("european_aqi") or []
    return {t: values[i] for i, t in enumerate(hourly.get("time") or []) if i < len(values)}


async def fetch_hourly(lat: float, lon: float, hours: int = 24) -> list[dict]:
    """Next `hours` of hourly temp / feels-like / weather / precip / wind / UV / AQI."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": (
            "temperature_2m,apparent_temperature,weather_code,precipitation,"
            "precipitation_probability,wind_speed_10m,uv_index,is_day"
        ),
        "timezone": "Asia/Tehran",
        "forecast_hours": hours,
        "wind_speed_unit": "kmh",
    }
    aqi_task = asyncio.create_task(_fetch_hourly_aqi(lat, lon, hours))
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        data = r.json()
    aqi_by_time = await aqi_task
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    out: list[dict] = []
    for i, t in enumerate(times[:hours]):
        is_day = _at(hourly.get("is_day") or [], i)
        out.append(
            {
                "time": t,
                "temp_c": _at(hourly.get("temperature_2m") or [], i),
                "feels_like_c": _at(hourly.get("apparent_temperature") or [], i),
                "weather_code": _at(hourly.get("weather_code") or [], i),
                "precip_mm": _at(hourly.get("precipitation") or [], i),
                "precip_probability_pct": _at(
                    hourly.get("precipitation_probability") or [], i
                ),
                "wind_kmh": _at(hourly.get("wind_speed_10m") or [], i),
                "uv_index": _at(hourly.get("uv_index") or [], i),
                "aqi": aqi_by_time.get(t),
                "is_day": bool(is_day) if is_day is not None else None,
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