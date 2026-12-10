from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    project_name: str = "منصة وصل | Wasil Platform"
    version: str = "1.0.0"
    # Local `uvicorn` runs on the host; Compose overrides this with its `db` service hostname.
    database_url: str = "postgresql+asyncpg://healthchain:healthchain_dev_only@127.0.0.1:5432/healthchain"
    jwt_secret: str = "change-this-development-secret-before-deployment"
    jwt_expire_minutes: int = 60
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    medical_ai_api_key: str = ""
    medical_ai_base_url: str = "https://api.openai.com/v1"
    medical_ai_model: str = "gpt-4o-mini"


settings = Settings()
