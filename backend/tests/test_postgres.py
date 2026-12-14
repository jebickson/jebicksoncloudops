import os
from pathlib import Path
from secrets import token_hex
from time import monotonic, sleep
from uuid import uuid4

import pytest
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app import store
from app.config import Settings, postgres_url
from app.main import create_app


def test_alembic_preserves_legacy_rows_and_production_workspaces(monkeypatch):
    raw = os.environ.get("POSTGRES_TEST_ADMIN_URL")
    if not raw:
        pytest.skip("Set POSTGRES_TEST_ADMIN_URL to a disposable, TLS-enabled PostgreSQL server")
    admin_url = postgres_url(raw, direct=True)
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    database_name = "jebi_test_" + uuid4().hex
    with admin.connect() as connection:
        connection.exec_driver_sql(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)).as_string()
        )
        connection.execute(
            text("""
            do $$ begin
              if not exists (select 1 from pg_roles where rolname = 'jebicloudops_runtime') then
                create role jebicloudops_runtime login nosuperuser nobypassrls;
              end if;
            end $$;
        """)
        )
    owner_url = admin_url.set(database=database_name)
    runtime_url = owner_url.set(
        username="jebicloudops_runtime", password=os.getenv("POSTGRES_TEST_RUNTIME_PASSWORD", "")
    )
    owner = create_engine(owner_url)
    legacy_id = str(uuid4())
    origin = "https://app.example.com"
    try:
        with owner.begin() as connection:
            connection.exec_driver_sql("""
                create schema auth;
                create table auth.users (id uuid primary key);
                create table public.profiles (
                  id uuid primary key references auth.users(id), display_name varchar(100) not null,
                  preferences json not null
                );
            """)
            connection.execute(text("insert into auth.users values (:id)"), {"id": legacy_id})
            connection.execute(
                text("insert into public.profiles values (:id, 'Existing Developer', '{}')"),
                {"id": legacy_id},
            )
        monkeypatch.setenv("DIRECT_DATABASE_URL", owner_url.render_as_string(hide_password=False))
        ini = Path(__file__).resolve().parents[1] / "alembic.ini"
        command.upgrade(Config(str(ini)), "head")
        command.upgrade(Config(str(ini)), "head")
        with owner.begin() as connection:
            assert connection.scalar(text("select version_num from alembic_version")) == "20261213_01"
            assert str(connection.scalar(text("select id from users"))) == legacy_id
            assert connection.scalar(text("select display_name from profiles")) == "Existing Developer"
            assert (
                connection.scalar(
                    text(
                        "select confrelid::regclass::text from pg_constraint "
                        "where conrelid = 'public.profiles'::regclass and contype = 'f'"
                    )
                )
                == "users"
            )
            assert connection.scalar(text("select ssl from pg_stat_ssl where pid = pg_backend_pid()")) is True
            connection.execute(text("create policy legacy_public_read on projects for select using (true)"))
        settings = Settings(
            app_mode="production",
            database_url=runtime_url.render_as_string(hide_password=False),
            app_url=origin,
            cors_origins=origin,
            jwt_secret_key=token_hex(32),
            secret_encryption_key=Fernet.generate_key().decode(),
        )
        app = create_app(settings)
        password = "Unique-test-credential-17!"
        with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
            assert client.get("/health").status_code == 200
            deadline = monotonic() + 3
            ready = client.get("/readyz")
            while ready.status_code == 503 and monotonic() < deadline:
                sleep(0.05)
                ready = client.get("/readyz")
            assert ready.status_code == 200
            assert (
                client.post(
                    "/api/auth/register", json={"email": "first@example.com", "password": password}
                ).status_code
                == 201
            )
            first_team = client.get("/api/teams").json()[0]["id"]
            root = f"/api/teams/{first_team}/projects"
            response = client.post(root, json={"name": "PostgreSQL integration"})
            assert response.status_code == 201, response.text
            project = response.json()["id"]
            assert client.get(root).json()[0]["id"] == project
            assert client.post("/api/auth/refresh").status_code == 200
            assert client.post("/api/auth/logout").status_code == 200
            assert (
                client.post(
                    "/api/auth/register", json={"email": "other@example.com", "password": password}
                ).status_code
                == 201
            )
            other_team = client.get("/api/teams").json()[0]["id"]
            assert client.get(root).status_code == 404
            assert client.get(f"/api/teams/{other_team}/projects/{project}").status_code == 404
            with app.state.engine.begin() as connection:
                assert connection.scalar(text("select count(*) from projects")) == 0
                store.scope_team(connection, other_team)
                assert connection.scalar(text("select count(*) from projects")) == 0
                store.scope_team(connection, first_team)
                assert connection.scalar(text("select count(*) from projects")) == 1
                assert (
                    connection.scalar(text("select ssl from pg_stat_ssl where pid = pg_backend_pid()"))
                    is True
                )
            with app.state.engine.begin() as connection:
                assert connection.scalar(text("select count(*) from projects")) == 0
            with pytest.raises(IntegrityError), owner.begin() as connection:
                connection.execute(
                    text("""
                    insert into deployments(team_id,project_id,name,environment,status,source,revision)
                    values (:team,:project,'Invalid','staging','success','demo','main')
                """),
                    {"team": other_team, "project": project},
                )
    finally:
        owner.dispose()
        with admin.connect() as connection:
            connection.exec_driver_sql(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database_name)).as_string()
            )
        admin.dispose()
