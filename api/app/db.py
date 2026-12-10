import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS cities (
  id INTEGER PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  name_en TEXT NOT NULL,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  important INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS current_weather (
  city_id INTEGER PRIMARY KEY REFERENCES cities(id),
  temp_c REAL,
  feels_like_c REAL,
  weather_code INTEGER,
  humidity REAL,
  wind_kmh REAL,
  wind_dir REAL,
  updated_at TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT 'open-meteo'
);

CREATE TABLE IF NOT EXISTS daily_forecast (
  city_id INTEGER NOT NULL REFERENCES cities(id),
  date TEXT NOT NULL,
  weather_code INTEGER,
  temp_max_c REAL,
  temp_min_c REAL,
  precip_mm REAL,
  precip_probability_pct REAL,
  PRIMARY KEY (city_id, date)
);

CREATE TABLE IF NOT EXISTS city_extras (
  city_id INTEGER PRIMARY KEY REFERENCES cities(id),
  aqi REAL,
  pm25 REAL,
  sunrise TEXT,
  sunset TEXT,
  uv_index REAL,
  visibility_km REAL,
  pressure_hpa REAL,
  providers_json TEXT,
  aqi_updated_at TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  email TEXT UNIQUE,
  password_hash TEXT,
  display_name TEXT NOT NULL DEFAULT '',
  first_name TEXT NOT NULL DEFAULT '',
  last_name TEXT NOT NULL DEFAULT '',
  is_admin INTEGER NOT NULL DEFAULT 0,
  kind TEXT NOT NULL DEFAULT 'guest' CHECK (kind IN ('guest', 'user')),
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS usage_events (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  endpoint TEXT NOT NULL,
  method TEXT NOT NULL,
  status_code INTEGER NOT NULL,
  cost_units INTEGER NOT NULL DEFAULT 1,
  ip_address TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_user_created ON usage_events(user_id, created_at);

CREATE TABLE IF NOT EXISTS api_keys (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL DEFAULT '',
  key_hash TEXT NOT NULL UNIQUE,
  key_prefix TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_used_at TEXT,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys(user_id);
"""


def _ensure_parent(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    _ensure_parent(settings.sqlite_path)
    conn = sqlite3.connect(settings.sqlite_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _drop_name_fa_if_present(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(cities)").fetchall()}
    if "name_fa" not in cols:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript(
        """
        CREATE TABLE cities_en (
          id INTEGER PRIMARY KEY,
          slug TEXT NOT NULL UNIQUE,
          name_en TEXT NOT NULL,
          lat REAL NOT NULL,
          lon REAL NOT NULL,
          important INTEGER NOT NULL DEFAULT 1
        );
        INSERT INTO cities_en (id, slug, name_en, lat, lon, important)
          SELECT id, slug, name_en, lat, lon, important FROM cities;
        DROP TABLE cities;
        ALTER TABLE cities_en RENAME TO cities;
        """
    )
    conn.execute("PRAGMA foreign_keys = ON")


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA)
        _drop_name_fa_if_present(conn)
        _ensure_column(conn, "city_extras", "aqi_updated_at", "TEXT")
        _ensure_column(conn, "daily_forecast", "precip_probability_pct", "REAL")
        _ensure_column(conn, "users", "first_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "last_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "is_admin", "INTEGER NOT NULL DEFAULT 0")


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return dict(row)


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def loads(text: str | None):
    if not text:
        return None
    return json.loads(text)