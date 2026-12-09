import os
import secrets
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from bpium_edu.api.app import create_app
from bpium_edu.core.config import Settings
from scripts.local_db import migrate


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
