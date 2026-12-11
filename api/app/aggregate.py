"""Cross-provider aggregation.

Every reachable free source is queried for a city, normalized to the same
shape, and reduced to one answer:

1. Members of the same service (e.g. the ECMWF / GFS / ICON runs of
   Open-Meteo) are averaged first, so a single service gets one vote
   regardless of how many endpoints it exposes.
2. Numeric fields are combined across services with a trimmed mean, which
   drops the lowest and highest service value when enough services report.
3. Conditions are reduced to coarse families (clear / cloudy / fog / drizzle /
   rain / snow / storm), voted on per service, then mapped back to a WMO code.
4. Daily rows are aligned by Tehran-local date and combined the same way.
5. When an OpenCode Go API key is configured, every provider response is
   then sent to the LLM, which makes the final decision; its values are
   clamped to the reported ranges (see app.llm_consensus). Any LLM failure
   keeps the deterministic consensus from steps 1-4.

A provider whose observation is stale (NASA POWER is reanalysis) is reported
but excluded from the answer.
"""

from __future__ import annotations

import asyncio
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.providers import (
    met_norway,
    nasa_power,
    open_meteo,
    openweather,
    seven_timer,
    tomorrow,
    visualcrossing,
    wttr,
)
from app.config import settings
from app.llm_consensus import apply_decision, fetch_decision
from app.weather_codes import code_for_group, group_from_code

TEHRAN = ZoneInfo("Asia/Tehran")
MAX_AGE_HOURS = float(os.getenv("AGGREGATE_MAX_AGE_HOURS", "6"))
PROVIDER_TIMEOUT = float(os.getenv("AGGREGATE_PROVIDER_TIMEOUT", "22"))

CURRENT_NUMERIC = (
    "temp_c",
    "feels_like_c",
    "humidity",
    "wind_kmh",
    "pressure_hpa",
    "visibility_km",
    "uv_index",
)

# name, service, fetch function, extra kwargs
PROVIDERS = (
    ("open-meteo", "open-meteo", open_meteo.fetch_point, {}),
    ("open-meteo-ecmwf", "open-meteo", open_meteo.fetch_point, {"models": "ecmwf_ifs025"}),
    ("open-meteo-gfs", "open-meteo", open_meteo.fetch_point, {"models": "gfs_seamless"}),
    ("open-meteo-icon", "open-meteo", open_meteo.fetch_point, {"models": "icon_seamless"}),
    ("openweathermap", "openweathermap", openweather.fetch, {}),
    ("tomorrow", "tomorrow", tomorrow.fetch, {}),
    ("visualcrossing", "visualcrossing", visualcrossing.fetch, {}),
    ("met-norway", "met-norway", met_norway.fetch, {}),
    ("7timer", "7timer", seven_timer.fetch, {}),
    ("wttr", "wttr", wttr.fetch, {}),
    ("nasa-power", "nasa-power", nasa_power.fetch, {}),
)


def _numbers(values):
    out = []
    for value in values:
        if value is None or isinstance(value, bool):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            out.append(number)
    return out


def _mean(values) -> float | None:
    nums = _numbers(values)
    if not nums:
        return None
    return round(sum(nums) / len(nums), 1)


def _robust_mean(values) -> float | None:
    """Mean after dropping the highest and lowest service when possible."""
    nums = sorted(_numbers(values))
    if not nums:
        return None
    if len(nums) >= 4:
        nums = nums[1:-1]
    return round(sum(nums) / len(nums), 1)


def _circular_mean(values) -> float | None:
    nums = _numbers(values)
    if not nums:
        return None
    x = sum(math.cos(math.radians(v)) for v in nums)
    y = sum(math.sin(math.radians(v)) for v in nums)
    if abs(x) < 1e-9 and abs(y) < 1e-9:
        return None
    return round((math.degrees(math.atan2(y, x)) + 360) % 360, 1)


def _parse_time(raw) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        # Open-Meteo returns Tehran-local timestamps without an offset.
        moment = moment.replace(tzinfo=TEHRAN)
    return moment


def _is_stale(result: dict, now: datetime) -> bool:
    moment = _parse_time(result.get("observed_at"))
    if moment is None:
        return False
    return now - moment > timedelta(hours=MAX_AGE_HOURS)


def _vote(pairs: list[tuple[str, str]], priority: dict[str, int]) -> str | None:
    """Most common family; ties go to the earliest-listed service."""
    if not pairs:
        return None
    counts = Counter(group for group, _ in pairs)
    best = max(counts.values())
    tied = {group for group, n in counts.items() if n == best}
    return min(
        tied,
        key=lambda group: min(priority[service] for g, service in pairs if g == group),
    )


def _combine_members(rows: list[dict]) -> dict:
    """Average the members that share one service."""
    out: dict = {}
    for field in CURRENT_NUMERIC:
        out[field] = _mean(row.get(field) for row in rows)
    out["wind_dir"] = _circular_mean(row.get("wind_dir") for row in rows)
    groups = [(row["group"], "member") for row in rows if row.get("group")]
    out["group"] = Counter(group for group, _ in groups).most_common(1)[0][0] if groups else None
    return out


def _pick_code(service_rows: list[dict], group: str | None) -> int | None:
    if not group:
        return None
    codes = Counter()
    for row in service_rows:
        code = row.get("weather_code")
        if isinstance(code, (int, float)) and group_from_code(int(code)) == group:
            codes[int(code)] += 1
    if codes:
        return codes.most_common(1)[0][0]
    return code_for_group(group)


def _daily_per_service(rows: list[dict]) -> dict[str, dict]:
    """Average same-service members by date; returns date -> aggregate row."""
    by_date: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("date"):
            by_date[row["date"]].append(row)
    out: dict[str, dict] = {}
    for day, members in by_date.items():
        groups = [(row["group"], "member") for row in members if row.get("group")]
        out[day] = {
            "date": day,
            "temp_max_c": _mean(row.get("temp_max_c") for row in members),
            "temp_min_c": _mean(row.get("temp_min_c") for row in members),
            "precip_mm": _mean(row.get("precip_mm") for row in members),
            # Only Open-Meteo members report a probability; None elsewhere is fine.
            "precip_probability_pct": _mean(
                row.get("precip_probability_pct") for row in members
            ),
            "group": Counter(g for g, _ in groups).most_common(1)[0][0] if groups else None,
        }
    return out


def _aggregate_daily(results: list[dict], priority: dict[str, int]) -> list[dict]:
    today = datetime.now(TEHRAN).date()
    rows_by_service: dict[str, list[dict]] = defaultdict(list)
    for result in results:
        if result.get("error") or result.get("reference"):
            continue
        rows_by_service[result["service"]].extend(result.get("daily") or [])

    # Average members that share a service before the cross-service vote.
    per_service = {
        service: _daily_per_service(rows) for service, rows in rows_by_service.items()
    }
    per_service = {service: days for service, days in per_service.items() if days}

    dates = sorted({day for days in per_service.values() for day in days if day >= today.isoformat()})
    out: list[dict] = []
    for day in dates[:7]:
        rows = [days[day] for days in per_service.values() if day in days]
        if not rows:
            continue
        groups = [
            (row["group"], service)
            for service, days in per_service.items()
            if day in days and (row := days[day]).get("group")
        ]
        group = _vote(groups, priority)
        tmax = _robust_mean(row.get("temp_max_c") for row in rows)
        tmin = _robust_mean(row.get("temp_min_c") for row in rows)
        if tmax is not None and tmin is not None and tmin > tmax:
            tmax, tmin = tmin, tmax
        precip = _robust_mean(row.get("precip_mm") for row in rows)
        probability = _robust_mean(row.get("precip_probability_pct") for row in rows)
        out.append(
            {
                "date": day,
                "weather_code": code_for_group(group),
                "group": group,
                "temp_max_c": tmax,
                "temp_min_c": tmin,
                "precip_mm": max(0.0, precip) if precip is not None else None,
                "precip_probability_pct": (
                    int(round(min(100.0, max(0.0, probability))))
                    if probability is not None
                    else None
                ),
                "sources": len(rows),
            }
        )
    return out


async def _fetch(name: str, fn, kwargs: dict, lat: float, lon: float) -> dict:
    try:
        result = await asyncio.wait_for(
            fn(lat, lon, member=name, **kwargs),
            timeout=PROVIDER_TIMEOUT,
        )
        if not isinstance(result, dict):
            raise TypeError("provider returned non-dict")
        result.setdefault("current", None)
        result.setdefault("daily", [])
        result.setdefault("error", None)
        return result
    except asyncio.TimeoutError:
        return {"member": name, "current": None, "daily": [], "error": "timeout"}
    except Exception as exc:  # noqa: BLE001 — one broken provider must not break the answer
        return {
            "member": name,
            "current": None,
            "daily": [],
            "error": f"{type(exc).__name__}: {exc}",
        }


def _agreement(service_current: dict[str, dict], key: str) -> dict:
    values = _numbers(row.get(key) for row in service_current.values())
    if not values:
        return {"spread": None, "sources": 0}
    return {"spread": round(max(values) - min(values), 1), "sources": len(values)}


async def aggregate_city(lat: float, lon: float) -> dict:
    """Query every configured source and return one consensus answer."""
    now = datetime.now(timezone.utc)
    results = await asyncio.gather(
        *(_fetch(name, fn, kwargs, lat, lon) for name, _, fn, kwargs in PROVIDERS)
    )
    for result, (name, service, _fn, _kwargs) in zip(results, PROVIDERS):
        result["member"] = result.get("member") or name
        result["service"] = result.get("service") or service

    priority: dict[str, int] = {}
    for index, (_name, service, _fn, _kwargs) in enumerate(PROVIDERS):
        priority.setdefault(service, index)

    usable = [
        result
        for result in results
        if not result.get("error") and result.get("current") and not _is_stale(result, now)
    ]

    by_service: dict[str, list[dict]] = defaultdict(list)
    for result in usable:
        by_service[result["service"]].append(result["current"])
    service_current = {service: _combine_members(rows) for service, rows in by_service.items()}

    current: dict = {}
    for field in CURRENT_NUMERIC:
        current[field] = _robust_mean(row.get(field) for row in service_current.values())
    current["wind_dir"] = _circular_mean(row.get("wind_dir") for row in service_current.values())

    group_votes = [
        (row["group"], service) for service, row in service_current.items() if row.get("group")
    ]
    group = _vote(group_votes, priority)
    current["group"] = group
    current["weather_code"] = _pick_code(by_service.get("open-meteo", []), group) or code_for_group(group)

    # Sunrise/sunset come from the Open-Meteo primary member; UV is consensus.
    primary = next((r for r in results if r["member"] == "open-meteo"), None) or {}
    uv = current.get("uv_index")
    if uv is None and primary.get("uv_index") is not None:
        uv = float(primary["uv_index"])

    daily = _aggregate_daily(results, priority)

    members = {
        result["member"]: {
            "service": result["service"],
            "error": result.get("error"),
            "observed_at": result.get("observed_at"),
            "current": result.get("current"),
        }
        for result in results
    }
    ok = [result["member"] for result in usable]
    failed = [
        {"member": result["member"], "error": result.get("error") or ("stale" if result.get("current") else "no data")}
        for result in results
        if result["member"] not in ok
    ]

    answer = {
        "current": current,
        "daily": daily,
        "sunrise": primary.get("sunrise"),
        "sunset": primary.get("sunset"),
        "uv_index": uv,
        "provider": "aggregate:" + "+".join(ok),
        "ok": bool(ok),
        "providers": {
            "members": members,
            "services": service_current,
            "agreement": {
                "temp_c": _agreement(service_current, "temp_c"),
                "humidity": _agreement(service_current, "humidity"),
                "wind_kmh": _agreement(service_current, "wind_kmh"),
            },
            "sources_ok": ok,
            "sources_failed": failed,
            "generated_at": now.isoformat(),
        },
    }

    # Final decision by the LLM (OpenCode Go): all provider responses go to
    # the model, which decides the stored values. The decision is clamped
    # to the reported ranges in apply_decision; any failure keeps the
    # deterministic consensus above.
    llm_meta: dict = {
        "enabled": bool(settings.llm_consensus_enabled and settings.opencode_api_key),
        "model": settings.opencode_model if settings.llm_consensus_enabled else None,
    }
    if llm_meta["enabled"] and ok:
        try:
            decision = await fetch_decision(results, current, daily, lat, lon)
            applied = apply_decision(decision, results, current, daily)
            if applied is None:
                raise ValueError("LLM decision had no usable current conditions")
            current, daily, decided_meta = applied
            answer["current"] = current
            answer["daily"] = daily
            answer["uv_index"] = current.get("uv_index") or answer["uv_index"]
            answer["provider"] = f"llm:{settings.opencode_model}+" + "+".join(ok)
            llm_meta.update(decided_meta)
            llm_meta["applied"] = True
        except Exception as exc:  # noqa: BLE001 — LLM down must not break the answer
            llm_meta["applied"] = False
            llm_meta["error"] = f"{type(exc).__name__}: {exc}"[:300]
    answer["providers"]["llm"] = llm_meta
    return answer
