"""Application configuration loaded from environment variables.

All settings are typed via Pydantic v2 BaseSettings. No secrets are
hardcoded here — every value comes from the environment (or .env).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Runtime configuration.

    Environment variables are read automatically by Pydantic Settings.
    A `.env` file in the project root is also loaded if present.
    """

    # Application
    api_title: str = "API Sentinel"
    api_description: str = "OpenAPI-driven API testing platform"

    # Database
    database_url: str = "postgresql+asyncpg://api_sentinel:api_sentinel@localhost:5432/api_sentinel"

    # Redis (wired in Docker for now; reserved for Phase 2)
    redis_url: str = "redis://localhost:6379/0"

    # Safety: allowed target hosts for the execution engine (comma-separated).
    # Default is localhost only. Refuse any base_url whose host is not in this list.
    allowed_hosts: str = "localhost,127.0.0.1"

    # Safety: non-GET methods are blocked unless explicitly enabled.
    allow_non_get_methods: bool = False

    # Safety: per-request timeout in seconds.
    request_timeout: int = 10

    # Safety: maximum response body size in bytes.
    max_response_size: int = 1_048_576

    # Safety: maximum number of requests per run.
    max_requests_per_run: int = 1000

    # Safety: bounded concurrency.
    max_concurrency: int = 10

    # Security: key for encrypting stored test identity credentials (Fernet).
    encryption_key: str = ""

    # Security: demo API fixed mode (no seeded flaws) for false-positive testing.
    demo_fixed_mode: bool = False

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }

    @property
    def allowed_hosts_list(self) -> list[str]:
        """Return the allowlist as a list of stripped, lowercase host strings."""
        return [h.strip().lower() for h in self.allowed_hosts.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()
