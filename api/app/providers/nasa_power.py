from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

URL = "https://power.larc.nasa.gov/api/temporal/hourly/point"
TEHRAN = ZoneInfo("Asia/Tehran")
PARAMETERS = ("T2M", "RH2M", "WS2M", "WD2M", "PS")
FILL = -999.0


def _timestamp(raw: str) -> datetime | None:
    try:
        return datetime.strptime(str(raw), "%Y%m%d%H").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _value(series: dict, key: str):
    value = series.get(key)
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if value <= FILL else value


async def fetch(lat: float, lon: float, member: str | None = None) -> dict:
    """NASA POWER is reanalysis, not a forecast: it is queried as a reference
    member and the aggregator drops it when its latest sample is stale."""
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=4)).strftime("%Y%m%d")
    end = (today - timedelta(days=1)).strftime("%Y%m%d")
    params = {
        "parameters": ",".join(PARAMETERS),
        "community": "RE",
        "longitude": round(float(lon), 4),
        "latitude": round(float(lat), 4),
        "start": start,
        "end": end,
        "format": "JSON",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(URL, params=params)
        if r.status_code >= 400:
            return {
                "service": "nasa-power",
                "member": member or "nasa-power",
                "current": None,
                "daily": [],
                "error": f"HTTP {r.status_code}",
            }
        try:
            parameter = ((r.json().get("properties") or {}).get("parameter")) or {}
        except ValueError:
            parameter = {}

    series = {name: parameter.get(name) or {} for name in PARAMETERS}
    keys = sorted({key for name in PARAMETERS for key in series[name].keys()}, reverse=True)

    current = None
    observed_at = None
    for key in keys:
        temp = _value(series["T2M"], key)
        if temp is None:
            continue
        moment = _timestamp(key)
        if moment is None:
            continue
        observed_at = moment.isoformat()
        pressure = _value(series["PS"], key)
        wind = _value(series["WS2M"], key)
        current = {
            "temp_c": temp,
            "feels_like_c": None,
            "humidity": _value(series["RH2M"], key),
            "wind_kmh": wind * 3.6 if wind is not None else None,
            "wind_dir": _value(series["WD2M"], key),
            # POWER reports surface pressure in kPa.
            "pressure_hpa": pressure * 10 if pressure is not None else None,
            "visibility_km": None,
            "uv_index": None,
            "weather_code": None,
            "group": None,
            "observed_at": observed_at,
        }
        break

    if not current:
        return {
            "service": "nasa-power",
            "member": member or "nasa-power",
            "current": None,
            "daily": [],
            "error": "no observations",
        }

    by_day: dict[str, dict] = {}
    for key in sorted(keys):
        moment = _timestamp(key)
        temp = _value(series["T2M"], key)
        if moment is None or temp is None:
            continue
        date = moment.astimezone(TEHRAN).date().isoformat()
        bucket = by_day.setdefault(
            date,
            {"date": date, "temp_max_c": None, "temp_min_c": None, "precip_mm": None, "historical": True},
        )
        bucket["temp_max_c"] = temp if bucket["temp_max_c"] is None else max(bucket["temp_max_c"], temp)
        bucket["temp_min_c"] = temp if bucket["temp_min_c"] is None else min(bucket["temp_min_c"], temp)

    daily = []
    for date, bucket in sorted(by_day.items()):
        bucket["weather_code"] = None
        bucket["group"] = None
        daily.append(bucket)

    return {
        "service": "nasa-power",
        "member": member or "nasa-power",
        "current": current,
        "daily": daily,
        "reference": True,
        "observed_at": observed_at,
        "error": None,
    }
