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