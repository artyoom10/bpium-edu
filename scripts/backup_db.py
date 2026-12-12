"""Backup the local course and verify a freshly created archive in a new database."""

import argparse
import hashlib
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from scripts.local_db import BIN, LOCAL, PORT, ROOT

SOURCE = "bpium_edu"
OWNER = "bpium_owner"
HOST = "127.0.0.1"


def connection_options(dsn: str) -> dict:
    options = conninfo_to_dict(dsn)
    expected = dict(host=HOST, port=str(PORT), user=OWNER, dbname=SOURCE)
    if not options.get("password") or options != {**expected, "password": options["password"]}:
        raise ValueError("Unexpected local database settings")
    return options


def pgpass_line(password: str) -> str:
    if any(c in password for c in "\r\n"):
        raise ValueError("Invalid local credentials")
    value = password.replace("\\", "\\\\").replace(":", "\\:")
    return f"{HOST}:{PORT}:*:{OWNER}:{value}\n"


def invoke(program: str, db: str, password: str, *args: str, **streams):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    with NamedTemporaryFile(
        dir=LOCAL, suffix=".pgpass", mode="w", encoding="utf-8", delete_on_close=False
    ) as password_file:
        password_file.write(pgpass_line(password))
        password_file.close()
        env.update(PGPASSFILE=password_file.name, PGCONNECT_TIMEOUT="5")
        subprocess.run(
            [
                str(BIN / f"{program}.exe"),
                "-w",
                "-h",
                HOST,
                "-p",
                str(PORT),
                "-U",
                OWNER,
                "-d",
                db,
                *args,
            ],
            env=env,
            check=True,
            timeout=180,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            **streams,
        )


def fingerprint(conn):
    """Match course data, private records, migration checksums and row security flags."""
    conn.execute("set local time zone 'UTC'")
    tables = conn.execute(
        """select n.nspname, c.relname, c.relrowsecurity, c.relforcerowsecurity
           from pg_class c join pg_namespace n on n.oid=c.relnamespace
           where n.nspname in ('public','private') and c.relkind='r'"""
    ).fetchall()
    result = {}
    for schema, table, rls, force in tables:
        digest = hashlib.sha256()
        if (schema, table) != ("private", "sessions"):
            query = sql.SQL(
                "copy (select to_jsonb(t)::text as row_data from {} t order by 1) to stdout"
            ).format(sql.Identifier(schema, table))
            with conn.cursor().copy(query) as rows:
                for block in rows:
                    digest.update(block)
        result[(schema, table, rls, force)] = digest.digest()
    return result


def verify(options: dict, archive: Path, expected: dict) -> str:
    target = "bpium_check_" + uuid4().hex
    name = sql.Identifier(target)
    with psycopg.connect(**{**options, "dbname": "postgres"}, autocommit=True) as control:
        control.execute(sql.SQL("create database {} template template0").format(name))
        try:
            control.execute(sql.SQL("revoke connect on database {} from public").format(name))
            with archive.open("rb") as stream:
                invoke(
                    "pg_restore",
                    target,
                    options["password"],
                    "--single-transaction",
                    stdin=stream,
                    stdout=subprocess.DEVNULL,
                )
            with psycopg.connect(**{**options, "dbname": target}) as restored:
                if restored.execute("select 1 from private.sessions limit 1").fetchone():
                    raise RuntimeError("Sessions restored unexpectedly")
                if fingerprint(restored) != expected:
                    raise RuntimeError("Restored data or row security differs")
                restored.execute("set local role bpium_app")
                restored.execute("select id from courses limit 0")
                restored.execute("select id from private.question_reviews limit 0")
        finally:
            control.execute(sql.SQL("alter database {} allow_connections false").format(name))
    return target


def backup(verify_restore: bool):
    options = connection_options(dotenv_values(ROOT / ".env")["BPIUM_DB_ADMIN_DSN"])
    directory = LOCAL / "backups"
    directory.mkdir(exist_ok=True)
    label = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:12]
    partial = directory / (label + ".partial")
    archive = directory / (label + ".dump")
    with psycopg.connect(**options, connect_timeout=5) as conn, partial.open("xb") as stream:
        conn.execute("set transaction isolation level repeatable read, read only")
        snapshot = conn.execute("select pg_export_snapshot()").fetchone()[0]
        if verify_restore:
            expected = fingerprint(conn)
        invoke(
            "pg_dump",
            SOURCE,
            options["password"],
            "-Fc",
            "--snapshot=" + snapshot,
            "--exclude-table-data=private.sessions",
            stdout=stream,
            stdin=subprocess.DEVNULL,
        )
    partial.rename(archive)
    with archive.open("rb") as data:
        checksum = hashlib.file_digest(data, "sha256").hexdigest()
    with archive.with_suffix(".sha256").open("x", encoding="ascii") as output:
        output.write(f"{checksum}  {archive.name}\n")
    print(f"Backup created: {archive.name} ({archive.stat().st_size} bytes)")
    if verify_restore:
        target = verify(options, archive, expected)
        print(f"Restore verified: {len(expected)} tables. Connections disabled on {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Restore to a new isolated DB")
    try:
        backup(parser.parse_args().verify)
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError, psycopg.Error):
        raise SystemExit(
            "Local backup or verification failed. Check PostgreSQL and .local."
        ) from None
