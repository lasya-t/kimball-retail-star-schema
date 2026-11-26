-- Runs once per batch day, after staging is filled. %(day)s is the batch date.
-- A re-sent older extract must not undo newer changes, so overwrites and new versions are gated on dates.

-- Type 1: overwrite in place, but only from the newest batch seen so far.
INSERT INTO dw.dim_store (store_code, store_name, city, region)
SELECT store_code, store_name, city, region FROM stg.stores
WHERE %(day)s::date >= coalesce((SELECT max(batch_day) FROM dw.batch_log), date '1900-01-01')
ON CONFLICT (store_code) DO UPDATE SET store_name = EXCLUDED.store_name, city = EXCLUDED.city,
                                       region = EXCLUDED.region;

INSERT INTO dw.dim_customer (customer_code, customer_name, email, loyalty_tier)
SELECT customer_code, customer_name, email, loyalty_tier FROM stg.customers
WHERE %(day)s::date >= coalesce((SELECT max(batch_day) FROM dw.batch_log), date '1900-01-01')
ON CONFLICT (customer_code) DO UPDATE SET customer_name = EXCLUDED.customer_name, email = EXCLUDED.email,
                                          loyalty_tier = EXCLUDED.loyalty_tier;

INSERT INTO dw.dim_promotion (promo_code, promo_name, discount_pct, start_date, end_date)
SELECT DISTINCT promo_code, promo_name, discount_pct, start_date, end_date FROM stg.promotions
ON CONFLICT (promo_code) DO NOTHING;

-- Type 2 product, step 1: an inferred member becomes the real product in place (facts keep their key).
UPDATE dw.dim_product d
SET product_name = s.product_name, category = s.category, brand = s.brand, list_price = s.list_price,
    is_inferred = false
FROM stg.products s
WHERE d.product_code = s.product_code AND d.is_current AND d.is_inferred;

-- Step 2: close the current version when a tracked attribute changed, unless this feed is older than the
-- current version (a replayed day would otherwise reverse a later change) ...
UPDATE dw.dim_product d
SET valid_to = %(day)s, is_current = false
FROM stg.products s
WHERE d.product_code = s.product_code AND d.is_current AND NOT d.is_inferred
  AND %(day)s::date > d.valid_from
  AND (d.product_name, d.category, d.brand, d.list_price)
      IS DISTINCT FROM (s.product_name, s.category, s.brand, s.list_price);

-- ... step 3: and add a version for every product without a current one (changed or brand new).
INSERT INTO dw.dim_product (product_code, product_name, category, brand, list_price, valid_from, is_current)
SELECT s.product_code, s.product_name, s.category, s.brand, s.list_price,
       CASE WHEN EXISTS (SELECT 1 FROM dw.dim_product o WHERE o.product_code = s.product_code)
            THEN %(day)s::date ELSE date '1900-01-01' END,
       true
FROM stg.products s
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_product d WHERE d.product_code = s.product_code AND d.is_current);

-- Late-arriving: a sale or a stock count names a product the feed hasn't sent yet -> inferred member.
INSERT INTO dw.dim_product (product_code, product_name, category, valid_from, is_current, is_inferred)
SELECT DISTINCT code, 'Unknown (inferred)', 'Unknown', date '1900-01-01', true, true
FROM (SELECT product_code AS code FROM stg.sales_lines UNION SELECT product_code FROM stg.inventory) x
WHERE code IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM dw.dim_product d WHERE d.product_code = x.code);
