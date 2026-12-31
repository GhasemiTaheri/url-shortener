"""Application settings loaded from environment variables."""

from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the URL shortener service."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str
    public_base_url: AnyHttpUrl = Field(default="http://localhost:8000")
    pool_size: int = Field(default=10, ge=1)
    max_overflow: int = Field(default=10, ge=0)
    pool_timeout: int = Field(default=30, gt=0)

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, value: str) -> str:
        """Reject unsupported database URLs at application startup."""

        if not value.startswith(("postgresql://", "postgresql+")):
            raise ValueError("DATABASE_URL must use PostgreSQL")
        return value

    @model_validator(mode="after")
    def limit_database_connections(self) -> "Settings":
        """Keep one application instance within its 20-connection budget."""

        if self.pool_size + self.max_overflow > 20:
            raise ValueError("POOL_SIZE + MAX_OVERFLOW cannot exceed 20 per instance")
        return self


settings = Settings()
