
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    # Application
    APP_NAME: str = "SecureAuth-TOTP"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    # Explicit local QA approval; never enables activation outside development.
    TOTP_ACTIVATION_APPROVED: bool = False

    # PostgreSQL
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str
    DB_PASSWORD: SecretStr
    DB_NAME: str = "secureauth_app"

    # Testing
    TEST_DB_NAME: str = "secureauth_test"

    # TV4: persistent Fernet key, absent by default (fail closed on secret use).
    TOTP_ENCRYPTION_KEY: SecretStr | None = None

    # TV5: persistent, independent 32-byte Base64URL HMAC key; absent fails closed.
    SECURITY_IDENTIFIER_HMAC_KEY: SecretStr | None = None

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )

    @property
    def test_database_url(self) -> URL:
        return self.database_url.set(
            database=self.TEST_DB_NAME
        )


settings = Settings()
