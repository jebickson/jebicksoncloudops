from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_mode: Literal["demo", "production"] = "demo"
    database_url: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    secret_encryption_key: str = ""
    github_webhook_secret: str = ""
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

    @model_validator(mode="after")
    def validate_configuration(self):
        if self.secret_encryption_key:
            Fernet(self.secret_encryption_key.encode())
        if self.container_agent_url and (
            self.container_agent_url not in {"http://127.0.0.1:8787", "http://localhost:8787"}
            or len(self.container_agent_token) < 32
            or not self.container_agent_team_id
        ):
            raise ValueError("The container agent requires a loopback URL and a strong shared token")
        if not self.demo:
            if not all(
                (
                    self.database_url,
                    self.supabase_url,
                    self.supabase_service_role_key,
                    self.secret_encryption_key,
                    self.origins,
                )
            ):
                raise ValueError(
                    "Production requires PostgreSQL, Supabase, encryption and explicit CORS origins"
                )
            target = urlsplit(self.supabase_url)
            if target.scheme != "https" or not target.netloc or target.username or target.path.rstrip("/"):
                raise ValueError("SUPABASE_URL must be an HTTPS project origin")
            if not self.database_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
                raise ValueError("DATABASE_URL must use PostgreSQL")
            for origin in self.origins:
                parsed = urlsplit(origin)
                loopback = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}
                if (
                    not (parsed.scheme == "https" or loopback)
                    or not parsed.netloc
                    or parsed.path
                    or parsed.query
                    or parsed.fragment
                    or parsed.username
                ):
                    raise ValueError("Set explicit HTTPS or loopback CORS origins")
        return self
