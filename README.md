# kimball-retail-star-schema

A Kimball-style dimensional model in Postgres for a chain of mobile phone stores. It has three fact tables
(one per business process), conformed dimensions, a type 2 product dimension, unknown and inferred members,
and a daily loader that can be rerun safely. Each modelling decision comes with the business question that
needs it.

Start with **[docs/design.md](docs/design.md)**: the bus matrix, the grain of each fact, and why each
dimension is type 1 or type 2.

## Model

```
                 dim_date   dim_store   dim_product (type 2)   dim_customer   dim_promotion
fact_sales_line      x          x            x                     x              x      one row per receipt line
fact_inventory_daily x          x            x                                           closing stock, per product/store/day
fact_promotion_coverage x       x            x                                    x      factless: what was on promotion
```

- `receipt_id` sits in the sales fact as a degenerate dimension: it has no table of its own.
- Every dimension has a `-1` unknown member, so a line with a missing or unrecognised customer is kept.
- Facts store surrogate keys. Source codes stay in the dimensions.

## Data

The source extracts are deterministic and cover March 2025 for 3 stores and 13 products. They're produced
by a day-by-day simulation: stock starts at 60, a delivery of 40 arrives every Monday, and a sale only
happens if there's stock. That gives 5,697 sales lines, with 115 lines lost to stockouts that the
warehouse never sees.

Events in the data, each exercising one part of the model:

| Date | What happens | Exercises |
|---|---|---|
| 10 Mar | Pro Earbuds move from Accessories to Audio | type 2 history |
| 12 Mar | a customer moves up to Gold | type 1 overwrite |
| 15 Mar | Fold Case is sold, but the product feed only sends it on 20 Mar | inferred member |
| 17 Mar | Pixel 9 list price cut 699 → 599 | type 2 history |
| 3–9, 10–20, 25–31 Mar | three promotions, one on a slow-moving car mount | factless coverage fact |
| all month | ~30% walk-in sales, plus a customer code the CRM never sent | unknown member |

## Results (`PYTHONPATH=src python -m kimball`)

| Question | Answer | Why the model matters |
|---|---|---|
| Pro Earbuds revenue by category | 16,539 under Accessories (sold before 10 Mar) + 40,438.60 under Audio | sales join the product version valid on the sale date, so past reports don't change |
| What was on promotion but didn't sell? | Car Mount at S3: 2 of its 7 promotion days had no sale | only the factless coverage fact has rows for things that didn't happen |
| Did promotions lift sales? | every promoted item sold more per day on promotion, e.g. Leather Case 16: 7.00 vs 4.82 units/day | coverage fact + date dimension give both sides of the comparison |
| Phone stock on 31 March | Galaxy S25: 106; summing all daily counts would say 3,496 | `on_hand_qty` is semi-additive: take the last day, not the sum |
| Stockouts | Pixel 9 at S2: 8 days at zero, the first on 15 March | the daily snapshot has a row even on days with nothing to sell |
| Sales with an unknown customer | 1,668 lines, 553,572.35 revenue, kept via the `-1` member | nothing is dropped for a missing reference |
| Late-arriving Fold Case | 271 lines from 15 March; key 14 is now "Fold Case / Cases", one row only | the inferred member was filled in place, so no fact rows were re-pointed |

## A bug the replay test caught

Each batch day loads in one transaction, and fact inserts use `ON CONFLICT DO NOTHING`, so re-running a day
seemed safe. It wasn't. Re-running 15 March after the full month had loaded added a new Pixel 9 version at
the **old** price. That day's product extract still said 699, and the type 2 merge compared it with the
current row (599). A type 1 customer field would have regressed in the same way.

The fix, in `sql/10_load_dims.sql`:

- A type 2 change only applies when the batch day is after the current version's `valid_from`.
- Type 1 overwrites only apply from a batch at least as new as the latest one in `dw.batch_log`.

Now replaying all 31 days adds zero rows anywhere, and history stays the same.

## Run

```bash
pip install -r requirements.txt
export DATABASE_URL=postgresql://postgres@localhost:5432/postgres
PYTHONPATH=src python -m kimball      # rebuilds schemas stg and dw, loads March, answers the questions
pytest -q                             # 8 tests; skipped when no database is reachable
```

## Layout

```
docs/design.md           bus matrix, grain, dimension decisions
sql/01_schema.sql        staging, dimensions with unknown members, facts, batch log
sql/02_dim_date.sql      generated date dimension
sql/10_load_dims.sql     type 1 upserts, type 2 merge, inferred members
sql/20_load_facts.sql    fact loads with as-of product lookups
src/kimball/sources.py   simulated daily extracts
src/kimball/load.py      per-day transactional loader
src/kimball/questions.py the business questions
```
