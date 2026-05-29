from pathlib import Path
import os
import sys


def install_package(package):
    import subprocess

    subprocess.check_call([sys.executable, "-m", "pip", "install", package])


try:
    import psycopg
except ModuleNotFoundError:
    install_package("psycopg[binary]")
    import psycopg


PG_CONFIG = {
    "host": os.getenv("PGHOST", "127.0.0.1"),
    "port": int(os.getenv("PGPORT", "5432")),
    "dbname": os.getenv("PGDATABASE", "ai_platform"),
    "user": os.getenv("PGUSER", "dgx"),
    "password": os.getenv("PGPASSWORD", ""),
}


DDL_FILES = [
    "dim_company.sql",
    "dim_indicator_dict.sql",
    "ods_financial_report.sql",
    "dim_financial_metric_slot.sql",
    "ods_financial_metric_wide.sql",
    "ods_annual_report_top10_shareholders.sql",
    "ods_core_financial_metric_detail.sql",
]


def main():
    ddl_dir = Path(__file__).resolve().parent

    with psycopg.connect(**PG_CONFIG) as conn:
        with conn.cursor() as cursor:
            cursor.execute("CREATE SCHEMA IF NOT EXISTS ai_platform;")

            for filename in DDL_FILES:
                ddl_path = ddl_dir / filename
                sql = ddl_path.read_text(encoding="utf-8")
                cursor.execute(sql)
                print(f"Executed: {ddl_path}")

        conn.commit()

    print("All DDL files executed successfully.")


if __name__ == "__main__":
    main()
