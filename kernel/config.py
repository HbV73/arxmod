from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+asyncmy://routeplanner:routeplanner@127.0.0.1:3307/dispatcher"
    api_version_header: str = "v1"
    log_level: str = "INFO"
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14
    password_hash_iterations: int = 390000


@lru_cache
def get_settings() -> Settings:
    return Settings()
