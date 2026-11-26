DROP SCHEMA IF EXISTS stg CASCADE;
DROP SCHEMA IF EXISTS dw CASCADE;
CREATE SCHEMA stg;
CREATE SCHEMA dw;

-- ---------- staging: shaped like the source extracts ----------
CREATE TABLE stg.products (feed_date date, product_code text, product_name text, category text, brand text,
                           list_price numeric(10,2));
CREATE TABLE stg.stores (store_code text, store_name text, city text, region text);
CREATE TABLE stg.customers (customer_code text, customer_name text, email text, loyalty_tier text);
CREATE TABLE stg.sales_lines (receipt_id text, line_no int, sold_at timestamp, store_code text, product_code text,
                              customer_code text, quantity int, unit_price numeric(10,2),
                              discount_amount numeric(10,2), promo_code text);
CREATE TABLE stg.inventory (count_date date, store_code text, product_code text, on_hand_qty int);
CREATE TABLE stg.promotions (promo_code text, promo_name text, discount_pct numeric(5,2), start_date date,
                             end_date date, store_code text, product_code text);

-- ---------- dimensions ----------
CREATE TABLE dw.dim_date (
    date_key int PRIMARY KEY,          -- yyyymmdd, readable in fact rows
    full_date date UNIQUE NOT NULL,
    day_name text, is_weekend boolean, week_of_year int, month_name text, month_num int, year int
);

CREATE TABLE dw.dim_product (
    product_key serial PRIMARY KEY,
    product_code text NOT NULL,
    product_name text, category text, brand text, list_price numeric(10,2),
    valid_from date NOT NULL, valid_to date NOT NULL DEFAULT '9999-12-31', is_current boolean NOT NULL,
    is_inferred boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_current_version ON dw.dim_product (product_code) WHERE is_current;

CREATE TABLE dw.dim_store (store_key serial PRIMARY KEY, store_code text UNIQUE NOT NULL, store_name text,
                           city text, region text);
CREATE TABLE dw.dim_customer (customer_key serial PRIMARY KEY, customer_code text UNIQUE NOT NULL,
                              customer_name text, email text, loyalty_tier text);
CREATE TABLE dw.dim_promotion (promotion_key serial PRIMARY KEY, promo_code text UNIQUE NOT NULL,
                               promo_name text, discount_pct numeric(5,2), start_date date, end_date date);

-- one row per loaded batch day, so a re-sent old extract can be recognised
CREATE TABLE dw.batch_log (batch_day date PRIMARY KEY, loaded_at timestamptz NOT NULL DEFAULT now());

-- the -1 "unknown" members
INSERT INTO dw.dim_product (product_key, product_code, product_name, category, valid_from, is_current)
VALUES (-1, '?', 'Unknown', 'Unknown', '1900-01-01', true);
INSERT INTO dw.dim_store (store_key, store_code, store_name) VALUES (-1, '?', 'Unknown');
INSERT INTO dw.dim_customer (customer_key, customer_code, customer_name) VALUES (-1, '?', 'Walk-in / unknown');
INSERT INTO dw.dim_promotion (promotion_key, promo_code, promo_name, discount_pct) VALUES (-1, '?', 'No promotion', 0);

-- ---------- facts ----------
CREATE TABLE dw.fact_sales_line (
    date_key int NOT NULL REFERENCES dw.dim_date,
    product_key int NOT NULL REFERENCES dw.dim_product,
    store_key int NOT NULL REFERENCES dw.dim_store,
    customer_key int NOT NULL REFERENCES dw.dim_customer,
    promotion_key int NOT NULL REFERENCES dw.dim_promotion,
    receipt_id text NOT NULL,          -- degenerate dimension: no table of its own
    line_no int NOT NULL,
    quantity int NOT NULL, unit_price numeric(10,2) NOT NULL, discount_amount numeric(10,2) NOT NULL,
    net_amount numeric(12,2) NOT NULL,
    PRIMARY KEY (receipt_id, line_no)
);

CREATE TABLE dw.fact_inventory_daily (
    date_key int NOT NULL REFERENCES dw.dim_date,
    product_key int NOT NULL REFERENCES dw.dim_product,
    store_key int NOT NULL REFERENCES dw.dim_store,
    on_hand_qty int NOT NULL,          -- semi-additive: never sum across days
    PRIMARY KEY (date_key, product_key, store_key)
);

CREATE TABLE dw.fact_promotion_coverage (   -- factless: the rows are the facts
    date_key int NOT NULL REFERENCES dw.dim_date,
    product_key int NOT NULL REFERENCES dw.dim_product,
    store_key int NOT NULL REFERENCES dw.dim_store,
    promotion_key int NOT NULL REFERENCES dw.dim_promotion,
    PRIMARY KEY (date_key, product_key, store_key, promotion_key)
);
