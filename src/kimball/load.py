"""Build the warehouse and load it one batch day at a time."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import psycopg

from kimball import sources

SQL = Path(__file__).resolve().parents[2] / "sql"
DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/postgres")
STAGE = {
    "stg.products": sources.products, "stg.stores": lambda d: sources.STORES, "stg.customers": sources.customers,
    "stg.sales_lines": sources.sales, "stg.inventory": sources.inventory, "stg.promotions": sources.promotions,
}


def connect(dsn: str = DSN) -> psycopg.Connection:
    return psycopg.connect(dsn, autocommit=True)


def build(con) -> None:
    con.execute((SQL / "01_schema.sql").read_text())
    con.execute((SQL / "02_dim_date.sql").read_text())


def stage(con, day: date) -> None:
    with con.cursor() as cur:
        for table, fn in STAGE.items():
            cur.execute(f"TRUNCATE {table}")
            with cur.copy(f"COPY {table} FROM STDIN") as cp:
                for row in fn(day):
                    cp.write_row(row)


def run_file(con, name: str, params: dict) -> None:
    """Run a SQL file statement by statement (parameters can't be sent with several statements at once)."""
    for stmt in (SQL / name).read_text().split(";\n"):
        body = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--")).strip()
        if body:
            con.execute(body, params)


def load_day(con, day: date) -> dict:
    """One transaction per day: stage, dimensions, facts. Rerunning a day changes nothing."""
    before = counts(con)
    with con.transaction():
        stage(con, day)
        run_file(con, "10_load_dims.sql", {"day": day})
        run_file(con, "20_load_facts.sql", {"day": day})
        con.execute("INSERT INTO dw.batch_log (batch_day) VALUES (%s) ON CONFLICT DO NOTHING", (day,))
    after = counts(con)
    return {k: after[k] - before[k] for k in after}


def counts(con) -> dict:
    tables = ["dim_product", "dim_customer", "fact_sales_line", "fact_inventory_daily", "fact_promotion_coverage"]
    return {t: con.execute(f"SELECT count(*) FROM dw.{t}").fetchone()[0] for t in tables}


def load_month(con) -> list[tuple[date, dict]]:
    build(con)
    return [(d, load_day(con, d)) for d in sources.DAYS]
