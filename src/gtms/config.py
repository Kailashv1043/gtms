from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://gtms:gtms@localhost:5432/gtms"
    test_database_url: str = "postgresql+psycopg://gtms:gtms@localhost:5432/gtms_test"

    # Signs the session cookie. Required: there is deliberately no default, so a
    # missing .env fails loudly instead of running with a guessable key.
    secret_key: str
    session_cookie_secure: bool = False
    session_max_age_seconds: int = 60 * 60 * 12

    base_currency: str = "INR"
    timezone: str = "Asia/Kolkata"

    login_max_failures: int = 5
    login_window_seconds: int = 15 * 60

    # The public website's API, for importing quote requests. The key must match
    # ADMIN_API_KEY on the website. Both unset means import is switched off.
    website_api_url: str | None = None
    website_api_key: str | None = None


settings = Settings()
