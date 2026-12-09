from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from app.weather_codes import group_from_text

URL = "https://www.7timer.info/bin/api.pl"
TEHRAN = ZoneInfo("Asia/Tehran")

_DIRECTIONS = {
    "N": 0,
    "NNE": 22.5,
    "NE": 45,
    "ENE": 67.5,
    "E": 90,
    "ESE": 112.5,
    "SE": 135,
    "SSE": 157.5,
    "S": 180,
    "SSW": 202.5,
    "SW": 225,
    "WSW": 247.5,
    "W": 270,
    "WNW": 292.5,
    "NW": 315,
    "NNW": 337.5,
}


def _moment(raw: str, init: datetime | None = None) -> datetime | None:
    """Civil output uses hour offsets (`timepoint`) from the model `init`."""
    try:
        if init is not None:
            return init + timedelta(hours=int(raw))
        return datetime.strptime(str(raw), "%Y%m%d%H").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _group(entry: dict) -> str | None:
    weather = group_from_text(entry.get("weather"))
    if weather:
        return weather
    return group_from_text(entry.get("prec_type"))


def _humidity(value):
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return float(value.rstrip("%"))
        except ValueError:
            return None
    return None


async def fetch(lat: float, lon: float, member: str | None = None) -> dict:
    params = {"lon": round(float(lon), 4), "lat": round(float(lat), 4), "product": "civil", "output": "json"}
    # api.pl redirects to the civil.php endpoint; follow it.
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        r = await client.get(URL, params=params)
        if r.status_code >= 400:
            return {
                "service": "7timer",
                "member": member or "7timer",
                "current": None,
                "daily": [],
                "error": f"HTTP {r.status_code}",
            }
        try:
            payload = r.json()
        except ValueError:
            return {
                "service": "7timer",
                "member": member or "7timer",
                "current": None,
                "daily": [],
                "error": "invalid json",
            }

    series = payload.get("dataseries") or []
    init = _moment(payload.get("init")) if payload.get("init") else None
    if not series:
        return {
            "service": "7timer",
            "member": member or "7timer",
            "current": None,
            "daily": [],
            "error": "no dataseries",
        }

    def entry_time(entry: dict) -> datetime | None:
        return _moment(entry.get("timepoint", entry.get("time")), init)

    now = datetime.now(timezone.utc)
    nearest = min(
        series,
        key=lambda e: abs((entry_time(e) or now) - now).total_seconds(),
    )
    wind = nearest.get("wind10m") or {}
    speed = wind.get("speed")
    observed_at = entry_time(nearest)
    current = {
        "temp_c": nearest.get("temp2m"),
        "feels_like_c": None,
        "humidity": _humidity(nearest.get("rh2m")),
        "wind_kmh": (speed * 3.6) if isinstance(speed, (int, float)) else None,
        "wind_dir": _DIRECTIONS.get(str(wind.get("direction", "")).upper()),
        "pressure_hpa": None,
        "visibility_km": None,
        "uv_index": None,
        "weather_code": None,
        "group": _group(nearest),
        "observed_at": observed_at.isoformat() if observed_at else None,
    }

    by_day: dict[str, dict] = {}
    groups: dict[str, Counter] = {}
    for entry in series:
        moment = entry_time(entry)
        if moment is None:
            continue
        date = moment.astimezone(TEHRAN).date().isoformat()
        temp = entry.get("temp2m")
        bucket = by_day.setdefault(
            date,
            {"date": date, "temp_max_c": None, "temp_min_c": None, "precip_mm": 0.0},
        )
        if temp is not None:
            bucket["temp_max_c"] = temp if bucket["temp_max_c"] is None else max(bucket["temp_max_c"], temp)
            bucket["temp_min_c"] = temp if bucket["temp_min_c"] is None else min(bucket["temp_min_c"], temp)
        amount = entry.get("prec_amount")
        if isinstance(amount, (int, float)):
            bucket["precip_mm"] = round(bucket["precip_mm"] + float(amount), 2)
        group = _group(entry)
        if group:
            groups.setdefault(date, Counter())[group] += 1

    daily: list[dict] = []
    for date, bucket in sorted(by_day.items()):
        counter = groups.get(date)
        bucket["group"] = counter.most_common(1)[0][0] if counter else None
        bucket["weather_code"] = None
        daily.append(bucket)

    return {
        "service": "7timer",
        "member": member or "7timer",
        "current": current,
        "daily": daily,
        "observed_at": current["observed_at"],
        "error": None,
    }
