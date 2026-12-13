import base64
import hashlib
import logging
import smtplib
import ssl
from datetime import UTC, timedelta
from email.message import EmailMessage
from secrets import compare_digest, token_urlsafe
from threading import BoundedSemaphore
from typing import Annotated
from urllib.parse import urlencode

import httpx
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import store as db
from .security import ACCESS_TTL, ISSUER, Actor, access_claims, cookie_name, demo_identity, get_actor

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
SESSION_TTL = 30 * 24 * 3600
hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=2)
hash_slots = BoundedSemaphore(4)
dummy_hash = hasher.hash(token_urlsafe(32))
logger = logging.getLogger("jebicloudops.auth")

Password = Annotated[str, Field(min_length=12, max_length=128)]
Token = Annotated[str, Field(min_length=40, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr


class Login(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class Register(EmailInput):
    password: Password


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: Token
    password: Password


class ChangePassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    password: Password


class DemoInput(BaseModel):
    legacy_id: str = Field(default="", max_length=41)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password):
    with hash_slots:
        return hasher.hash(password)


def verify_password(password, stored):
    with hash_slots:
        try:
            return hasher.verify(stored or dummy_hash, password) and bool(stored)
        except VerificationError:
            return False


def production(request):
    config = request.app.state.settings
    if config.demo:
        raise HTTPException(404, "Account authentication is disabled in demo mode")
    return config


def rate_email(request, purpose, email):
    if not request.app.state.rate_limiter.allow(f"auth:{purpose}:{digest(email)}", 6):
        raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After": "60"})


def set_cookie(response, config, kind, value, ttl):
    response.set_cookie(
        cookie_name(config, kind),
        value,
        max_age=ttl,
        httponly=True,
        secure=config.secure_cookies,
        samesite="lax",
        path="/",
    )


def clear_cookie(response, config, kind):
    response.delete_cookie(
        cookie_name(config, kind), path="/", httponly=True, secure=config.secure_cookies, samesite="lax"
    )


def set_session(response, config, user_id, session_id, refresh, remaining):
    now = db.utcnow()
    ttl = min(ACCESS_TTL, remaining)
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": "workspace",
            "sub": user_id,
            "sid": session_id,
            "iat": now,
            "exp": now + timedelta(seconds=ttl),
            "jti": db.new_id(),
        },
        config.jwt_secret_key,
        algorithm="HS256",
    )
    set_cookie(response, config, "access", token, ttl)
    set_cookie(response, config, "refresh", refresh, remaining)


def row(connection, statement):
    return connection.execute(statement).mappings().first()


def issue_session(connection, user_id):
    session_id = db.new_id()
    expiry = db.utcnow() + timedelta(seconds=SESSION_TTL)
    connection.execute(insert(db.auth_sessions).values(id=session_id, user_id=user_id, expires_at=expiry))
    refresh = issue_refresh(connection, session_id, expiry)
    return session_id, refresh


def issue_refresh(connection, session_id, expiry):
    refresh = token_urlsafe(48)
    connection.execute(
        insert(db.refresh_tokens).values(
            id=db.new_id(),
            session_id=session_id,
            token_hash=digest(refresh),
            expires_at=expiry,
        )
    )
    return refresh


def send_email(config, destination, purpose, token):
    link = config.app_url + "/auth/reset#" + urlencode({"purpose": purpose, "token": token})
    subject = "Verify your JebiCloudOps email" if purpose == "verify" else "Reset your JebiCloudOps password"
    body = f"Open the link to continue. It expires in 30 minutes.\n\n{link}\n"
    if config.resend_api_key:
        try:
            result = httpx.post(
                "https://api.resend.com/emails",
                timeout=8,
                follow_redirects=False,
                headers={"Authorization": f"Bearer {config.resend_api_key}"},
                json={"from": config.email_from, "to": [destination], "subject": subject, "text": body},
            )
            result.raise_for_status()
        except httpx.HTTPError:
            logger.warning("Account email delivery failed")
        return
    mail = EmailMessage()
    mail["From"] = config.smtp_from_email
    mail["To"] = destination
    mail["Subject"] = subject
    mail.set_content(body)
    tls = ssl.create_default_context()
    try:
        smtp = (
            smtplib.SMTP_SSL(config.smtp_host, config.smtp_port, timeout=8, context=tls)
            if config.smtp_port == 465
            else smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=8)
        )
        with smtp:
            if config.smtp_port != 465:
                smtp.starttls(context=tls)
            if config.smtp_username:
                smtp.login(config.smtp_username, config.smtp_password)
            smtp.send_message(mail)
    except (OSError, ValueError, smtplib.SMTPException):
        logger.warning("Account email delivery failed")


def action_email(connection, jobs, config, user, table, purpose):
    token = token_urlsafe(48)
    connection.execute(delete(table).where(table.c.user_id == user["id"]))
    connection.execute(
        insert(table).values(
            id=db.new_id(),
            user_id=user["id"],
            token_hash=digest(token),
            expires_at=db.utcnow() + timedelta(minutes=30),
        )
    )
    jobs.add_task(send_email, config, user["email"], purpose, token)


@router.get("/config")
def auth_config(request: Request):
    config = request.app.state.settings
    return {
        "demo": config.demo,
        "email": not config.demo and config.email_enabled,
        "github": not config.demo and config.github_enabled,
    }


@router.post("/demo")
def open_demo(data: DemoInput, request: Request, response: Response):
    config = request.app.state.settings
    if not config.demo:
        raise HTTPException(404, "Demo mode is disabled")
    identity = demo_identity(request.cookies.get(cookie_name(config, "demo"), ""))
    if not identity:
        legacy = demo_identity(data.legacy_id.removeprefix("demo:"))
        # Adopt only an existing demo profile from installations that stored its ID in the browser.
        if legacy:
            with request.app.state.engine.connect() as connection:
                identity = connection.scalar(select(db.profiles.c.id).where(db.profiles.c.id == legacy))
        set_cookie(response, config, "demo", identity or db.new_id(), 365 * 24 * 3600)
    return {"demo": True}


@router.post("/register", status_code=201)
def register(data: Register, request: Request, response: Response, jobs: BackgroundTasks):
    config = production(request)
    email = str(data.email).casefold()
    rate_email(request, "register", email)
    user_id = db.new_id()
    credential = None if config.email_enabled else hash_password(data.password)
    with request.app.state.engine.begin() as connection:
        create = sqlite_insert if connection.dialect.name == "sqlite" else pg_insert
        inserted = connection.execute(
            create(db.users)
            .values(id=user_id, email=email, password_hash=credential)
            .on_conflict_do_nothing(index_elements=[db.users.c.email])
        )
        if config.email_enabled:
            user = row(connection, select(db.users).where(db.users.c.email == email).with_for_update())
            if not user["email_verified_at"]:
                action_email(connection, jobs, config, user, db.email_verification_tokens, "verify")
            return {"verification_required": True}
        if not inserted.rowcount:
            raise HTTPException(409, "An account with that email already exists")
        session_id, refresh = issue_session(connection, user_id)
    set_session(response, config, user_id, session_id, refresh, SESSION_TTL)
    return {"verification_required": False}


@router.post("/login")
def login(data: Login, request: Request, response: Response):
    config = production(request)
    email = str(data.email).casefold()
    rate_email(request, "login", email)
    with request.app.state.engine.begin() as connection:
        user = row(connection, select(db.users).where(db.users.c.email == email).with_for_update())
        if not verify_password(data.password, user["password_hash"] if user else None):
            raise HTTPException(401, "Email or password is incorrect")
        if config.email_enabled and not user["email_verified_at"]:
            raise HTTPException(403, "Check your email for a verification link")
        if hasher.check_needs_rehash(user["password_hash"]):
            connection.execute(
                update(db.users)
                .where(db.users.c.id == user["id"])
                .values(
                    password_hash=hash_password(data.password),
                )
            )
        session_id, refresh = issue_session(connection, user["id"])
    set_session(response, config, user["id"], session_id, refresh, SESSION_TTL)
    return {"status": "authenticated"}


@router.post("/refresh")
def refresh_session(request: Request, response: Response):
    config = production(request)
    token = request.cookies.get(cookie_name(config, "refresh"), "")
    if not 40 <= len(token) <= 100:
        raise HTTPException(401, "Your session expired")
    remaining = 0
    with request.app.state.engine.begin() as connection:
        candidate = row(
            connection, select(db.refresh_tokens).where(db.refresh_tokens.c.token_hash == digest(token))
        )
        if not candidate:
            raise HTTPException(401, "Your session expired")
        session = row(
            connection,
            select(db.auth_sessions)
            .where(
                db.auth_sessions.c.id == candidate["session_id"],
                db.auth_sessions.c.revoked_at.is_(None),
                db.auth_sessions.c.expires_at > db.utcnow(),
            )
            .with_for_update(),
        )
        if not session:
            raise HTTPException(401, "Your session expired")
        consumed = connection.execute(
            update(db.refresh_tokens)
            .where(
                db.refresh_tokens.c.id == candidate["id"],
                db.refresh_tokens.c.used_at.is_(None),
                db.refresh_tokens.c.expires_at > db.utcnow(),
            )
            .values(used_at=db.utcnow())
        )
        if not consumed.rowcount:
            connection.execute(
                update(db.auth_sessions)
                .where(db.auth_sessions.c.id == session["id"])
                .values(revoked_at=db.utcnow())
            )
        else:
            expiry = session["expires_at"]
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=UTC)
            remaining = int((expiry - db.utcnow()).total_seconds())
            if remaining >= 1:
                refresh = issue_refresh(connection, session["id"], session["expires_at"])
    if not consumed.rowcount or remaining < 1:
        raise HTTPException(401, "Your session expired")
    set_session(response, config, session["user_id"], session["id"], refresh, remaining)
    return {"status": "refreshed"}


@router.post("/logout")
def logout(request: Request, response: Response):
    config = request.app.state.settings
    if not config.demo:
        claims = access_claims(request)
        token = request.cookies.get(cookie_name(config, "refresh"), "")
        with request.app.state.engine.begin() as connection:
            session_ids = {claims[1]} if claims else set()
            if 40 <= len(token) <= 100:
                token_session = connection.scalar(
                    select(db.refresh_tokens.c.session_id).where(
                        db.refresh_tokens.c.token_hash == digest(token)
                    )
                )
                if token_session:
                    session_ids.add(token_session)
            if session_ids:
                connection.execute(
                    update(db.auth_sessions)
                    .where(db.auth_sessions.c.id.in_(session_ids))
                    .values(revoked_at=db.utcnow())
                )
    for kind in ("access", "refresh", "oauth"):
        clear_cookie(response, config, kind)
    return {"status": "signed_out"}


@router.get("/me")
def identity(request: Request, actor: Annotated[Actor, Depends(get_actor)]):
    return {"id": actor.id, "email": actor.email, "demo": request.app.state.settings.demo}


@router.post("/forgot-password", status_code=202)
def forgot_password(data: EmailInput, request: Request, jobs: BackgroundTasks):
    config = production(request)
    email = str(data.email).casefold()
    rate_email(request, "recover", email)
    if config.email_enabled:
        with request.app.state.engine.begin() as connection:
            user = row(connection, select(db.users).where(db.users.c.email == email).with_for_update())
            if user:
                table = (
                    db.password_reset_tokens if user["email_verified_at"] else db.email_verification_tokens
                )
                purpose = "reset" if user["email_verified_at"] else "verify"
                action_email(connection, jobs, config, user, table, purpose)
    return {"status": "accepted"}


def accept_email_token(data, request, table):
    production(request)
    with request.app.state.engine.begin() as connection:
        token = row(connection, select(table).where(table.c.token_hash == digest(data.token)))
        if not token:
            raise HTTPException(400, "This link is invalid or expired")
        # Lock the user first, matching the order used when issuing a replacement link.
        user = row(connection, select(db.users).where(db.users.c.id == token["user_id"]).with_for_update())
        consumed = connection.execute(
            update(table)
            .where(
                table.c.id == token["id"],
                table.c.used_at.is_(None),
                table.c.expires_at > db.utcnow(),
            )
            .values(used_at=db.utcnow())
        )
        if not user or not consumed.rowcount:
            raise HTTPException(400, "This link is invalid or expired")
        connection.execute(
            update(db.users)
            .where(db.users.c.id == user["id"])
            .values(
                password_hash=hash_password(data.password),
                email_verified_at=user["email_verified_at"] or db.utcnow(),
            )
        )
        for pending in (db.password_reset_tokens, db.email_verification_tokens):
            connection.execute(delete(pending).where(pending.c.user_id == user["id"]))
        connection.execute(
            update(db.auth_sessions)
            .where(db.auth_sessions.c.user_id == user["id"])
            .values(revoked_at=db.utcnow())
        )
    return {"status": "updated"}


@router.post("/reset-password")
def reset_password(data: Confirm, request: Request):
    return accept_email_token(data, request, db.password_reset_tokens)


@router.post("/verify-email")
def verify_email(data: Confirm, request: Request):
    return accept_email_token(data, request, db.email_verification_tokens)


@router.put("/password")
def change_password(
    data: ChangePassword, request: Request, response: Response, actor: Annotated[Actor, Depends(get_actor)]
):
    config = production(request)
    rate_email(request, "change", actor.id)
    with request.app.state.engine.begin() as connection:
        user = row(connection, select(db.users).where(db.users.c.id == actor.id).with_for_update())
        if not user or not verify_password(data.current_password, user["password_hash"]):
            raise HTTPException(400, "Current password is incorrect")
        connection.execute(
            update(db.users)
            .where(db.users.c.id == actor.id)
            .values(password_hash=hash_password(data.password))
        )
        for pending in (db.password_reset_tokens, db.email_verification_tokens):
            connection.execute(delete(pending).where(pending.c.user_id == actor.id))
        connection.execute(
            update(db.auth_sessions)
            .where(db.auth_sessions.c.user_id == actor.id)
            .values(revoked_at=db.utcnow())
        )
        session_id, refresh = issue_session(connection, actor.id)
    set_session(response, config, actor.id, session_id, refresh, SESSION_TTL)
    return {"status": "updated"}


@router.get("/github")
def github_start(request: Request):
    config = production(request)
    if not config.github_enabled:
        raise HTTPException(404, "GitHub sign-in is unavailable")
    verifier = token_urlsafe(48)
    state = token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    redirect = RedirectResponse(
        "https://github.com/login/oauth/authorize?"
        + urlencode(
            {
                "client_id": config.github_client_id,
                "redirect_uri": config.app_url + "/api/auth/github/callback",
                "scope": "user:email",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        ),
        status_code=303,
    )
    oauth = jwt.encode(
        {
            "state": state,
            "verifier": verifier,
            "aud": "github-oauth",
            "iss": ISSUER,
            "exp": db.utcnow() + timedelta(minutes=10),
        },
        config.jwt_secret_key,
        algorithm="HS256",
    )
    set_cookie(redirect, config, "oauth", oauth, 600)
    return redirect


def github_identity(config, code, verifier):
    try:
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            exchange = client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": config.github_client_id,
                    "client_secret": config.github_client_secret,
                    "code": code,
                    "code_verifier": verifier,
                    "redirect_uri": config.app_url + "/api/auth/github/callback",
                },
            )
            exchange.raise_for_status()
            token = exchange.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
            account = client.get("https://api.github.com/user", headers=headers)
            emails = client.get("https://api.github.com/user/emails", headers=headers)
            account.raise_for_status()
            emails.raise_for_status()
            email = next(entry["email"] for entry in emails.json() if entry["verified"] and entry["primary"])
            return str(int(account.json()["id"])), str(EmailInput(email=email).email).casefold()
    except (httpx.HTTPError, ValueError, KeyError, TypeError, StopIteration):
        raise HTTPException(502, "GitHub sign-in was unable to verify the account") from None


@router.get("/github/callback")
def github_callback(request: Request, state: str = "", code: str = ""):
    config = production(request)
    if not config.github_enabled:
        raise HTTPException(404, "GitHub sign-in is unavailable")
    failure = RedirectResponse(config.app_url + "/auth/login?error=github", status_code=303)
    clear_cookie(failure, config, "oauth")
    nonce = request.cookies.get(cookie_name(config, "oauth"), "")
    if not state or not code or len(state) > 100 or len(code) > 300 or len(nonce) > 4096:
        return failure
    try:
        claims = jwt.decode(
            nonce,
            config.jwt_secret_key,
            algorithms=["HS256"],
            issuer=ISSUER,
            audience="github-oauth",
            options={"require": ["exp", "iss", "aud", "state", "verifier"]},
        )
        if not compare_digest(claims["state"], state):
            return failure
        github_id, email = github_identity(config, code, claims["verifier"])
    except (jwt.InvalidTokenError, HTTPException, TypeError):
        return failure
    with request.app.state.engine.begin() as connection:
        user = row(connection, select(db.users).where(db.users.c.github_id == github_id).with_for_update())
        if not user:
            existing = row(connection, select(db.users).where(db.users.c.email == email).with_for_update())
            if existing:
                # Linking an existing password account requires its valid session.
                try:
                    actor = get_actor(request)
                except HTTPException:
                    return failure
                if actor.id != existing["id"] or existing["github_id"]:
                    return failure
                user_id = existing["id"]
                connection.execute(
                    update(db.users)
                    .where(db.users.c.id == user_id)
                    .values(github_id=github_id, email_verified_at=db.utcnow())
                )
            else:
                user_id = db.new_id()
                connection.execute(
                    insert(db.users).values(
                        id=user_id,
                        email=email,
                        github_id=github_id,
                        email_verified_at=db.utcnow(),
                    )
                )
        else:
            user_id = user["id"]
        session_id, refresh = issue_session(connection, user_id)
    response = RedirectResponse(config.app_url + "/workspace/overview", status_code=303)
    clear_cookie(response, config, "oauth")
    set_session(response, config, user_id, session_id, refresh, SESSION_TTL)
    return response
