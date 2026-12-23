from functools import lru_cache

from pydantic import Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: PostgresDsn
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = Field(default="evabot-local", min_length=1)
    jwt_audience: str = Field(default="evabot-api", min_length=1)
    token_expire_minutes: int = Field(default=30, ge=1, le=60)
    enable_dev_token_endpoint: bool = False

    @field_validator("database_url")
    @classmethod
    def require_psycopg(cls, value: PostgresDsn) -> PostgresDsn:
        if value.scheme != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
