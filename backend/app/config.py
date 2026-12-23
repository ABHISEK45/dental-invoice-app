from urllib.parse import quote

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dental"
    # Optional: the database password on its own. When set, it goes into DATABASE_URL in place of
    # any password there, so the address can stay fixed and the password needs no escaping.
    db_password: str = ""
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

    @field_validator("database_url")
    @classmethod
    def use_psycopg3(cls, url: str) -> str:
        """Hosts give postgres:// or postgresql://; SQLAlchemy needs the driver's name too."""
        scheme, separator, rest = url.strip().partition("://")
        return f"postgresql+psycopg://{rest}" if separator and scheme in ("postgres", "postgresql") else url

    @model_validator(mode="after")
    def fill_in_password(self) -> "Settings":
        password = self.db_password.strip()
        if password:
            scheme, _, rest = self.database_url.partition("://")
            credentials, at, address = rest.rpartition("@")
            if at:
                user = credentials.split(":", 1)[0]
                self.database_url = f"{scheme}://{user}:{quote(password, safe='')}@{address}"
        return self

    @field_validator("share_secret")
    @classmethod
    def long_enough(cls, secret: str) -> str:
        """A guessable secret would let anyone open any clinic's invoices."""
        if secret and (len(secret) < 32 or secret.startswith("change-me")):
            raise ValueError("SHARE_SECRET must be a random value of at least 32 characters")
        return secret


settings = Settings()
