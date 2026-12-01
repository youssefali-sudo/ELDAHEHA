import base64
import binascii
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ELDAHEHA API"
    app_env: str = "development"
    database_url: str = "sqlite:///./eldaheha.db"
    jwt_secret_key: str | None = None
    data_encryption_key_b64: str | None = None
    media_service_url: str = "http://media:8080"
    media_internal_key: str | None = None
    media_signing_key: str | None = None
    media_storage_dir: str = "/var/lib/eldaheha/media"
    cors_origins: str = "https://localhost,capacitor://localhost,tauri://localhost,http://tauri.localhost,https://tauri.localhost,https://eldaheha-web.vercel.app,https://youssefali-sudo.github.io"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def production_secrets_are_configured(self):
        if self.app_env.lower() == "production":
            if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
                raise ValueError("Production must use PostgreSQL via DATABASE_URL")
            if not self.jwt_secret_key or len(self.jwt_secret_key.encode("utf-8")) < 32:
                raise ValueError("Production requires a JWT_SECRET_KEY of at least 32 bytes")
            if not self.media_internal_key or len(self.media_internal_key.encode("utf-8")) < 32:
                raise ValueError("Production requires a MEDIA_INTERNAL_KEY of at least 32 bytes")
            if not self.media_signing_key or len(self.media_signing_key.encode("utf-8")) != 32:
                raise ValueError("Production requires a MEDIA_SIGNING_KEY of exactly 32 bytes")
            if not self.data_encryption_key_b64:
                raise ValueError("Production requires DATA_ENCRYPTION_KEY_B64")
            try:
                encryption_key = base64.b64decode(self.data_encryption_key_b64, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ValueError("DATA_ENCRYPTION_KEY_B64 must be valid Base64") from exc
            if len(encryption_key) != 32:
                raise ValueError("DATA_ENCRYPTION_KEY_B64 must decode to exactly 32 bytes")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
