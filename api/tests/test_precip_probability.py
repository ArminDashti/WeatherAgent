"""Precipitation-probability aggregation: Open-Meteo members average,
other providers (no probability) must not wipe the value out, and the
result is clamped to 0-100."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.aggregate import _aggregate_daily, _daily_per_service

TEHRAN = ZoneInfo("Asia/Tehran")
TODAY = datetime.now(TEHRAN).date().isoformat()
TOMORROW = (datetime.now(TEHRAN).date() + timedelta(days=1)).isoformat()


def _result(service, daily):
    return {"service": service, "error": None, "daily": daily}


def test_members_of_one_service_are_averaged():
    rows = [
        {"date": TODAY, "group": "rain", "precip_probability_pct": 40},
        {"date": TODAY, "group": "rain", "precip_probability_pct": 60},
        {"date": TODAY, "group": "rain", "precip_probability_pct": None},
    ]
    per_service = _daily_per_service(rows)
    assert per_service[TODAY]["precip_probability_pct"] == 50.0


def test_probability_survives_cross_service_consensus():
    results = [
        _result(
            "open-meteo",
            [
                {"date": TODAY, "group": "snow", "temp_max_c": 1, "temp_min_c": -2,
                 "precip_mm": 3, "precip_probability_pct": 80},
                {"date": TOMORROW, "group": "rain", "temp_max_c": 8, "temp_min_c": 2,
                 "precip_mm": 1, "precip_probability_pct": 30},
            ],
        ),
        # Other providers report amounts but no probability.
        _result(
            "wttr",
            [
                {"date": TODAY, "group": "snow", "temp_max_c": 0, "temp_min_c": -3,
                 "precip_mm": 2},
                {"date": TOMORROW, "group": "rain", "temp_max_c": 7, "temp_min_c": 1,
                 "precip_mm": 0},
            ],
        ),
    ]
    out = _aggregate_daily(results, {"open-meteo": 0, "wttr": 1})
    by_date = {d["date"]: d for d in out}
    assert by_date[TODAY]["precip_probability_pct"] == 80
    assert by_date[TODAY]["weather_code"] == 73  # snow family representative
    assert by_date[TOMORROW]["precip_probability_pct"] == 30


def test_probability_is_clamped():
    results = [
        _result(
            "open-meteo",
            [{"date": TODAY, "group": "rain", "temp_max_c": 5, "temp_min_c": 1,
              "precip_mm": 9, "precip_probability_pct": 140}],
        )
    ]
    out = _aggregate_daily(results, {"open-meteo": 0})
    assert out[0]["precip_probability_pct"] == 100
