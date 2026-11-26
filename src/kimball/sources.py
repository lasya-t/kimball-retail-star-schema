"""Deterministic daily extracts for March 2025: what each source system would send that day."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from functools import lru_cache

DAYS = [date(2025, 3, 1) + timedelta(days=i) for i in range(31)]

STORES = [("S1", "Center City", "Philadelphia", "East"), ("S2", "King of Prussia", "King of Prussia", "East"),
          ("S3", "Cherry Hill", "Cherry Hill", "South")]

BASE_PRODUCTS = {  # code: (name, category, brand, list price)
    "P100": ("Galaxy S25", "Phones", "Samsung", 799.0), "P101": ("iPhone 16", "Phones", "Apple", 829.0),
    "P102": ("Pixel 9", "Phones", "Google", 699.0), "P200": ("Clear Case S25", "Cases", "Spigen", 25.0),
    "P201": ("Leather Case 16", "Cases", "Apple", 49.0), "P202": ("Rugged Case Pixel", "Cases", "OtterBox", 45.0),
    "P300": ("Pro Earbuds", "Accessories", "Samsung", 149.0), "P301": ("Sport Earbuds", "Audio", "Beats", 129.0),
    "P400": ("65W Charger", "Chargers", "Anker", 39.0), "P401": ("Car Mount", "Accessories", "iOttie", 29.0),
    "P500": ("Screen Protector", "Accessories", "Zagg", 19.0), "P600": ("Smart Watch 7", "Wearables", "Samsung", 299.0),
}
LATE_PRODUCT = ("P900", "Fold Case", "Cases", "Spigen", 35.0)  # sold from 03-15, product feed has it from 03-20
LATE_SOLD_FROM, LATE_FEED_FROM = date(2025, 3, 15), date(2025, 3, 20)
RECATEGORIZED = date(2025, 3, 10)  # Pro Earbuds move Accessories -> Audio
PRICE_CUT = date(2025, 3, 17)       # Pixel 9 list price 699 -> 599

PROMOS = [("SPRAUDIO", "Spring audio sale", 20.0, date(2025, 3, 10), date(2025, 3, 20), ["S1", "S2"], ["P300", "P301"]),
          ("CASECLR", "Case clearance", 30.0, date(2025, 3, 25), date(2025, 3, 31), ["S1", "S2", "S3"],
           ["P200", "P201", "P202", "P900"]),
          ("MOUNTWK", "Car mount week", 25.0, date(2025, 3, 3), date(2025, 3, 9), ["S3"], ["P401"])]
SLOW_MOVERS = {"P401": 0.25}  # car mounts barely sell, promotion or not


def products(day: date) -> list[tuple]:
    rows = []
    for code, (name, cat, brand, price) in BASE_PRODUCTS.items():
        if code == "P300" and day >= RECATEGORIZED:
            cat = "Audio"
        if code == "P102" and day >= PRICE_CUT:
            price = 599.0
        rows.append((day, code, name, cat, brand, price))
    if day >= LATE_FEED_FROM:
        rows.append((day, *LATE_PRODUCT))
    return rows


def customers(day: date) -> list[tuple]:
    tiers = ["Basic", "Silver", "Gold"]
    rows = [(f"C{i:04d}", f"Customer {i}", f"c{i}@example.com", tiers[i % 3]) for i in range(1, 201)]
    if day >= date(2025, 3, 12):  # a customer moves up a tier; type 1 just overwrites
        rows[6] = (rows[6][0], rows[6][1], rows[6][2], "Gold")
    return rows


def promotions(day: date) -> list[tuple]:
    return [(c, n, pct, s, e, st, p) for c, n, pct, s, e, stores, prods in PROMOS if s <= day <= e
            for st in stores for p in prods]


def _price(code: str, day: date) -> float:
    if code == LATE_PRODUCT[0]:
        return LATE_PRODUCT[4]
    return [r for r in products(day) if r[1] == code][0][5]


PROMO_UPLIFT = 1.6  # promoted items are this much more likely to be picked


@lru_cache(maxsize=1)
def _simulate() -> tuple[dict, dict, int]:
    """Run the month day by day so sales can never exceed stock.

    Stock starts at 60 per product and store, and 40 more arrive every Monday morning. A line that would take
    stock below zero isn't sold: the warehouse never sees that lost demand.
    """
    stock: dict = {}
    sales_by_day, stock_by_day, lost = {}, {}, 0
    for day in DAYS:
        rng = random.Random(day.toordinal())
        codes = list(BASE_PRODUCTS) + ([LATE_PRODUCT[0]] if day >= LATE_SOLD_FROM else [])
        for st, *_ in STORES:
            for c in codes:
                stock.setdefault((st, c), 60)
                if day.weekday() == 0 and day != DAYS[0]:
                    stock[(st, c)] += 40
        active = {(st, p): (c, pct) for c, _, pct, s0, e, stores, prods in PROMOS if s0 <= day <= e
                  for st in stores for p in prods}
        rows = []
        for store, *_ in STORES:
            weights = [SLOW_MOVERS.get(c, 3 if c.startswith("P1") else 1.5 if c in ("P300", "P301") else 2)
                       * (PROMO_UPLIFT if (store, c) in active else 1) for c in codes]
            for r in range(rng.randint(25, 40)):
                receipt = f"{store}-{day:%m%d}-{r:03d}"
                cust = None if rng.random() < 0.3 else f"C{rng.randint(1, 200):04d}"
                if rng.random() < 0.01:
                    cust = "C9999"  # unknown to the CRM feed
                picked = rng.choices(codes, weights, k=rng.randint(1, 3))
                line = 0
                for code in dict.fromkeys(picked):
                    qty = 1 + (rng.random() < 0.1)
                    if stock[(store, code)] < qty:
                        lost += 1
                        continue
                    stock[(store, code)] -= qty
                    line += 1
                    price = _price(code, day)
                    promo = active.get((store, code))
                    disc = round(price * qty * promo[1] / 100, 2) if promo else 0.0
                    ts = datetime(day.year, day.month, day.day, rng.randint(10, 20), rng.randint(0, 59))
                    rows.append((receipt, line, ts, store, code, cust, qty, price, disc,
                                 promo[0] if promo else None))
        sales_by_day[day] = rows
        stock_by_day[day] = [(day, st, c, stock[(st, c)]) for st, *_ in STORES for c in codes]
    return sales_by_day, stock_by_day, lost


def sales(day: date) -> list[tuple]:
    return _simulate()[0][day]


def inventory(day: date) -> list[tuple]:
    """Closing stock per product and store after the day's sales."""
    return _simulate()[1][day]


def lost_sales_lines() -> int:
    return _simulate()[2]
