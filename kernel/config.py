from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKENDS = {
    "postgresql": "postgresql",
    "postgresql+psycopg": "postgresql",
    "mysql": "mysql",
    "mysql+asyncmy": "mysql",
    "mongodb": "mongodb",
    "mongodb+srv": "mongodb",
    "redis": "redis",
    "rediss": "redis",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    environment: Literal["development", "testing", "production"] = "development"
    database_url: SecretStr = SecretStr("postgresql://localhost:5432/arxmod")
    db_timeout: float = Field(default=5, ge=1, le=120)
    db_pool_size: int = Field(default=10, ge=1, le=500)
    cors_origins: list[str] = []
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    enabled_modules: list[str] | None = None
    api_version_header: Literal["v1"] = "v1"

    @property
    def backend(self) -> str:
        return BACKENDS[self.database_url.get_secret_value().split(":", 1)[0]]

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        raw = self.database_url.get_secret_value()
        try:
            scheme, host, path = raw.split(":", 1)[0], urlsplit(raw).hostname, urlsplit(raw).path
            if (
                scheme not in BACKENDS
                or not host
                or (self.backend != "redis" and not path.strip("/"))
            ):
                raise ValueError
        except ValueError:
            raise ValueError("Invalid DATABASE_URL scheme, host or database") from None
        if self.environment == "production" and "database_url" not in self.model_fields_set:
            raise ValueError("Production requires DATABASE_URL")
        for origin in self.cors_origins:
            u = urlsplit(origin)
            if (
                u.scheme not in ("http", "https")
                or not u.hostname
                or "*" in origin
                or u.path
                or u.query
                or u.fragment
                or u.username
            ):
                raise ValueError("Specify exact CORS origins")
        return self
