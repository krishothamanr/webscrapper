from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    exa_api_key: str = ""
    serper_api_key: str = ""
    llm_api_key: str = ""
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-120b"
    llm_small_model: str = "openai/gpt-oss-20b"
    llm_reasoning_effort: str | None = None
    github_token: str | None = None
    origin_secret: str | None = None
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "profile_scout"
    smtp_user: str = ""
    smtp_password: str = ""
    app_url: str = "http://localhost:5173"
    cookie_secure: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
