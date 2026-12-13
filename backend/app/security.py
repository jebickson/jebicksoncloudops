import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from secrets import compare_digest
from uuid import UUID

import httpx
from fastapi import HTTPException, Request
from redis import Redis
from redis.exceptions import RedisError

REDACTIONS = [
    re.compile(r"(?i)(?:Bearer\s+)[^\s,;]+"),
    re.compile(
        r"(?i)\b(?:token|api[_-]?key|secret|password|authorization|database_url)\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
    ),
    re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|redis|https?)://[^\s/@]+:[^\s/@]+@[^\s]+"),
    re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]{12,}|AKIA[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b"
    ),
    re.compile(r"(?s)-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----"),
]


def redact(text):
    for pattern in REDACTIONS:
        text = pattern.sub("[REDACTED]", text)
    return text


@dataclass(frozen=True)
class Actor:
    id: str
    email: str = ""


def get_actor(request: Request):
    settings = request.app.state.settings
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not credential or len(credential) > 8192:
        raise HTTPException(401, "Sign in to access this workspace")
    if settings.demo:
        try:
            identifier = UUID(credential.removeprefix("demo:"))
            if credential.startswith("demo:") and identifier.version == 4:
                return Actor(str(identifier))
        except ValueError:
            pass
        raise HTTPException(401, "Open a demo workspace from the landing page")
    try:
        reply = httpx.get(
            settings.supabase_url.rstrip("/") + "/auth/v1/user",
            timeout=6,
            headers={"apikey": settings.supabase_service_role_key, "Authorization": f"Bearer {credential}"},
        )
        if reply.status_code == 200:
            user = reply.json()
            if user.get("email_confirmed_at"):
                return Actor(str(UUID(user["id"])), user.get("email", ""))
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(503, "Identity provider unavailable") from None
    raise HTTPException(401, "A valid, verified session is required")


class RateLimiter:
    def __init__(self, url):
        self.redis = Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) if url else None
        self.entries = OrderedDict()
        self.lock = threading.Lock()

    def allow(self, identity, limit):
        minute = int(time.time() / 60)
        key = f"jebicloudops:{minute}:{identity}"
        if self.redis:
            try:
                pipeline = self.redis.pipeline()
                pipeline.incr(key)
                pipeline.expire(key, 120)
                return pipeline.execute()[0] <= limit
            except RedisError:
                pass
        with self.lock:
            while self.entries and (len(self.entries) >= 20000 or next(iter(self.entries))[0] < minute):
                self.entries.popitem(last=False)
            local_key = (minute, identity)
            usage = self.entries.get(local_key, 0) + 1
            self.entries[local_key] = usage
            return usage <= limit


def check_token(expected, actual):
    return bool(expected and actual and compare_digest(expected.encode(), actual.encode()))
