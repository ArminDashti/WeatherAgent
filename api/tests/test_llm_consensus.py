"""LLM consensus: the model's decision is clamped to provider evidence,
invalid codes/dates are rejected, missing fields fall back to the
deterministic consensus, and fenced replies still parse."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.llm_consensus import apply_decision, build_payload, parse_decision

TEHRAN = ZoneInfo("Asia/Tehran")
TODAY = datetime.now(TEHRAN).date().isoformat()
TOMORROW = (datetime.now(TEHRAN).date() + timedelta(days=1)).isoformat()


def _results():
    return [
        {
            "member": "open-meteo",
            "service": "open-meteo",
            "error": None,
            "current": {"temp_c": 20.0, "humidity": 30, "weather_code": 0, "group": "clear"},
            "daily": [
                {"date": TODAY, "temp_max_c": 25, "temp_min_c": 15, "precip_mm": 0,
                 "precip_probability_pct": 10, "weather_code": 0, "group": "clear"},
                {"date": TOMORROW, "temp_max_c": 26, "temp_min_c": 16, "precip_mm": 1,
                 "precip_probability_pct": 20, "weather_code": 2, "group": "cloudy"},
            ],
        },
        {
            "member": "wttr",
            "service": "wttr",
            "error": None,
            "current": {"temp_c": 22.0, "humidity": 40, "weather_code": 2, "group": "cloudy"},
            "daily": [
                {"date": TODAY, "temp_max_c": 27, "temp_min_c": 14, "precip_mm": 2,
                 "precip_probability_pct": None, "weather_code": 2, "group": "cloudy"},
                {"date": TOMORROW, "temp_max_c": 24, "temp_min_c": 17, "precip_mm": 0,
                 "precip_probability_pct": None, "weather_code": 3, "group": "cloudy"},
            ],
        },
        {
            "member": "nasa-power",
            "service": "nasa-power",
            "reference": True,
            "error": None,
            "current": {"temp_c": 99.0},
            "daily": [
                {"date": TODAY, "temp_max_c": 99, "temp_min_c": -50, "precip_mm": 99},
            ],
        },
    ]


def _det_current():
    return {"temp_c": 21.0, "feels_like_c": 21.0, "humidity": 35, "wind_kmh": 10,
            "wind_dir": 90, "weather_code": 0, "group": "clear"}


def _det_daily():
    return [
        {"date": TODAY, "temp_max_c": 26.0, "temp_min_c": 14.5, "precip_mm": 1.0,
         "precip_probability_pct": 10, "weather_code": 0, "group": "clear", "sources": 2},
        {"date": TOMORROW, "temp_max_c": 25.0, "temp_min_c": 16.5, "precip_mm": 0.5,
         "precip_probability_pct": 20, "weather_code": 2, "group": "cloudy", "sources": 2},
    ]


def test_model_values_are_clamped_to_provider_range():
    decision = {
        "current": {"temp_c": 500, "humidity": 95, "weather_code": 0, "group": "clear"},
        "daily": [],
        "confidence": "high",
        "reasoning": "providers agreed",
    }
    current, _, meta = apply_decision(decision, _results(), _det_current(), _det_daily())
    assert current["temp_c"] == 22.0  # hottest usable provider (NASA reference excluded)
    assert current["humidity"] == 40  # provider max, not the model's 95
    assert meta == {"confidence": "high", "reasoning": "providers agreed"}


def test_missing_fields_and_bad_codes_fall_back_to_deterministic():
    decision = {
        "current": {"weather_code": 999, "group": "bogus"},
        "daily": [
            {"date": TODAY, "temp_max_c": 10, "temp_min_c": 30, "weather_code": 999},
        ],
    }
    current, daily, _ = apply_decision(decision, _results(), _det_current(), _det_daily())
    assert current["temp_c"] == 21.0
    assert current["weather_code"] == 0 and current["group"] == "clear"
    # Model inverted min/max -> swapped back into a sane row.
    assert daily[0]["temp_min_c"] <= daily[0]["temp_max_c"]
    # Untouched day keeps the deterministic values.
    assert daily[1]["temp_max_c"] == 25.0


def test_invented_daily_dates_are_dropped():
    decision = {
        "current": {"temp_c": 21},
        "daily": [{"date": "1999-01-01", "temp_max_c": 1, "temp_min_c": 0}],
    }
    _, daily, _ = apply_decision(decision, _results(), _det_current(), _det_daily())
    assert [d["date"] for d in daily] == [TODAY, TOMORROW]


def test_no_usable_current_returns_none():
    assert apply_decision({}, _results(), _det_current(), _det_daily()) is None
    assert apply_decision({"current": {}}, _results(), _det_current(), _det_daily()) is None


def test_parse_decision_tolerates_fences_and_prose():
    assert parse_decision('```json\n{"current": {"temp_c": 1}}\n```')["current"]["temp_c"] == 1
    assert parse_decision('Here: {"a": 2} done') == {"a": 2}


def test_payload_strips_nones_and_marks_reference():
    payload = build_payload(_results(), _det_current(), _det_daily(), 35.69, 51.39)
    wttr = next(p for p in payload["provider_responses"] if p["member"] == "wttr")
    assert "precip_probability_pct" not in wttr["daily"][0]
    nasa = next(p for p in payload["provider_responses"] if p["member"] == "nasa-power")
    assert nasa["reference"] is True
