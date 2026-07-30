"""
Central application configuration.
All values are overridable via environment variables or a `.env` file.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    APP_NAME: str = "FortiGuardian"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # --- FortiGate connection ---
    FORTIGATE_HOST: str = "192.168.1.99"
    FORTIGATE_PORT: int = 443
    FORTIGATE_API_TOKEN: str = "CHANGE_ME"
    FORTIGATE_VERIFY_SSL: bool = False

    # --- Syslog listener ---
    SYSLOG_HOST: str = "0.0.0.0"
    SYSLOG_PORT: int = 5514

    # --- Storage ---
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/fortiguardian.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    # --- AI / Agent backend ---
    AI_PROVIDER: str = "ollama"  # "ollama" | "claude"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-6"

    # --- Reports ---
    REPORTS_DIR: str = "./data/reports"
    DEFAULT_REPORT_LANGUAGE: str = "ar"  # "ar" | "en"

    # --- API server ---
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()
