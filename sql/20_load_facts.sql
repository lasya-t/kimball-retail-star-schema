-- Product version valid on a date: valid_from <= date < valid_to.

INSERT INTO dw.fact_sales_line
SELECT to_char(s.sold_at, 'YYYYMMDD')::int,
       coalesce(p.product_key, -1), coalesce(st.store_key, -1), coalesce(c.customer_key, -1),
       coalesce(pr.promotion_key, -1),
       s.receipt_id, s.line_no, s.quantity, s.unit_price, s.discount_amount,
       s.quantity * s.unit_price - s.discount_amount
FROM stg.sales_lines s
LEFT JOIN dw.dim_product p ON p.product_code = s.product_code
     AND s.sold_at::date >= p.valid_from AND s.sold_at::date < p.valid_to
LEFT JOIN dw.dim_store st ON st.store_code = s.store_code
LEFT JOIN dw.dim_customer c ON c.customer_code = s.customer_code
LEFT JOIN dw.dim_promotion pr ON pr.promo_code = s.promo_code
ON CONFLICT (receipt_id, line_no) DO NOTHING;

INSERT INTO dw.fact_inventory_daily
SELECT to_char(i.count_date, 'YYYYMMDD')::int, coalesce(p.product_key, -1), coalesce(st.store_key, -1),
       i.on_hand_qty
FROM stg.inventory i
LEFT JOIN dw.dim_product p ON p.product_code = i.product_code
     AND i.count_date >= p.valid_from AND i.count_date < p.valid_to
LEFT JOIN dw.dim_store st ON st.store_code = i.store_code
ON CONFLICT DO NOTHING;

INSERT INTO dw.fact_promotion_coverage
SELECT to_char(%(day)s::date, 'YYYYMMDD')::int, p.product_key, st.store_key, pr.promotion_key
FROM stg.promotions s
JOIN dw.dim_product p ON p.product_code = s.product_code
     AND %(day)s::date >= p.valid_from AND %(day)s::date < p.valid_to
JOIN dw.dim_store st ON st.store_code = s.store_code
JOIN dw.dim_promotion pr ON pr.promo_code = s.promo_code
ON CONFLICT DO NOTHING;
