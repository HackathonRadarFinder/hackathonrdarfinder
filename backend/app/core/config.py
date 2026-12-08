<<<<<<< HEAD

=======
import ipaddress
>>>>>>> origin/develop
from functools import lru_cache
from typing import Literal

from pydantic import EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


<<<<<<< HEAD
=======
@lru_cache(maxsize=32)
def parse_trusted_proxy_networks(
    raw: str,
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks = []
    for item in raw.split(","):
        token = item.strip()
        if token:
            networks.append(ipaddress.ip_network(token, strict=False))
    return tuple(networks)


>>>>>>> origin/develop
class Settings(BaseSettings):
    # Database
    DATABASE_URL: str

<<<<<<< HEAD
=======
    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_driver(cls, value):
        if isinstance(value, str):
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value

>>>>>>> origin/develop
    # Authentication
    SECRET_KEY: str = Field(min_length=32)
    ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        ge=5,
        le=120,
    )

    # Application
    APP_NAME: str = "Hackathon Radar AI"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # API
    API_V1_PREFIX: str = "/api/v1"

<<<<<<< HEAD
    # Logging
    LOG_LEVEL: str = "INFO"

=======
    # Rate Limiting (per-process sliding window)
    RATE_LIMIT_ENABLED: bool = True
    TRUSTED_PROXY_IPS: str = ""

    @field_validator("TRUSTED_PROXY_IPS")
    @classmethod
    def validate_trusted_proxy_ips(cls, value):
        parse_trusted_proxy_networks(value)
        return value

    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    RATE_LIMIT_PUBLIC_LIMIT: int = Field(default=120, ge=1, le=10000)
    RATE_LIMIT_AUTH_ACCOUNT_LIMIT: int = Field(default=60, ge=1, le=10000)
    RATE_LIMIT_LOGIN_LIMIT: int = Field(default=10, ge=1, le=1000)
    RATE_LIMIT_REGISTER_LIMIT: int = Field(default=10, ge=1, le=1000)
    RATE_LIMIT_PASSWORD_RESET_LIMIT: int = Field(default=5, ge=1, le=1000)
    RATE_LIMIT_ADMIN_LIMIT: int = Field(default=30, ge=1, le=1000)

    # Logging
    LOG_LEVEL: str = "INFO"

    # Separate from optional event reminders; enabled only with an actual SMTP sender.
    PASSWORD_RESET_OTP_ENABLED: bool = False
    RESEND_API_KEY: SecretStr = SecretStr("")
>>>>>>> origin/develop
    EMAIL_MODE: Literal["disabled", "dry-run", "enabled"] = "disabled"
    SMTP_HOST: str = Field(default="", max_length=255)
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_TLS: Literal["starttls", "implicit"] = "starttls"
    SMTP_TIMEOUT: float = Field(default=10, gt=0, le=60)
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    EMAIL_FROM: EmailStr = "noreply@example.com"

    @field_validator("EMAIL_FROM", mode="before")
    @classmethod
    def validate_sender_header(cls, value):
        if isinstance(value, str) and any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Invalid sender header")
        return value

    @model_validator(mode="after")
    def validate_email_config(self):
        if any(ord(c) <= 32 or ord(c) == 127 for c in self.SMTP_HOST):
            raise ValueError("Invalid SMTP host")
        if any(ord(c) < 32 for c in self.SMTP_USERNAME):
            raise ValueError("Invalid SMTP configuration")
        if bool(self.SMTP_USERNAME) != bool(self.SMTP_PASSWORD.get_secret_value()):
            raise ValueError("SMTP username and password must be configured together")
        if self.EMAIL_MODE == "enabled" and not self.SMTP_HOST.strip():
            raise ValueError("Enabled email requires SMTP_HOST")
<<<<<<< HEAD
        return self

    model_config = SettingsConfigDict(
=======
        if self.PASSWORD_RESET_OTP_ENABLED and (
            not self.RESEND_API_KEY.get_secret_value().strip()
            or str(self.EMAIL_FROM) == "noreply@example.com"
        ):
            raise ValueError("OTP reset requires RESEND_API_KEY and a verified EMAIL_FROM")
        return self

    model_config = SettingsConfigDict(
        hide_input_in_errors=True,
>>>>>>> origin/develop
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
