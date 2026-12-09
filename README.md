# WeatherAgent

Iran-focused weather WebUI + REST API. Dark+ and light themes (sidebar toggle, follows the OS by default), no auth, SQLite cache.

## Stack

| Piece | Tech |
|-------|------|
| API | FastAPI + SQLite + APScheduler |
| WebUI | Vite + React + Tailwind + Leaflet |
| Weather | Open-Meteo (ECMWF/GFS/ICON) + OpenWeatherMap + Tomorrow.io + Visual Crossing + MET Norway + 7Timer! + wttr.in + NASA POWER |

## How the answer is aggregated

The stored current conditions and daily forecast are a consensus, not a single
provider's output. On each sync the API queries every reachable source, then:

1. Averages members of the same service (the four Open-Meteo model runs count
   as one vote).
2. Combines numeric fields across services with a trimmed mean — with four or
   more services the coldest and warmest values are dropped, so one bad source
   cannot move the answer.
3. Reduces conditions to clear / cloudy / fog / drizzle / rain / snow / storm,
   votes per service, and maps the winner back to a WMO code.
4. Aligns daily rows by Tehran-local date and applies the same rules.

NASA POWER is reanalysis and typically lags, so it is reported as a reference
member but excluded from the answer when its latest sample is older than
`AGGREGATE_MAX_AGE_HOURS` (default 6). The city page lists every provider and
the temperature spread across services.

## Secrets (Infisical)

Project: **Example Project** · env: **dev** · path: `/`

| Name | Use |
|------|-----|
| `OPENWEATHERMAP_API_KEY` | Aggregated current + 3-hourly forecast |
| `TOMORROW_API_KEY` | Aggregated current + daily forecast |
| `VISUALCROSSING_API_KEY` | Aggregated current + daily forecast |

Open-Meteo, MET Norway, 7Timer!, wttr.in and NASA POWER need no key, so the
consensus still works when the commercial keys are absent. Copy `.env.example` →
`.env` and fill names from Infisical (never commit `.env`).

## Run (Docker)

```bash
docker compose up -d --build --force-recreate
```

- WebUI: http://localhost:8781
- API: http://localhost:8780/api/health

## Run (local)

```bash
# API
cd api
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
$env:SQLITE_PATH="..\data\weather.db"
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8780

# WebUI
cd webui
npm install --prefer-offline --no-audit --no-fund
npm run dev
```

## Pages

- `/` — Iran map + current temps for important cities
- `/forecast` — grid: City, Today, Tomorrow, Su/Mo…
- `/cities/:slug` — city detail + per-provider consensus breakdown

## API

- `GET /api/health`
- `GET /api/cities`
- `GET /api/forecast`
- `GET /api/cities/{slug}`
- `POST /api/sync`

### Weather for any location

Pass a location — coordinates or a place name — and get one consensus answer
back. Unlike `/api/cities/{slug}` this does not need a seeded city: it runs
the same cross-provider aggregation live for the requested point and adds
hourly forecast, air quality, sun times, and plain-language advisories.

```bash
# by coordinates
curl "http://localhost:8780/api/location?lat=35.69439&lon=51.42151&days=7&hours=24"
# by place name (first geocoding hit)
curl "http://localhost:8780/api/location?q=Shiraz"
# same, as POST with a JSON body (also available as GET /api/weather)
curl -X POST http://localhost:8780/api/location \
  -H 'Content-Type: application/json' \
  -d '{"lat": 29.61, "lon": 52.54, "days": 3, "hours": 12}'
# resolve a name to candidate coordinates first
curl "http://localhost:8780/api/location/search?q=Tehran&count=3"
```

Parameters: `lat` (-90–90) + `lon` (-180–180), or `q` (place name);
`days` 1–7 (default 7), `hours` 0–48 (default 24). Errors: `400` when
neither/both-partial coordinates are given, `404` for an unknown place,
`422` for out-of-range values, `502` when no provider returns data.

Response (excerpt):

```json
{
  "location": {"lat": 35.69439, "lon": 51.42151, "name": "Tehran",
               "country": "Iran", "timezone": "Asia/Tehran",
               "nearest_city": {"slug": "tehran", "name_en": "Tehran", "distance_km": 3.0},
               "matched_city": true},
  "current": {"temp_c": -1.7, "temp_f": 28.9, "feels_like_c": -3.2,
              "humidity": 37.2, "wind_kmh": 11.7, "wind_compass": "NNW",
              "pressure_hpa": 1015.4, "visibility_km": 13.2,
              "uv_index": 0.0, "uv_label": "Low",
              "weather_code": 0, "label_en": "Clear", "group": "clear"},
  "sun": {"sunrise": "2026-12-10T07:02", "sunset": "2026-12-10T16:51"},
  "air_quality": {"aqi": 76, "pm25": 33.6, "category": "Poor"},
  "hourly": [{"time": "2026-12-10T00:00", "temp_c": 0.0, "precip_mm": 0.0,
              "wind_kmh": 3.3, "label_en": "Clear"}],
  "daily": [{"date": "2026-12-10", "temp_max_c": 6.6, "temp_min_c": -2.5,
             "precip_mm": 0.0, "label_en": "Clear", "sources": 4}],
  "highlights": ["Freezing temperatures — dress warmly.", "Poor air quality …"],
  "summary": "-1.7°C and clear, wind 11.7 km/h from the NNW. Today -2.5–6.6°C.",
  "providers": {"sources_ok": ["open-meteo", "…"], "sources_failed": [],
                "agreement": {"temp_c": {"spread": 18.0, "sources": 4}}},
  "cached": false
}
```

Notes: daily dates are Tehran-local (`Asia/Tehran`), matching the seeded-city
endpoints. Results are cached in memory per ~1 km cell for
`LOCATION_CACHE_MINUTES` (default 10; set `0` to disable) and returned with
`"cached": true`.