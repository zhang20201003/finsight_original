import os
import subprocess
import sys
from contextlib import contextmanager


def install_package(package):
    subprocess.check_call([sys.executable, "-m", "pip", "install", package])


try:
    import psycopg
    from psycopg.rows import dict_row
except ModuleNotFoundError:
    print(f"Current Python: {sys.executable}")
    print("Package 'psycopg' not found. Installing psycopg[binary]...")
    install_package("psycopg[binary]")
    import psycopg
    from psycopg.rows import dict_row


PG_CONFIG = {
    "host": os.getenv("PGHOST", "127.0.0.1"),
    "port": int(os.getenv("PGPORT", "5432")),
    "dbname": os.getenv("PGDATABASE", "ai_platform"),
    "user": os.getenv("PGUSER", "dgx"),
    "password": os.getenv("PGPASSWORD", ""),
}


@contextmanager
def get_connection():
    conn = psycopg.connect(**PG_CONFIG, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def test_connection():
    sql = """
    SELECT
        current_database() AS database_name,
        current_user AS user_name,
        NOW() AS connected_at;
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql)
            return cursor.fetchone()


if __name__ == "__main__":
    print(f"Current Python: {sys.executable}")
    result = test_connection()
    print("PostgreSQL connection successful.")
    print(f"Database: {result['database_name']}")
    print(f"User: {result['user_name']}")
    print(f"Connected at: {result['connected_at']}")
