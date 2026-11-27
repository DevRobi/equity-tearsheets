"""Application configuration loaded from environment variables."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    sec_user_agent: str = "DevenIQ Research contact@example.com"
    finnhub_api_key: str = ""
    # financialdata.net — universe (symbol directory) source for OTC + international.
    # Set FINANCIALDATA_API_KEY in .env. SEC universe is never sourced from here.
    financialdata_api_key: str = ""
    # SEC fundamentals extraction backend: "edgar" (EdgarTools standardized
    # concepts — default) or "legacy" (hand-written XBRL, kept for rollback).
    # Both feed the same compute_all. EdgarTools fixed a ~2x TTM-inflation bug
    # in the legacy extractor (see archive/scripts/compare_sec_backends.py).
    sec_backend: str = "edgar"
    cache_dir: str = "./data/cache"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- Database ---
    # Async SQLAlchemy URL. Defaults to a local SQLite file (zero-ops dev).
    # For production scale, set e.g.
    #   DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/valueline
    database_url: str = "sqlite+aiosqlite:///./data/valueline.db"

    # --- Auth (JWT) ---
    jwt_secret: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days

    # --- Group screen (manual runs only; no in-process scheduler) ---
    screen_job_group: str = "group_screen"
    # Legacy env keys kept for compatibility; unused unless scheduler is re-enabled.
    scheduler_enabled: bool = False
    screen_job_interval_hours: int = 12
    screen_job_run_on_start: bool = False
    screen_job_cron: str = ""
    screen_job_strategies: str = "net_net"
    screen_job_markets: str = "sec,kr,jp"
    # Cap per-market universe scanned by the background job (protects Yahoo).
    screen_job_limit: int = 12000
    # Dev/LAN: allow the UI on any local host/port to call the API on :8000 directly.
    cors_origin_regex: str = (
        r"https?://(localhost|127\.0\.0\.1|\[::1\]|"
        r"192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"[\w.-]+)(:\d+)?"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cache_path(self) -> Path:
        p = Path(self.cache_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def screen_job_strategy_list(self) -> list[str]:
        return [s.strip() for s in self.screen_job_strategies.split(",") if s.strip()]

    @property
    def screen_job_market_list(self) -> list[str]:
        return [m.strip().lower() for m in self.screen_job_markets.split(",") if m.strip()]


settings = Settings()
