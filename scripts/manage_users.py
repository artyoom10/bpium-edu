"""Explicit local-owner role assignment. Never accepts or prints passwords."""

import argparse

import psycopg
from dotenv import dotenv_values

from scripts.local_db import ROOT


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("role", choices=["learner", "admin"])
    args = parser.parse_args()
    config = dotenv_values(ROOT / ".env")
    with psycopg.connect(config["BPIUM_DB_ADMIN_DSN"]) as conn:
        result = conn.execute(
            "update private.accounts set role=%s where username=%s returning id",
            (args.role, args.username),
        ).fetchone()
        if not result:
            raise SystemExit("Account not found. Register through the UI first.")
    print(f"Role set to {args.role}; existing sessions use the new role on their next request")


if __name__ == "__main__":
    main()
