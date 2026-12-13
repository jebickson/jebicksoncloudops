import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from secrets import compare_digest
from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select, true

from . import store as db

ACCESS_TTL = 10 * 60
ISSUER = "jebicloudops"


def cookie_name(settings, kind):
    return f"__Host-jebi-{kind}" if settings.secure_cookies else f"jebi_{kind}"


def access_claims(request):
    settings = request.app.state.settings
    token = request.cookies.get(cookie_name(settings, "access"), "")
    if not token or len(token) > 4096:
        return None
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=["HS256"],
            issuer=ISSUER,
            audience="workspace",
            options={"require": ["exp", "iat", "sub", "sid", "jti", "iss", "aud"]},
        )
        return str(UUID(claims["sub"])), str(UUID(claims["sid"]))
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        return None


def demo_identity(value):
    try:
        key = UUID(value)
        if key.version == 4:
            return str(key)
    except (ValueError, TypeError, AttributeError):
        pass
    return None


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
    email_verified: bool = False


def get_actor(request: Request):
    settings = request.app.state.settings
    if settings.demo:
        identifier = demo_identity(request.cookies.get(cookie_name(settings, "demo"), ""))
        if identifier:
            return Actor(identifier)
        raise HTTPException(401, "Open a demo workspace from the landing page")
    claims = access_claims(request)
    if claims:
        user_id, session_id = claims
        with request.app.state.engine.connect() as connection:
            user = connection.execute(
                select(db.users.c.email, db.users.c.email_verified_at)
                .join(db.auth_sessions, db.users.c.id == db.auth_sessions.c.user_id)
                .where(
                    db.users.c.id == user_id,
                    db.auth_sessions.c.id == session_id,
                    db.auth_sessions.c.revoked_at.is_(None),
                    db.auth_sessions.c.expires_at > db.utcnow(),
                    db.users.c.email_verified_at.is_not(None) if settings.email_enabled else true(),
                )
            ).first()
        if user:
            return Actor(user_id, user.email or "", user.email_verified_at is not None)
    raise HTTPException(401, "Sign in to access this workspace")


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
