"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
MCP_SERVER_SCRIPT = PROJECT_ROOT / "mcp_server" / "server.py"

# Load .env from project root without overriding explicitly exported env vars
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _to_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    groq_api_key: str
    groq_model: str
    amadeus_client_id: str
    amadeus_client_secret: str
    amadeus_base_url: str
    demo_mode: bool
    database_path: Path
    flight_agent_url: str
    hotel_agent_url: str
    activity_agent_url: str
    a2a_timeout_seconds: int
    osm_user_agent: str
    http_timeout_seconds: int = 15

    @property
    def has_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and not key.startswith("your_")

    @property
    def has_groq_key(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key) and not key.startswith("your_")

    @property
    def has_llm_key(self) -> bool:
        return self.has_gemini_key or self.has_groq_key

    @property
    def active_llm_provider(self) -> str:
        if self.has_gemini_key:
            return "gemini"
        if self.has_groq_key:
            return "groq"
        return "none"

    @property
    def has_amadeus_credentials(self) -> bool:
        cid = self.amadeus_client_id.strip()
        secret = self.amadeus_client_secret.strip()
        return (
            bool(cid)
            and bool(secret)
            and not cid.startswith("your_")
            and not secret.startswith("your_")
        )


def get_settings() -> Settings:
    """Return current configuration read from environment variables."""
    db_raw = os.getenv("DATABASE_PATH", "data/tripmate.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
        amadeus_client_id=os.getenv("AMADEUS_CLIENT_ID", ""),
        amadeus_client_secret=os.getenv("AMADEUS_CLIENT_SECRET", ""),
        amadeus_base_url=os.getenv(
            "AMADEUS_BASE_URL", "https://test.api.amadeus.com"
        ).rstrip("/"),
        demo_mode=_to_bool(os.getenv("DEMO_MODE"), default=True),
        database_path=db_path,
        flight_agent_url=os.getenv("FLIGHT_AGENT_URL", "http://127.0.0.1:8001").rstrip(
            "/"
        ),
        hotel_agent_url=os.getenv("HOTEL_AGENT_URL", "http://127.0.0.1:8002").rstrip(
            "/"
        ),
        activity_agent_url=os.getenv(
            "ACTIVITY_AGENT_URL", "http://127.0.0.1:8003"
        ).rstrip("/"),
        a2a_timeout_seconds=int(os.getenv("A2A_TIMEOUT_SECONDS", "45")),
        osm_user_agent=os.getenv(
            "OSM_USER_AGENT", "TripMateAI-PortfolioDemo/1.0 (contact: local-dev@example.com)"
        ),
    )
