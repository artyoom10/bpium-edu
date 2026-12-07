import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings
from scripts.local_db import migrate

pytestmark = pytest.mark.integration


@dataclass
class Database:
    settings: Settings
    owner: psycopg.Connection


@pytest.fixture(scope="session")
def database():
    config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    dsn = os.getenv("BPIUM_TEST_DATABASE_URL") or config.get("BPIUM_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Dedicated PostgreSQL bpium_test not configured")
    info = conninfo_to_dict(dsn)
    if info.get("dbname") != "bpium_test" or info.get("host") not in {"127.0.0.1", "localhost"}:
        pytest.fail("Tests require a loopback database named bpium_test")
    with psycopg.connect(dsn, autocommit=True) as owner:
        existing_role = owner.execute("select 1 from pg_roles where rolname='bpium_app'").fetchone()
        if not existing_role:
            password = secrets.token_urlsafe(32)
            owner.execute(
                sql.SQL("create role bpium_app login password {}").format(sql.Literal(password))
            )
            app_dsn = make_conninfo(dsn, user="bpium_app", password=password)
        else:
            app_source = os.getenv("BPIUM_DATABASE_URL") or config.get("BPIUM_DATABASE_URL")
            if not app_source:
                pytest.fail("Existing test runtime role needs BPIUM_DATABASE_URL")
            app_dsn = make_conninfo(app_source, dbname="bpium_test")
        migrate(dsn)
        yield Database(
            Settings(_env_file=None, environment="test", api_token="", database_url=app_dsn), owner
        )


@pytest.fixture
def db_client(database):
    with TestClient(create_app(database.settings)) as client:
        yield client


def signup(client):
    credentials = {"username": "test_" + uuid4().hex[:16], "password": "testing-password-123"}
    assert client.post("/api/v1/auth/register", json=credentials).status_code == 201
    response = client.post("/api/v1/auth/login", json=credentials)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    user = client.get("/api/v1/me", headers=headers).json()
    return credentials, headers, user


def test_real_registration_session_logout_and_password_hash(database, db_client):
    credentials, headers, user = signup(db_client)
    assert user["role"] == "learner"
    stored = database.owner.execute(
        "select password_hash from private.accounts where id=%s", (user["id"],)
    ).fetchone()[0]
    assert stored.startswith("$argon2")
    assert credentials["password"] not in stored
    assert db_client.post("/api/v1/auth/register", json=credentials).status_code == 409
    bad = {**credentials, "password": "wrong-password-123"}
    assert db_client.post("/api/v1/auth/login", json=bad).status_code == 401
    assert db_client.get("/api/v1/me").status_code == 401
    assert db_client.get("/ready").status_code == 200
    assert db_client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert db_client.get("/api/v1/me", headers=headers).status_code == 401


def test_expired_and_disabled_sessions(database, db_client):
    _, headers, user = signup(db_client)
    database.owner.execute(
        "update private.sessions set expires_at=now()-interval '1 second' where user_id=%s",
        (user["id"],),
    )
    assert db_client.get("/api/v1/me", headers=headers).status_code == 401
    _, headers, user = signup(db_client)
    database.owner.execute("update private.accounts set enabled=false where id=%s", (user["id"],))
    assert db_client.get("/api/v1/me", headers=headers).status_code == 401


def test_admin_authorization_and_draft_visibility(database, db_client):
    credentials, learner_headers, learner = signup(db_client)
    course = {"slug": "test-" + uuid4().hex, "title": "Test course", "published": False}
    assert (
        db_client.post("/api/v1/admin/courses", json=course, headers=learner_headers).status_code
        == 403
    )
    _, admin_headers, admin = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (admin["id"],))
    response = db_client.post("/api/v1/admin/courses", json=course, headers=admin_headers)
    assert response.status_code == 201
    course_id = response.json()["id"]
    assert course_id not in {
        row["id"] for row in db_client.get("/api/v1/courses", headers=learner_headers).json()
    }
    assert course_id in {
        row["id"] for row in db_client.get("/api/v1/courses", headers=admin_headers).json()
    }
    assert (
        db_client.post("/api/v1/admin/courses", json=course, headers=admin_headers).status_code
        == 409
    )
    # Registration cannot assign a privileged role.
    assert (
        db_client.post("/api/v1/auth/register", json={**credentials, "role": "admin"}).status_code
        == 422
    )


def test_postgres_rls_progress_isolation_and_no_self_promotion(database, db_client):
    _, _, alice = signup(db_client)
    _, _, bob = signup(db_client)
    course_id, topic_id, competency_id = uuid4(), uuid4(), uuid4()
    database.owner.execute(
        "insert into courses(id,slug,title) values (%s,%s,'Test')",
        (course_id, "rls-" + uuid4().hex),
    )
    database.owner.execute(
        "insert into topics(id,course_id,title,position) values (%s,%s,'Test',0)",
        (topic_id, course_id),
    )
    database.owner.execute(
        "insert into competencies(id,topic_id,code,title) values (%s,%s,%s,'Test')",
        (competency_id, topic_id, "test-" + uuid4().hex),
    )
    database.owner.execute(
        "insert into skill_progress(user_id,competency_id,mastery) values (%s,%s,0.5),(%s,%s,0.8)",
        (alice["id"], competency_id, bob["id"], competency_id),
    )
    with psycopg.connect(database.settings.database_url.get_secret_value()) as conn:
        conn.execute("select set_config('app.user_id',%s,true)", (alice["id"],))
        rows = conn.execute("select user_id from skill_progress").fetchall()
        assert [str(row[0]) for row in rows] == [alice["id"]]
        assert (
            conn.execute("select count(*) from courses where id=%s", (course_id,)).fetchone()[0]
            == 0
        )
        for statement in (
            "update private.accounts set role='admin'",
            "select password_hash from private.accounts",
            "update skill_progress set mastery=1",
            "insert into courses(slug,title) values ('forbidden','Forbidden')",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(statement)


def test_migration_replay_is_safe(database):
    assert database.owner.execute("select count(*) from schema_migrations").fetchone()[0] == 1
    from bpium_edu.repositories.postgres import PostgresRepository

    assert PostgresRepository(database.settings).health()
