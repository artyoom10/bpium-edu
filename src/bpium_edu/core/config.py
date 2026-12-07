from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BPIUM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    api_token: SecretStr | None = None
    docs_enabled: bool = True
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:8501"])
    ml_mode: Literal["local", "colab", "external"] = "local"
    database_url: SecretStr | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def empty_is_none(cls, value):
        return None if value == "" else value

    @model_validator(mode="after")
    def secure_production(self):
        if "*" in self.cors_origins:
            raise ValueError("Specify explicit CORS origins")
        if self.environment == "production":
            if not self.api_token or len(self.api_token.get_secret_value()) < 32:
                raise ValueError("Production requires an API token of at least 32 characters")
            if any(not origin.startswith("https://") for origin in self.cors_origins):
                raise ValueError("Production CORS origins must use HTTPS")
        return self


class UISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BPIUM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    backend_url: AnyHttpUrl = "http://127.0.0.1:8000"
    api_token: SecretStr | None = None
    request_timeout_seconds: float = Field(default=10, gt=0, le=60)

    @model_validator(mode="after")
    def protect_credentials(self):
        url = self.backend_url
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("Backend URL must not contain credentials, query or fragment")
        if url.scheme != "https" and url.host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Remote backend must use HTTPS")
        return self
