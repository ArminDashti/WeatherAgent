# WMO weather interpretation codes (Open-Meteo)
CODES = {
    0: "Clear",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight showers",
    81: "Showers",
    82: "Violent showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail",
}

# Coarse condition families, used to build a cross-provider consensus.
GROUPS = ("clear", "cloudy", "fog", "drizzle", "rain", "snow", "storm")

_GROUP_BY_CODE = {
    0: "clear",
    1: "clear",
    2: "cloudy",
    3: "cloudy",
    45: "fog",
    48: "fog",
    51: "drizzle",
    53: "drizzle",
    55: "drizzle",
    56: "drizzle",
    57: "drizzle",
    61: "rain",
    63: "rain",
    65: "rain",
    66: "rain",
    67: "rain",
    71: "snow",
    73: "snow",
    75: "snow",
    77: "snow",
    80: "rain",
    81: "rain",
    82: "rain",
    85: "snow",
    86: "snow",
    95: "storm",
    96: "storm",
    99: "storm",
}

# A stable WMO code used when providers agree on a family but not a code.
_CODE_BY_GROUP = {
    "clear": 0,
    "cloudy": 2,
    "fog": 45,
    "drizzle": 53,
    "rain": 63,
    "snow": 73,
    "storm": 95,
}

# Ordered so the more severe keyword wins when a provider's text mentions
# several (e.g. "light rain and snow").
_TEXT_KEYWORDS = (
    ("storm", ("thunder", "storm", "tstorm")),
    ("snow", ("snow", "sleet", "blizzard", "ice pellet", "flurr")),
    ("drizzle", ("drizzle",)),
    ("rain", ("rain", "shower", "precip", "wet")),
    ("fog", ("fog", "mist", "haze", "smoke")),
    ("cloudy", ("cloud", "overcast")),
    ("clear", ("clear", "sunny", "fair")),
)


def label(code: int | None) -> str:
    if code is None:
        return "—"
    return CODES.get(int(code), "Unknown")


def group_from_code(code: int | None) -> str | None:
    """Map a WMO code to a coarse family."""
    if code is None:
        return None
    try:
        return _GROUP_BY_CODE.get(int(code))
    except (TypeError, ValueError):
        return None


def group_from_text(text: str | None) -> str | None:
    """Map free-form provider condition text or symbol codes to a family."""
    if not text:
        return None
    lowered = str(text).lower()
    for family, keywords in _TEXT_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return family
    return None


def group_from_any(value) -> str | None:
    """Best-effort family for a provider that may report codes or text."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if 0 <= int(value) <= 99:
            return group_from_code(int(value))
        return None
    return group_from_text(str(value))


def code_for_group(group_name: str | None) -> int | None:
    if not group_name:
        return None
    return _CODE_BY_GROUP.get(group_name)
