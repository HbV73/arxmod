from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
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


class Credential(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1)
    tenant: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    roles: frozenset[str] = frozenset()
    expires_at: int = Field(gt=0)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    app_name: str = "ArxMod"
    app_version: str = "0.6.0"
    environment: Literal["development", "testing", "production"] = "development"
    database_url: SecretStr = SecretStr("postgresql://localhost:5432/arxmod")
    mysql_server_public_key: str | None = None
    db_timeout: float = Field(default=5, ge=1, le=120)
    db_pool_size: int = Field(default=10, ge=1, le=500)
    cors_origins: list[str] = []
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    enabled_modules: list[str] | None = None
    enabled_extensions: list[str] = []
    features: frozenset[
        Literal[
            "auth",
            "rbac",
            "tenancy",
            "events",
            "jobs",
            "scheduler",
            "accounts",
            "files",
            "notifications",
            "cache",
            "audit",
            "rate_limit",
        ]
    ] = frozenset()
    services_path: str = Field(default=".arx-services.sqlite3", min_length=1)
    open_registration: bool = False
    access_seconds: int = Field(default=900, ge=60, le=86400)
    session_seconds: int = Field(default=604800, ge=60, le=31536000)
    requests_per_minute: int = Field(default=120, ge=1)
    auth_per_minute: int = Field(default=20, ge=1)
    file_limit: int = Field(default=5242880, ge=1, le=52428800)
    auth_tokens: dict[str, Credential] = Field(default_factory=dict, repr=False)
    role_permissions: dict[str, frozenset[str]] = {}
    queue_path: str = Field(default="arx-jobs.sqlite3", min_length=1)
    api_version_header: Literal["v1"] = "v1"

    @property
    def backend(self) -> str:
        return BACKENDS[self.database_url.get_secret_value().split(":", 1)[0]]

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        import re

        for feature, dependency in (("tenancy", "auth"), ("rbac", "auth"), ("scheduler", "jobs")):
            if dependency == "auth" and "accounts" in self.features:
                continue
            if feature in self.features and dependency not in self.features:
                raise ValueError(f"{feature} requires {dependency}")
        if self.open_registration and (
            "accounts" not in self.features or "tenancy" in self.features
        ):
            raise ValueError("Public registration requires single-tenant accounts")
        if self.services_path == ":memory:" or self.session_seconds < self.access_seconds:
            raise ValueError("Invalid services file or session lifetime")
        if "jobs" in self.features and self.queue_path == ":memory:":
            raise ValueError("Jobs require a persistent file")
        if "auth" in self.features and not self.auth_tokens:
            raise ValueError("Configure AUTH_TOKENS")
        for digest, record in self.auth_tokens.items():
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Expected SHA-256 token fingerprint")
            if "tenancy" in self.features and not record.tenant:
                raise ValueError("Every token needs a tenant")
            if record.roles and (
                "rbac" not in self.features or record.roles - self.role_permissions.keys()
            ):
                raise ValueError("Roles require RBAC and explicit permission mappings")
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
