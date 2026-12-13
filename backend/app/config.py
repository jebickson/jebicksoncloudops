from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def postgres_url(raw: str, *, direct: bool = False):
    if raw.startswith("postgres://"):
        raw = raw.replace("postgres://", "postgresql://", 1)
    try:
        url = make_url(raw)
    except (ArgumentError, ValueError):
        raise ValueError("Use a valid PostgreSQL connection URL") from None
    if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.host or not url.database:
        raise ValueError("Use a PostgreSQL connection URL")
    if direct and "-pooler." in url.host:
        raise ValueError("Set DIRECT_DATABASE_URL to the direct PostgreSQL endpoint for migrations")
    sslmode = url.query.get("sslmode", "verify-full")
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("The PostgreSQL connection must require TLS")
    options = {"sslmode": sslmode}
    if sslmode in {"verify-ca", "verify-full"} and "sslrootcert" not in url.query:
        options["sslrootcert"] = "system"
    return url.set(drivername="postgresql+psycopg").update_query_dict(options)


def validate_origin(value: str):
    parsed = urlsplit(value)
    port = parsed.port
    loopback = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
    if (
        not (parsed.scheme == "https" or loopback)
        or not parsed.hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or "*" in parsed.netloc
        or port == 0
    ):
        raise ValueError("Use explicit HTTPS or local loopback origins")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore", hide_input_in_errors=True)

    app_mode: Literal["demo", "production"] = "demo"
    database_url: str = ""
    direct_database_url: str = ""
    jwt_secret_key: str = ""
    app_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    secret_encryption_key: str = ""
    github_webhook_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    resend_api_key: str = ""
    email_from: str = ""
    github_workflow: str = ""
    render_api_key: str = ""
    render_services: dict[str, str] = {}
    redis_url: str = ""
    metrics_token: str = ""
    demo_database_url: str = "sqlite:///./demo.db"
    container_agent_url: str = ""
    container_agent_token: str = ""
    container_agent_team_id: str = ""
    kubernetes_team_id: str = ""
    kubernetes_namespace: str = ""
    prometheus_url: str = ""
    prometheus_team_ids: set[str] = set()
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"

    @property
    def demo(self) -> bool:
        return self.app_mode == "demo"

    @property
    def origins(self) -> list[str]:
        return [value.strip().rstrip("/") for value in self.cors_origins.split(",") if value.strip()]

    @property
    def email_enabled(self) -> bool:
        return bool((self.smtp_host and self.smtp_from_email) or (self.resend_api_key and self.email_from))

    @property
    def github_enabled(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)

    @property
    def secure_cookies(self) -> bool:
        return self.app_url.startswith("https://")

    @model_validator(mode="after")
    def validate_configuration(self):
        if not self.demo and not {"app_url", "cors_origins"}.issubset(self.model_fields_set):
            raise ValueError("Set APP_URL and CORS_ORIGINS explicitly in production")
        if self.secret_encryption_key:
            Fernet(self.secret_encryption_key.encode())
        self.app_url = self.app_url.rstrip("/")
        validate_origin(self.app_url)
        for origin in self.origins:
            validate_origin(origin)
        if bool(self.smtp_host) != bool(self.smtp_from_email):
            raise ValueError("Set both SMTP_HOST and SMTP_FROM_EMAIL to enable email")
        if bool(self.resend_api_key) != bool(self.email_from):
            raise ValueError("Set both RESEND_API_KEY and EMAIL_FROM to enable Resend")
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("SMTP credentials require both username and password")
        if bool(self.github_client_id) != bool(self.github_client_secret):
            raise ValueError("GitHub OAuth requires both client ID and client secret")
        if self.container_agent_url and (
            self.container_agent_url not in {"http://127.0.0.1:8787", "http://localhost:8787"}
            or len(self.container_agent_token) < 32
            or not self.container_agent_team_id
        ):
            raise ValueError("The container agent requires a loopback URL and a strong shared token")
        if not self.demo:
            if not (
                self.database_url and self.secret_encryption_key and len(self.jwt_secret_key.encode()) >= 32
            ):
                raise ValueError(
                    "Production requires DATABASE_URL, a strong JWT_SECRET_KEY and SECRET_ENCRYPTION_KEY"
                )
            if self.app_url not in self.origins:
                raise ValueError("CORS_ORIGINS must include APP_URL")
            postgres_url(self.database_url)
            if self.direct_database_url:
                postgres_url(self.direct_database_url, direct=True)
        return self
