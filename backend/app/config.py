from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dental"
    # Comma-separated list of sites allowed to call the API from a browser.
    cors_origins: str = "http://localhost:5173"


settings = Settings()
