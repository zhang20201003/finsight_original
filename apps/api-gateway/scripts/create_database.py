#!/usr/bin/env python3
"""Create the FinSight PostgreSQL database if it does not exist."""
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
sys.path.insert(0, str(Path(__file__).parent.parent))


def _mask_url(url: str) -> str:
    parsed = urlsplit(url)
    if "@" not in parsed.netloc:
        return url
    credentials, host = parsed.netloc.rsplit("@", 1)
    username = credentials.split(":", 1)[0]
    return urlunsplit((parsed.scheme, f"{username}:***@{host}", parsed.path, parsed.query, parsed.fragment))


def _database_name(url: str) -> str:
    name = urlsplit(url).path.strip("/")
    return name or os.getenv("FINSIGHT_DATABASE_NAME", "finsight")


try:
    from sqlalchemy import create_engine, text

    admin_database_url = os.getenv(
        "FINSIGHT_ADMIN_DATABASE_URL",
        "postgresql+psycopg://postgres@localhost:5432/postgres",
    )
    app_database_url = os.getenv(
        "DATABASE_URL",
        admin_database_url.rsplit("/", 1)[0] + "/finsight",
    )
    db_name = _database_name(app_database_url)
    engine = create_engine(admin_database_url, isolation_level="AUTOCOMMIT")

    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": db_name})
        exists = result.fetchone() is not None

        if exists:
            print(f"✅ {db_name} 数据库已存在")
        else:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
            print(f"✅ {db_name} 数据库创建成功")

    print("\n现在可以运行初始化脚本:")
    print(f"DATABASE_URL='{_mask_url(app_database_url)}' uv run python scripts/init_auth_system.py")

except Exception as e:
    print(f"❌ 创建数据库失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
