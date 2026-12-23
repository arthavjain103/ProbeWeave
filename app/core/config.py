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

    # Phase 6 admin dashboard auth (single admin password, env-only).
    # Both must be set or auth fails closed (login/protected APIs return 503).
    admin_password: str = ""
    session_secret: str = ""
    session_cookie_name: str = "sentinel_session"
    session_max_age_seconds: int = 28800
    session_cookie_secure: bool = False
    # Maximum uploaded spec size in bytes (default 2 MiB).
    max_spec_upload_bytes: int = 2_097_152

    # Security: demo API fixed mode (no seeded flaws) for false-positive testing.
    demo_fixed_mode: bool = False

    # LLM gateway (Phase 4). Disabled by default — zero LLM calls when false.
    llm_enabled: bool = False

    # LLM provider: "fake" | "groq" | "openai"
    llm_provider: str = "fake"
    # Model name (used for cost calculation).
    llm_model: str = "gpt-4o-mini"
    # API key (never logged).
    llm_api_key: str = ""
    # Base URL (for OpenAI-compatible endpoints).
    llm_base_url: str = "https://api.openai.com/v1"

    # Per-run token budget across all LLM calls including retries.
    llm_token_budget: int = 5000
    # Per-call timeout in seconds.
    llm_timeout: int = 30
    # Max retries per LLM call.
    llm_max_retries: int = 2

    # Feature flags (only active when llm_enabled=true).
    llm_extra_edge_cases: bool = False
    llm_root_cause: bool = False
    llm_triage: bool = False
    # Phase 7: LLM-proposed RBAC role-permission matrices (QA approval required).
    llm_rbac_matrix: bool = False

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
