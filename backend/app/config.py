"""Settings from environment variables. See .env.example."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings

APP_NAME = "Columnwise"


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://columnwise:local-only-password@127.0.0.1:55432/columnwise"
    data_dir: Path = Path("/data")
    max_upload_mb: int = 100
    session_hours: int = 12
    cookie_secure: bool = False
    allowed_origins: str = "http://localhost:8090,http://127.0.0.1:8090"
    demo_mode: bool = False
    demo_email: str = "engineer@demo.example"
    demo_password: str = "demo-column"

    @property
    def libpq_url(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)

    @property
    def origins(self) -> set[str]:
        return {origin.strip().rstrip("/") for origin in self.allowed_origins.split(",") if origin.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
