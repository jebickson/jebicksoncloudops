import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Environment = Literal["production", "staging"]
Role = Literal["admin", "developer", "viewer"]
Severity = Literal["info", "warning", "error"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Project(Input):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=1000)
    repository_url: str = Field(default="", max_length=250)
    framework: Literal["Next.js", "FastAPI", "Node.js", "React", "Other"] = "Next.js"
    branch: str = Field(
        default="main", min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"
    )
    build_command: str = Field(default="", max_length=250)
    start_command: str = Field(default="", max_length=250)
    environment: Environment = "production"

    @field_validator("repository_url")
    @classmethod
    def github_only(cls, url):
        if url and not re.fullmatch(
            r"https://github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}/?", url
        ):
            raise ValueError("Enter an HTTPS GitHub repository URL")
        return url.rstrip("/")


class Deployment(Input):
    environment: Environment = "production"
    use_provider: bool = False


class Variable(Input):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[A-Z_][A-Z0-9_]*$")
    value: str = Field(min_length=1, max_length=8192)
    environment: Environment


class Team(Input):
    name: str = Field(min_length=2, max_length=100)


class Invite(Input):
    email: str = Field(min_length=3, max_length=250, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    role: Role


class MemberRole(Input):
    role: Role


class AcceptInvite(Input):
    token: str = Field(min_length=32, max_length=100)


class Profile(Input):
    display_name: str = Field(min_length=2, max_length=100)
    theme: Literal["dark", "light"] = "dark"
    notifications: bool = True


class Assistant(Input):
    topic: Literal["deployment", "logs", "docker", "pipeline", "kubernetes"]
    message: str = Field(default="", max_length=4000)
    external: bool = False


class Budget(Input):
    monthly: float = Field(gt=0, le=1000000)


class Database(Input):
    name: str = Field(min_length=2, max_length=100)


class Credential(Input):
    token: str = Field(min_length=20, max_length=500)
