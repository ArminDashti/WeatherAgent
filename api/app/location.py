"""Location weather lookup: any lat/lon (or place name) -> useful info.

Unlike ``/api/cities/{slug}``, which only serves the seeded cities from the
SQLite cache, this resolves an arbitrary point, runs the same cross-provider
consensus used for the seeded cities, and adds the extras a caller actually
needs: next hours, air quality, sun times, and plain-language highlights.

Results are held in a short-lived in-memory cache keyed by ~1 km grid cell,
so repeat calls do not re-query every provider.
"""

from __future__ import annotations

import asyncio
import copy
import math
import os
from datetime import datetime, timezone

import httpx

from app.aggregate import aggregate_city
from app.db import get_db
from app.providers import open_meteo
from app.weather_codes import label

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_MINUTES = float(os.getenv("LOCATION_CACHE_MINUTES", "10"))

_cache: dict[str, tuple[float, dict]] = {}

_COMPASS = (
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)


def compass(degrees: float | None) -> str | None:
    if degrees is None:
        return None
    return _COMPASS[round(degrees / 22.5) % 16]


def uv_label(uv: float | None) -> str | None:
    if uv is None:
        return None
    if uv < 3:
        return "Low"
    if uv < 6:
        return "Moderate"
    if uv < 8:
        return "High"
    if uv < 11:
        return "Very high"
    return "Extreme"


def aqi_category(aqi: float | None) -> str | None:
    """European AQI bands (Open-Meteo ``european_aqi``)."""
    if aqi is None:
        return None
    if aqi <= 20:
        return "Good"
    if aqi <= 40:
        return "Fair"
    if aqi <= 60:
        return "Moderate"
    if aqi <= 80:
        return "Poor"
    if aqi <= 100:
        return "Very poor"
    return "Extremely poor"


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def nearest_city(lat: float, lon: float) -> dict | None:
    """Closest seeded city, if any (lets callers reuse the city pages)."""
    with get_db() as conn:
        rows = conn.execute("SELECT slug, name_en, lat, lon FROM cities").fetchall()
    best: dict | None = None
    for row in rows:
        dist = _haversine_km(lat, lon, row["lat"], row["lon"])
        if best is None or dist < best["distance_km"]:
            best = {
                "slug": row["slug"],
                "name_en": row["name_en"],
                "distance_km": round(dist, 1),
            }
    return best


async def search_places(query: str, count: int = 5) -> list[dict]:
    """Place-name search via the free Open-Meteo geocoding API (no key)."""
    params = {"name": query, "count": count, "language": "en", "format": "json"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(GEOCODING_URL, params=params)
        r.raise_for_status()
        data = r.json()
    out = []
    for hit in data.get("results") or []:
        out.append(
            {
                "name": hit.get("name"),
                "admin1": hit.get("admin1"),
                "country": hit.get("country"),
                "lat": hit.get("latitude"),
                "lon": hit.get("longitude"),
                "population": hit.get("population"),
                "timezone": hit.get("timezone"),
            }
        )
    return out


def _highlights(current: dict, daily: list[dict], aqi: float | None) -> list[str]:
    notes: list[str] = []
    group = current.get("group")
    code = current.get("weather_code")
    if group == "storm" or code in (95, 96, 99):
        notes.append("Thunderstorm in effect — avoid outdoor exposure.")
    elif group == "snow":
        notes.append("Snow in effect — expect slippery surfaces.")
    elif group in ("rain", "drizzle"):
        notes.append("Precipitation in effect — take rain gear.")
    if current.get("uv_index") is not None and current["uv_index"] >= 8:
        notes.append(f"Very high UV ({current['uv_index']}) — use sun protection.")
    if current.get("wind_kmh") is not None and current["wind_kmh"] >= 50:
        notes.append(f"Strong wind at {current['wind_kmh']} km/h.")
    if current.get("temp_c") is not None and current["temp_c"] <= 0:
        notes.append("Freezing temperatures — dress warmly.")
    if aqi is not None and aqi > 60:
        notes.append(f"Poor air quality (European AQI {aqi:g}) — sensitive groups should limit outdoor exertion.")
    today = daily[0] if daily else {}
    chance = today.get("precip_probability_pct")
    if chance is not None and chance >= 50 and (today.get("precip_mm") or 0) < 10:
        kind = "snow" if today.get("weather_code") in (71, 73, 75, 77, 85, 86) else "rain"
        notes.append(f"{chance:g}% chance of {kind} today.")
    if (today.get("precip_mm") or 0) >= 10:
        notes.append(f"Heavy rain expected today ({today['precip_mm']} mm).")
    tomorrow = daily[1] if len(daily) > 1 else {}
    if (tomorrow.get("precip_mm") or 0) >= 5 and (today.get("precip_mm") or 0) < 10:
        notes.append(f"Rain expected tomorrow ({tomorrow['precip_mm']} mm).")
    return notes


def _summary(current: dict, daily: list[dict]) -> str | None:
    temp = current.get("temp_c")
    if temp is None:
        return None
    text = f"{temp:g}°C and {label(current.get('weather_code')).lower()}"
    if current.get("feels_like_c") is not None and abs(current["feels_like_c"] - temp) >= 2:
        text += f" (feels like {current['feels_like_c']:g}°C)"
    if current.get("wind_kmh") is not None:
        text += f", wind {current['wind_kmh']:g} km/h"
        direction = compass(current.get("wind_dir"))
        if direction:
            text += f" from the {direction}"
    if daily:
        today = daily[0]
        if today.get("temp_max_c") is not None and today.get("temp_min_c") is not None:
            text += f". Today {today['temp_min_c']:g}–{today['temp_max_c']:g}°C"
    return text + "."


async def _fetch_hourly(lat: float, lon: float, hours: int) -> list[dict]:
    if hours <= 0:
        return []
    try:
        rows = await open_meteo.fetch_hourly(lat, lon, hours)
    except Exception:  # noqa: BLE001 — hourly is an extra, not the core answer
        return []
    return [{**h, "label_en": label(h.get("weather_code"))} for h in rows[:hours]]


async def _fetch_aqi(lat: float, lon: float) -> dict | None:
    try:
        aq = await open_meteo.fetch_air_quality(lat, lon)
    except Exception:  # noqa: BLE001
        return None
    if not aq or not aq.get("current"):
        return None
    aqi = aq["current"].get("european_aqi")
    return {
        "aqi": aqi,
        "pm25": aq["current"].get("pm2_5"),
        "category": aqi_category(aqi),
    }


async def get_location_weather(
    lat: float,
    lon: float,
    days: int = 7,
    hours: int = 24,
    place: dict | None = None,
) -> dict:
    """Consensus weather for an arbitrary point. See module docstring."""
    key = f"{round(lat, 2)},{round(lon, 2)},{days},{hours}"
    cached = _cache.get(key)
    now_ts = datetime.now(timezone.utc).timestamp()
    if cached and cached[0] > now_ts:
        payload = copy.deepcopy(cached[1])
        payload["cached"] = True
        return payload

    fetched = await asyncio.gather(
        aggregate_city(lat, lon),
        _fetch_hourly(lat, lon, hours),
        _fetch_aqi(lat, lon),
    )
    result, hourly, air_quality = fetched

    # Same fallback as the city sync: primary provider beats no answer.
    if not result.get("ok"):
        try:
            point = await open_meteo.fetch_point(lat, lon, member="open-meteo")
            if point.get("current") and point["current"].get("temp_c") is not None:
                result = {
                    "current": point["current"],
                    "daily": point.get("daily") or [],
                    "sunrise": point.get("sunrise"),
                    "sunset": point.get("sunset"),
                    "uv_index": point.get("uv_index"),
                    "provider": "open-meteo",
                    "ok": True,
                    "providers": {
                        "sources_ok": ["open-meteo"],
                        "sources_failed": result.get("providers", {}).get("sources_failed", []),
                        "agreement": {},
                    },
                }
        except Exception:  # noqa: BLE001 — re-raised below as 502 by caller shape
            pass

    raw_current = result.get("current") or {}
    daily = [
        {**d, "label_en": label(d.get("weather_code"))}
        for d in (result.get("daily") or [])[:days]
    ]
    uv = raw_current.get("uv_index")
    if uv is None:
        uv = result.get("uv_index")
    current = None
    if raw_current.get("temp_c") is not None:
        current = {
            **raw_current,
            "temp_f": round(raw_current["temp_c"] * 9 / 5 + 32, 1)
            if raw_current.get("temp_c") is not None
            else None,
            "weather_code": raw_current.get("weather_code"),
            "label_en": label(raw_current.get("weather_code")),
            "wind_compass": compass(raw_current.get("wind_dir")),
            "uv_index": uv,
            "uv_label": uv_label(uv),
            # First hourly slot is the current hour (same convention as
            # city_detail) — drives the header's day/night sky.
            "is_day": hourly[0].get("is_day") if hourly else None,
        }

    nearest = nearest_city(lat, lon)
    providers = result.get("providers") or {}
    payload: dict = {
        "location": {
            "lat": lat,
            "lon": lon,
            "name": (place or {}).get("name") or (nearest or {}).get("name_en"),
            "admin1": (place or {}).get("admin1"),
            "country": (place or {}).get("country"),
            # Providers report daily dates in Tehran-local time (existing
            # behaviour for seeded cities); current conditions are instant.
            "timezone": "Asia/Tehran",
            "nearest_city": nearest,
            "matched_city": bool(nearest and nearest["distance_km"] <= 10),
        },
        "current": current,
        "sun": {"sunrise": result.get("sunrise"), "sunset": result.get("sunset")},
        "air_quality": air_quality,
        "hourly": hourly,
        "daily": daily,
        "highlights": _highlights(current or {}, daily, (air_quality or {}).get("aqi"))
        if current
        else [],
        "summary": _summary(current, daily) if current else None,
        "providers": {
            "sources_ok": providers.get("sources_ok", []),
            "sources_failed": providers.get("sources_failed", []),
            "agreement": providers.get("agreement", {}),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cached": False,
    }

    if current is not None and CACHE_MINUTES > 0:
        _cache[key] = (now_ts + CACHE_MINUTES * 60, copy.deepcopy(payload))
    return payload
