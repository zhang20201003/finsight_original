#!/usr/bin/env python3
"""创建 finsight 数据库。"""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from sqlalchemy import create_engine, text

    admin_database_url = os.getenv(
        "FINSIGHT_ADMIN_DATABASE_URL",
        os.getenv("DATABASE_ADMIN_URL", "postgresql+psycopg://postgres@localhost:5432/postgres"),
    )
    app_database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres@localhost:5432/finsight",
    )

    # 连接到 postgres 默认数据库。
    engine = create_engine(admin_database_url, isolation_level="AUTOCOMMIT")

    with engine.connect() as conn:
        # 检查数据库是否已存在
        result = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'finsight'"))
        exists = result.fetchone() is not None

        if exists:
            print("✅ finsight数据库已存在")
        else:
            # 创建数据库
            conn.execute(text("CREATE DATABASE finsight"))
            print("✅ finsight数据库创建成功")

    print("\n现在可以运行初始化脚本:")
    print(f"DATABASE_URL='{app_database_url}' uv run python scripts/init_auth_system.py")

except Exception as e:
    print(f"❌ 创建数据库失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
