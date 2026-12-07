"""Manage a workspace-local PostgreSQL cluster; no Windows service or public listener."""

import argparse
import hashlib
import os
import secrets
import subprocess
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
DATA = LOCAL / "pgdata"
BIN = LOCAL / "pgsql" / "bin"
PORT = 55432


def run_pg(name: str, *args: str, check: bool = True):
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.run(
        [str(BIN / f"{name}.exe"), *map(str, args)],
        check=check,
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=60,
    )


def start() -> None:
    if run_pg("pg_ctl", "-D", DATA, "status", check=False).returncode == 0:
        print("PostgreSQL already running on loopback")
        return
    run_pg("pg_ctl", "-D", DATA, "-l", LOCAL / "postgres.log", "-w", "start")
    print(f"PostgreSQL started at 127.0.0.1:{PORT}")


def migrate(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute("select pg_advisory_xact_lock(426701)")
        conn.execute(
            "create table if not exists public.schema_migrations "
            "(version text primary key, checksum text not null, "
            "applied_at timestamptz default now())"
        )
        for path in sorted((ROOT / "migrations").glob("*.sql")):
            content = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(content.encode()).hexdigest()
            row = conn.execute(
                "select checksum from public.schema_migrations where version=%s", (path.name,)
            ).fetchone()
            if row:
                if row[0] != checksum:
                    raise RuntimeError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(content)
            conn.execute(
                "insert into public.schema_migrations(version, checksum) values (%s,%s)",
                (path.name, checksum),
            )
            print(f"Applied migration {path.name}")


def initialize() -> None:
    if DATA.exists() or (ROOT / ".env").exists():
        raise RuntimeError("Existing data or .env found; refusing to overwrite. Use start/migrate.")
    if not (BIN / "initdb.exe").is_file():
        raise RuntimeError("Install verified PostgreSQL binaries into .local/pgsql first")
    LOCAL.mkdir(exist_ok=True)
    owner_password, app_password = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    password_file = LOCAL / "initdb-password"
    password_file.write_text(owner_password, encoding="ascii")
    try:
        run_pg(
            "initdb",
            "-D",
            DATA,
            "-U",
            "bpium_owner",
            "--encoding=UTF8",
            "--locale=C",
            "--auth=scram-sha-256",
            f"--pwfile={password_file}",
        )
    finally:
        password_file.unlink(missing_ok=True)
    with (DATA / "postgresql.conf").open("a", encoding="utf-8") as config:
        config.write(
            f"\nlisten_addresses = '127.0.0.1'\nport = {PORT}\n"
            "shared_buffers = '64MB'\nmax_connections = 30\n"
        )
    owner_dsn = make_conninfo(
        host="127.0.0.1",
        port=PORT,
        user="bpium_owner",
        password=owner_password,
        dbname="postgres",
    )
    admin_dsn = make_conninfo(owner_dsn, dbname="bpium_edu")
    test_dsn = make_conninfo(owner_dsn, dbname="bpium_test")
    app_dsn = make_conninfo(owner_dsn, user="bpium_app", password=app_password, dbname="bpium_edu")
    # Persist recovery credentials before starting the process; never print them.
    with (ROOT / ".env").open("x", encoding="utf-8") as env:
        env.write(
            f'BPIUM_DATABASE_URL="{app_dsn}"\nBPIUM_DB_ADMIN_DSN="{admin_dsn}"\n'
            f'BPIUM_TEST_DATABASE_URL="{test_dsn}"\nBPIUM_API_TOKEN={secrets.token_urlsafe(32)}\n'
        )
    start()
    provision()
    print("Local database initialized. Credentials saved only in ignored .env")


def provision() -> None:
    """Resume creation after an interrupted init, without resetting data or credentials."""
    config = dotenv_values(ROOT / ".env")
    owner_dsn = make_conninfo(config["BPIUM_DB_ADMIN_DSN"], dbname="postgres")
    app_password = conninfo_to_dict(config["BPIUM_DATABASE_URL"])["password"]
    with psycopg.connect(owner_dsn, autocommit=True) as conn:
        if not conn.execute("select 1 from pg_roles where rolname='bpium_app'").fetchone():
            conn.execute(
                sql.SQL(
                    "create role bpium_app login nosuperuser nocreatedb nocreaterole "
                    "noinherit nobypassrls password {}"
                ).format(sql.Literal(app_password))
            )
        for name in ("bpium_edu", "bpium_test"):
            if not conn.execute("select 1 from pg_database where datname=%s", (name,)).fetchone():
                conn.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    migrate(config["BPIUM_DB_ADMIN_DSN"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["init", "start", "stop", "migrate", "status", "provision"]
    )
    args = parser.parse_args()
    if args.action == "init":
        initialize()
    elif args.action == "start":
        start()
    elif args.action == "stop":
        run_pg("pg_ctl", "-D", DATA, "-m", "fast", "-w", "stop")
        print("Local PostgreSQL stopped")
    elif args.action == "status":
        result = run_pg("pg_ctl", "-D", DATA, "status", check=False)
        print("running" if result.returncode == 0 else "stopped")
    elif args.action == "provision":
        provision()
    else:
        config = dotenv_values(ROOT / ".env")
        migrate(config["BPIUM_DB_ADMIN_DSN"])


if __name__ == "__main__":
    main()
