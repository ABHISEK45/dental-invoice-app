from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dental"
    # Comma-separated list of sites allowed to call the API from a browser.
    cors_origins: str = "http://localhost:5173"
    # Supabase project URL, e.g. https://abcd.supabase.co. Sign-in tokens are checked
    # against its public keys at {supabase_url}/auth/v1/.well-known/jwks.json.
    supabase_url: str = ""
    # Secret for signing the expiring links to invoice PDFs that are shared by WhatsApp.
    # Use a long random value, e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
    share_secret: str = ""
    # The backend's public address, used in shared links. Defaults to the address the request came to.
    public_api_url: str = ""


settings = Settings()
