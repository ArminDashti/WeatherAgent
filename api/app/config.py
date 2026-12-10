from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sqlite_path: str = "data/weather.db"
    sync_interval_minutes: int = 15
    extras_ttl_minutes: int = 15
    cors_origins: str = "http://localhost:8781,http://127.0.0.1:8781"
    openweathermap_api_key: str = ""
    tomorrow_api_key: str = ""
    visualcrossing_api_key: str = ""
    # Optional accounts: guests are auto-provisioned (no login wall); sessions
    # last this many days. The admin token gates GET /api/admin/accounts
    # (empty = endpoint disabled).
    account_session_days: int = 90
    accounting_admin_token: str = ""
    # Default admin account seeded on startup (override in .env for real deploys).
    admin_email: str = "weather@weather.local"
    admin_password: str = "weather@weather.local"
    admin_first_name: str = "admin"
    admin_last_name: str = "admin"


settings = Settings()