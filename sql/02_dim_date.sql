INSERT INTO dw.dim_date
SELECT to_char(d, 'YYYYMMDD')::int, d, trim(to_char(d, 'Day')), extract(isodow FROM d) >= 6,
       extract(week FROM d)::int, trim(to_char(d, 'Month')), extract(month FROM d)::int, extract(year FROM d)::int
FROM generate_series(date '2025-01-01', date '2025-12-31', interval '1 day') AS g(d);
