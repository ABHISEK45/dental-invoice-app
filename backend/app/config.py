from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dental"
    # Comma-separated list of sites allowed to call the API from a browser.
    cors_origins: str = "http://localhost:5173"
    # Supabase project URL, e.g. https://abcd.supabase.co. Sign-in tokens are checked
    # against its public keys at {supabase_url}/auth/v1/.well-known/jwks.json.
    supabase_url: str = ""


settings = Settings()
