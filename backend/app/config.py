from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    exa_api_key: str = ""
    hunter_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    judge_model: str = "claude-sonnet-4-6"
    database_url: str = "postgresql+asyncpg://gtm:gtm@localhost:5432/gtm"
    run_live_tests: bool = False

    # deploy confs - all default to local-dev behavior
    db_ssl: bool = False  # managed Postgres (Supabase/Cloud SQL) needs SSL, flip on in prod
    cors_origins: str = "http://localhost:3000"  # comma separated, set to the deployed frontend origin

    # abuse fence on the public demo's credit spending endpoints.
    # set rate_limit_per_min <= 0 to disable. in memory so it's per instance.
    rate_limit_per_min: int = 5  # per client IP
    global_limit_per_hour: int = 100  # across all callers, bounds worstcase spend


settings = Settings()
