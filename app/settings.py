"""Application settings loaded from environment variables."""

from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the URL shortener service."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    public_base_url: AnyHttpUrl = Field(default="http://localhost:8000")

    # REDIS
    redis_url: str = Field(default="redis://localhost:6379/0")
    redis_connect_timeout: float = Field(default=5.0, gt=0)
    redis_socket_timeout: float = Field(default=15.0, gt=0)
    redis_retry_delay: float = Field(default=2.0, gt=0)
    analytics_stream: str = Field(default="url-shortener:visits", min_length=1)
    analytics_consumer_group: str = Field(
        default="url-shortener-analytics", min_length=1
    )
    analytics_consumer_name: str = Field(default="analytics-worker", min_length=1)
    analytics_stream_maxlen: int = Field(default=1_000_000, ge=0)
    analytics_batch_size: int = Field(default=100, ge=1, le=1_000)
    analytics_metrics_port: int = Field(default=8001, ge=1, le=65_535)
    redirect_cache_prefix: str = Field(default="url-shortener:redirect:", min_length=1)
    redirect_cache_ttl: int = Field(default=1_800, ge=1)
    stats_cache_prefix: str = Field(default="url-shortener:stats:", min_length=1)
    stats_cache_ttl: int = Field(default=30, ge=1)

    # SENTRY
    sentry_dsn: str | None = None
    sentry_environment: str = Field(default="development", min_length=1)
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    # DB
    database_url: str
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
    def limit_database_connections(self) -> Settings:
        """Keep one application instance within its 20-connection budget."""

        if self.pool_size + self.max_overflow > 20:
            raise ValueError("POOL_SIZE + MAX_OVERFLOW cannot exceed 20 per instance")
        return self


settings = Settings()
