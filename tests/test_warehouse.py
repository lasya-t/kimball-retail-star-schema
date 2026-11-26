import os
from datetime import date

import psycopg
import pytest

from kimball.load import build, connect, counts, load_day, load_month
from kimball.questions import ask
from kimball.sources import DAYS

DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:5432/postgres")


def _db_up():
    try:
        psycopg.connect(DSN, connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="needs a Postgres at DATABASE_URL")


@pytest.fixture(scope="module")
def loaded():
    con = connect(DSN)
    load_month(con)
    yield con
    con.close()


def test_product_history_is_type_2(loaded):
    rows = loaded.execute("""SELECT category, valid_from, valid_to, is_current FROM dw.dim_product
                             WHERE product_code = 'P300' ORDER BY valid_from""").fetchall()
    assert [(r[0], r[3]) for r in rows] == [("Accessories", False), ("Audio", True)]
    assert rows[0][2] == rows[1][1] == date(2025, 3, 10)


def test_sales_join_the_version_valid_on_the_sale_date(loaded):
    _, rows = ask(loaded, "category_revenue_as_sold_vs_current")
    assert {r[0] for r in rows} == {"Accessories", "Audio"}


def test_inventory_snapshot_has_every_product_store_day(loaded):
    per_day = loaded.execute("SELECT count(DISTINCT date_key) FROM dw.fact_inventory_daily").fetchone()[0]
    assert per_day == 31


def test_factless_fact_finds_promotions_without_sales(loaded):
    _, rows = ask(loaded, "promoted_but_not_sold")
    assert rows and rows[0][0] == "MOUNTWK"


def test_promotions_lift_sales(loaded):
    _, rows = ask(loaded, "promotion_lift")
    assert all(on > off for _, on, off in rows)


def test_late_product_keeps_its_key_and_gets_real_attributes(loaded):
    _, rows = ask(loaded, "late_arriving_product")
    key, name, category, inferred, first_sale, _ = rows[0]
    assert (name, category, inferred, first_sale) == ("Fold Case", "Cases", False, date(2025, 3, 15))
    assert loaded.execute("SELECT count(*) FROM dw.dim_product WHERE product_code = 'P900'").fetchone()[0] == 1


def test_replaying_any_day_changes_nothing(loaded):
    before = counts(loaded)
    tier = "SELECT loyalty_tier FROM dw.dim_customer WHERE customer_code = 'C0007'"
    assert loaded.execute(tier).fetchone()[0] == "Gold"
    for d in (DAYS[3], DAYS[14], DAYS[30]):
        assert set(load_day(loaded, d).values()) == {0}
    assert counts(loaded) == before
    assert loaded.execute(tier).fetchone()[0] == "Gold"


# rebuilds the database, so it runs after the tests that share the loaded month
def test_late_product_is_inferred_until_the_feed_sends_it():
    con = connect(DSN)
    build(con)
    for d in DAYS[:19]:  # up to 19 March
        load_day(con, d)
    row = con.execute("SELECT product_name, is_inferred FROM dw.dim_product WHERE product_code = 'P900'").fetchone()
    assert row == ("Unknown (inferred)", True)
    con.close()
