from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.aggregate import aggregate_city
from app.db import dumps, get_db
from app.providers import open_meteo

TEHRAN = ZoneInfo("Asia/Tehran")
SYNC_CONCURRENCY = int(os.getenv("SYNC_CONCURRENCY", "4"))

_sync_lock = asyncio.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _sync_city(city: dict, semaphore: asyncio.Semaphore) -> tuple[dict, dict]:
    async with semaphore:
        try:
            result = await aggregate_city(city["lat"], city["lon"])
        except Exception as exc:  # noqa: BLE001 — one city must not stop the rest
            return city, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    if result.get("ok"):
        return city, result

    # Consensus failed for every source; fall back to the primary provider so
    # the city keeps a usable answer instead of keeping only stale data.
    try:
        point = await open_meteo.fetch_point(city["lat"], city["lon"], member="open-meteo")
        if point.get("current") and point["current"].get("temp_c") is not None:
            return city, {
                "current": point["current"],
                "daily": point.get("daily") or [],
                "sunrise": point.get("sunrise"),
                "sunset": point.get("sunset"),
                "uv_index": point.get("uv_index"),
                "provider": "open-meteo",
                "ok": True,
                "providers": {
                    "members": {"open-meteo": point},
                    "services": {"open-meteo": point["current"]},
                    "sources_ok": ["open-meteo"],
                    "sources_failed": result.get("providers", {}).get("sources_failed", []),
                },
            }
    except Exception:  # noqa: BLE001
        pass
    return city, result


def _write_city(conn, city: dict, result: dict, now_iso: str) -> bool:
    current = result.get("current") or {}
    if current.get("temp_c") is None:
        return False

    conn.execute(
        """
        INSERT INTO current_weather (
          city_id, temp_c, feels_like_c, weather_code, humidity,
          wind_kmh, wind_dir, updated_at, provider
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(city_id) DO UPDATE SET
          temp_c=excluded.temp_c,
          feels_like_c=excluded.feels_like_c,
          weather_code=excluded.weather_code,
          humidity=excluded.humidity,
          wind_kmh=excluded.wind_kmh,
          wind_dir=excluded.wind_dir,
          updated_at=excluded.updated_at,
          provider=excluded.provider
        """,
        (
            city["id"],
            current.get("temp_c"),
            current.get("feels_like_c"),
            current.get("weather_code"),
            current.get("humidity"),
            current.get("wind_kmh"),
            current.get("wind_dir"),
            now_iso,
            (result.get("provider") or "aggregate")[:200],
        ),
    )

    for day in result.get("daily") or []:
        if not day.get("date"):
            continue
        conn.execute(
            """
            INSERT INTO daily_forecast (
              city_id, date, weather_code, temp_max_c, temp_min_c, precip_mm,
              precip_probability_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(city_id, date) DO UPDATE SET
              weather_code=excluded.weather_code,
              temp_max_c=excluded.temp_max_c,
              temp_min_c=excluded.temp_min_c,
              precip_mm=excluded.precip_mm,
              precip_probability_pct=excluded.precip_probability_pct
            """,
            (
                city["id"],
                day["date"],
                day.get("weather_code"),
                day.get("temp_max_c"),
                day.get("temp_min_c"),
                day.get("precip_mm"),
                day.get("precip_probability_pct"),
            ),
        )

    conn.execute(
        "DELETE FROM daily_forecast WHERE city_id = ? AND date < ?",
        (city["id"], datetime.now(TEHRAN).date().isoformat()),
    )

    providers = result.get("providers") or {}
    uv = current.get("uv_index")
    if uv is None:
        uv = result.get("uv_index")
    conn.execute(
        """
        INSERT INTO city_extras (
          city_id, uv_index, visibility_km, pressure_hpa, sunrise, sunset,
          providers_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(city_id) DO UPDATE SET
          uv_index=COALESCE(excluded.uv_index, city_extras.uv_index),
          visibility_km=COALESCE(excluded.visibility_km, city_extras.visibility_km),
          pressure_hpa=COALESCE(excluded.pressure_hpa, city_extras.pressure_hpa),
          sunrise=COALESCE(excluded.sunrise, city_extras.sunrise),
          sunset=COALESCE(excluded.sunset, city_extras.sunset),
          providers_json=excluded.providers_json,
          updated_at=excluded.updated_at
        """,
        (
            city["id"],
            current.get("uv_index", result.get("uv_index")),
            current.get("visibility_km"),
            current.get("pressure_hpa"),
            result.get("sunrise"),
            result.get("sunset"),
            dumps(providers),
            now_iso,
        ),
    )
    return True


async def sync_all_cities() -> dict:
    if _sync_lock.locked():
        return {"ok": True, "skipped": "sync already running"}

    async with _sync_lock:
        with get_db() as conn:
            cities = [dict(r) for r in conn.execute("SELECT * FROM cities WHERE important = 1 ORDER BY name_en")]

        if not cities:
            return {"ok": False, "error": "no cities"}

        semaphore = asyncio.Semaphore(SYNC_CONCURRENCY)
        pairs = await asyncio.gather(*(_sync_city(city, semaphore) for city in cities))

        now_iso = _now_iso()
        updated = 0
        failed: list[str] = []
        with get_db() as conn:
            for city, result in pairs:
                if _write_city(conn, city, result, now_iso):
                    updated += 1
                else:
                    failed.append(city["slug"])

            conn.execute(
                """
                INSERT INTO sync_meta (key, value) VALUES ('last_sync', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (now_iso,),
            )

    return {"ok": True, "updated": updated, "failed": failed, "at": now_iso}


async def enrich_city(city: dict, force: bool = False) -> dict:
    """Refresh AQI for a city and return cached extras (incl. provider consensus)."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM city_extras WHERE city_id = ?", (city["id"],)).fetchone()
    extras = dict(row) if row else {}

    aqi_at = extras.get("aqi_updated_at")
    aqi_fresh = False
    if aqi_at and not force:
        try:
            updated = datetime.fromisoformat(aqi_at)
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            from app.config import settings

            aqi_fresh = datetime.now(timezone.utc) - updated < timedelta(minutes=settings.extras_ttl_minutes)
        except ValueError:
            pass

    if aqi_fresh:
        return extras

    aq = await open_meteo.fetch_air_quality(city["lat"], city["lon"])
    if not aq or not aq.get("current"):
        return extras
    aqi = aq["current"].get("european_aqi")
    pm25 = aq["current"].get("pm2_5")
    now_iso = _now_iso()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO city_extras (city_id, aqi, pm25, aqi_updated_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(city_id) DO UPDATE SET
              aqi=excluded.aqi,
              pm25=excluded.pm25,
              aqi_updated_at=excluded.aqi_updated_at
            """,
            (city["id"], aqi, pm25, now_iso, now_iso),
        )
        row = conn.execute("SELECT * FROM city_extras WHERE city_id = ?", (city["id"],)).fetchone()
    return dict(row) if row else {}
