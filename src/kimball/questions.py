"""Business questions, each showing why a modelling decision matters."""
from __future__ import annotations

QUESTIONS = {
    "category_revenue_as_sold_vs_current": """
        -- Type 2 keeps history: Pro Earbuds sold before 10 March count as Accessories.
        SELECT p.category AS category_at_sale,
               cur.category AS category_today,
               sum(f.net_amount) AS revenue
        FROM dw.fact_sales_line f
        JOIN dw.dim_product p ON p.product_key = f.product_key
        JOIN dw.dim_product cur ON cur.product_code = p.product_code AND cur.is_current
        WHERE p.product_code = 'P300'
        GROUP BY 1, 2 ORDER BY 1""",

    "promoted_but_not_sold": """
        -- Only the factless coverage fact can show what did NOT happen.
        SELECT pr.promo_code, p.product_name, s.store_code, count(*) AS promo_days_without_a_sale
        FROM dw.fact_promotion_coverage c
        JOIN dw.dim_promotion pr USING (promotion_key)
        JOIN dw.dim_product p USING (product_key)
        JOIN dw.dim_store s USING (store_key)
        WHERE NOT EXISTS (SELECT 1 FROM dw.fact_sales_line f
                          WHERE f.date_key = c.date_key AND f.product_key = c.product_key
                            AND f.store_key = c.store_key)
        GROUP BY 1, 2, 3 ORDER BY 4 DESC, 1, 2, 3""",

    "promotion_lift": """
        -- Daily units per covered product-store: promotion days vs other days in the month.
        WITH daily AS (
            SELECT d.date_key, p.product_code, s.store_key, coalesce(sum(f.quantity), 0) AS units
            FROM dw.dim_date d
            CROSS JOIN (SELECT DISTINCT product_code FROM dw.dim_product
                        WHERE product_code IN ('P300','P301','P200','P201','P202','P401')) p
            CROSS JOIN dw.dim_store s
            LEFT JOIN dw.dim_product dp ON dp.product_code = p.product_code
            LEFT JOIN dw.fact_sales_line f ON f.date_key = d.date_key AND f.product_key = dp.product_key
                                           AND f.store_key = s.store_key
            WHERE d.full_date BETWEEN '2025-03-01' AND '2025-03-31' AND s.store_key > 0
            GROUP BY 1, 2, 3
        ), flagged AS (
            SELECT daily.*, EXISTS (SELECT 1 FROM dw.fact_promotion_coverage c
                                    JOIN dw.dim_product cp ON cp.product_key = c.product_key
                                    WHERE c.date_key = daily.date_key AND cp.product_code = daily.product_code
                                      AND c.store_key = daily.store_key) AS on_promo
            FROM daily
        )
        SELECT product_code,
               round(avg(units) FILTER (WHERE on_promo), 2) AS units_per_day_on_promo,
               round(avg(units) FILTER (WHERE NOT on_promo), 2) AS units_per_day_otherwise
        FROM flagged GROUP BY 1 HAVING bool_or(on_promo) ORDER BY 1""",

    "month_end_stock_right_vs_wrong": """
        -- on_hand is semi-additive: take the last day, don't sum days.
        SELECT p.product_code,
               sum(i.on_hand_qty) FILTER (WHERE i.date_key = 20250331) AS stock_on_31_march,
               sum(i.on_hand_qty) AS wrong_sum_over_all_days
        FROM dw.fact_inventory_daily i JOIN dw.dim_product p USING (product_key)
        WHERE p.product_code IN ('P100', 'P101', 'P102')
        GROUP BY 1 ORDER BY 1""",

    "stockout_days": """
        SELECT s.store_code, p.product_name, count(*) AS days_at_zero, min(d.full_date) AS first_zero_day
        FROM dw.fact_inventory_daily i
        JOIN dw.dim_product p USING (product_key) JOIN dw.dim_store s USING (store_key)
        JOIN dw.dim_date d USING (date_key)
        WHERE i.on_hand_qty = 0 GROUP BY 1, 2 ORDER BY 3 DESC""",

    "unknown_members": """
        -- Lines kept by pointing at the -1 member instead of being dropped.
        SELECT CASE WHEN customer_key = -1 THEN 'unknown customer (walk-in or not in CRM)' ELSE 'known customer' END
               AS customer, count(*) AS lines, sum(net_amount) AS revenue
        FROM dw.fact_sales_line GROUP BY 1 ORDER BY 1""",

    "late_arriving_product": """
        -- Fold Case sold from 15 March, product feed sent it on 20 March. Same key, now with real attributes.
        SELECT p.product_key, p.product_name, p.category, p.is_inferred,
               min(d.full_date) AS first_sale, count(*) AS lines
        FROM dw.fact_sales_line f JOIN dw.dim_product p USING (product_key) JOIN dw.dim_date d USING (date_key)
        WHERE p.product_code = 'P900' GROUP BY 1, 2, 3, 4""",
}


def ask(con, name: str) -> tuple[list[str], list[tuple]]:
    cur = con.execute(QUESTIONS[name])
    return [c.name for c in cur.description], cur.fetchall()
