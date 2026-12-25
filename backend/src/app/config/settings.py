"""Environment-driven settings. Nothing secret has a usable default."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    mongodb_uri: str = Field(min_length=1)
    mongodb_db: str = "twiggy"
    jwt_secret: str = Field(min_length=32)

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.8-flash"
    voice_model: str = "gemini-3.8-flash-tts"
    voice_name: str = "en-in-csagent-5"

    public_api_url: str = "http://localhost:8000"
    port: int = 8000  # Many hosts choose this for us
    # Where Genie reaches the MCP server. It goes over HTTP like any other client. Default: this same server.
    mcp_url: str = ""
    cookie_secure: bool = False

    confirmation_ttl_seconds: int = 600
    session_ttl_hours: int = 24 * 7
    mcp_token_ttl_hours: int = 24 * 30
    # Seconds an order spends in each state before the simulator moves it on.
    sim_stage_seconds: dict[str, int] = {
        "PLACED": 15,
        "ACCEPTED": 20,
        "PREPARING": 45,
        "OUT_FOR_DELIVERY": 60,
    }
    sim_tick_seconds: float = 2.0

    @model_validator(mode="after")
    def _own_mcp_server(self) -> "Settings":
        self.mcp_url = self.mcp_url or f"http://127.0.0.1:{self.port}/mcp"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
