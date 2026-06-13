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


settings = Settings()
