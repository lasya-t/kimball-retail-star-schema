# Design: mobile retail sales and inventory

The business is a chain of mobile phone stores that sell devices and accessories. Store managers want to
know what sells, what is running out, and whether promotions work.

## Business processes and the bus matrix

| Fact table (process) | date | product | store | customer | promotion |
|---|---|---|---|---|---|
| `fact_sales_line` (point-of-sale) | x | x | x | x | x |
| `fact_inventory_daily` (end-of-day stock count) | x | x | x | | |
| `fact_promotion_coverage` (what was on promotion where) | x | x | x | | x |

The dimensions are **conformed**: each one is a single table that every fact uses. That's what lets a sales
report and an inventory report be put side by side and grouped by the same product category.

## Grain, stated before anything else

- `fact_sales_line`: **one row per product line on a receipt.** If a receipt has two phones and a case, it
  produces two rows: one for the phone line (quantity 2) and one for the case.
- `fact_inventory_daily`: **one row per product per store per day**, the closing stock. This is a periodic
  snapshot: rows exist even on days with no movement, so "stock on 3 March" is a lookup, not a running sum.
- `fact_promotion_coverage`: **one row per product per store per day while a promotion runs.** It has no
  measures. It's a factless fact: the rows are the facts. It answers "what was on promotion but didn't sell",
  which the sales fact can't, because unsold items leave no sales rows.

## Dimension decisions

- `dim_product` is **type 2**. When a product moves category (the "Pro Earbuds" are moved from Accessories to
  Audio on 2025-03-10), a new row is added with `valid_from` / `valid_to` / `is_current`. A sale joins to the
  version that was valid on the sale date, so last month's report stays the same.
- `dim_store` and `dim_customer` are **type 1**: they're overwritten. Nobody reports by a customer's old
  email address.
- `dim_date` is generated, never loaded from source.
- Every dimension has a **-1 "Unknown" row**, so a fact with a missing reference is still loaded and counted
  instead of being dropped.
- **Late-arriving dimensions**: a sale can reference a product code the product feed hasn't delivered yet.
  The loader inserts an **inferred member** (the code with the name "Unknown (inferred)" and the flag
  `is_inferred`) and links the sale to it. When the real product arrives, that same row is updated in place:
  the first real version replaces the placeholder, so the fact rows don't need to be re-pointed.
- Facts use **surrogate keys**, never source codes, so dimension history and source changes don't ripple
  into the fact tables.

## Measures

- Sales: `quantity`, `unit_price`, `discount_amount`, `net_amount` (all additive except `unit_price`).
- Inventory: `on_hand_qty` is **semi-additive**. It's fine to add across stores and products, but not across
  days: total stock for March isn't the sum of 31 daily counts. Reports use the last day of the period or an
  average.
