#!/usr/bin/env python3
"""Read-only PostgreSQL query helper for FinSight Hermes agents."""

from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

import psycopg2
import psycopg2.extras


DEFAULTS = {
    "host": "127.0.0.1",
    "port": "5432",
    "dbname": "ai_platform",
    "user": "dgx",
    "password": "",
    "schema": "pdf2md",
}

BLOCKED = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "truncate",
    "grant",
    "revoke",
    "copy",
    "vacuum",
    "call",
)


def json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def normalize_sql(sql: str) -> str:
    stripped = sql.strip().rstrip(";")
    lowered = stripped.lower()
    first = lowered.split(None, 1)[0] if lowered.split(None, 1) else ""
    if first not in {"select", "with", "show"}:
        raise SystemExit("Only read-only SELECT/WITH/SHOW queries are allowed.")
    for token in BLOCKED:
        if f"{token} " in lowered or f"{token}\n" in lowered or lowered == token:
            raise SystemExit(f"Blocked non-read-only token: {token}")
    return stripped


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a read-only query against FinSight PostgreSQL.")
    parser.add_argument("--sql", required=True, help="SELECT/WITH/SHOW SQL to execute")
    parser.add_argument("--profile-env", help="Optional Hermes profile .env path")
    parser.add_argument("--limit", type=int, default=50, help="Maximum returned rows")
    args = parser.parse_args()

    env_file = load_env_file(Path(args.profile_env)) if args.profile_env else {}
    cfg = {
        "host": env_file.get("DB_HOST") or os.environ.get("DB_HOST") or DEFAULTS["host"],
        "port": env_file.get("DB_PORT") or os.environ.get("DB_PORT") or DEFAULTS["port"],
        "dbname": env_file.get("DB_NAME") or os.environ.get("DB_NAME") or DEFAULTS["dbname"],
        "user": env_file.get("DB_USER") or os.environ.get("DB_USER") or DEFAULTS["user"],
        "password": env_file.get("DB_PASSWORD") or os.environ.get("DB_PASSWORD") or DEFAULTS["password"],
    }
    sql = normalize_sql(args.sql)
    if args.limit > 0 and " limit " not in sql.lower():
        sql = f"{sql} LIMIT {args.limit}"

    conn = psycopg2.connect(connect_timeout=5, **cfg)
    conn.set_session(readonly=True, autocommit=True)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SET search_path TO pdf2md, public")
            cur.execute(sql)
            rows = cur.fetchall() if cur.description else []
            print(json.dumps({"ok": True, "row_count": len(rows), "rows": rows}, ensure_ascii=False, default=json_default))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
