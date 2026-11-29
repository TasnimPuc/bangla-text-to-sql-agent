"""Demo database: "দেশি বাজার" — a super-shop chain with branches in 6 districts (SQLite, deterministic).

Sales value of an order line = quantity * unit_price * (1 - discount_pct / 100)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np

# (name_bn, name_en, category_bn, unit, price, popularity)
PRODUCTS = [
    ("মিনিকেট চাল ৫ কেজি", "Miniket rice 5kg", "চাল-ডাল", "প্যাকেট", 420, 9), ("নাজিরশাইল চাল ৫ কেজি", "Nazirshail rice 5kg", "চাল-ডাল", "প্যাকেট", 480, 6),
    ("মসুর ডাল ১ কেজি", "Lentils 1kg", "চাল-ডাল", "প্যাকেট", 135, 8), ("মুগ ডাল ১ কেজি", "Mung dal 1kg", "চাল-ডাল", "প্যাকেট", 160, 4),
    ("সয়াবিন তেল ১ লিটার", "Soybean oil 1L", "তেল-মসলা", "বোতল", 175, 9), ("সরিষার তেল ৫০০ মিলি", "Mustard oil 500ml", "তেল-মসলা", "বোতল", 150, 5),
    ("হলুদ গুঁড়া ২০০ গ্রাম", "Turmeric 200g", "তেল-মসলা", "প্যাকেট", 90, 5), ("মরিচ গুঁড়া ২০০ গ্রাম", "Chilli powder 200g", "তেল-মসলা", "প্যাকেট", 95, 5),
    ("চিনি ১ কেজি", "Sugar 1kg", "তেল-মসলা", "প্যাকেট", 130, 8), ("লবণ ১ কেজি", "Salt 1kg", "তেল-মসলা", "প্যাকেট", 42, 7),
    ("চা পাতা ৪০০ গ্রাম", "Tea 400g", "পানীয়", "প্যাকেট", 210, 6), ("কোমল পানীয় ২ লিটার", "Soft drink 2L", "পানীয়", "বোতল", 150, 6),
    ("মিনারেল ওয়াটার ১.৫ লিটার", "Mineral water 1.5L", "পানীয়", "বোতল", 30, 9), ("আমের জুস ১ লিটার", "Mango juice 1L", "পানীয়", "প্যাকেট", 120, 4),
    ("চানাচুর ৩৫০ গ্রাম", "Chanachur 350g", "স্ন্যাকস", "প্যাকেট", 80, 6), ("বিস্কুট ফ্যামিলি প্যাক", "Biscuits family pack", "স্ন্যাকস", "প্যাকেট", 110, 7),
    ("চিপস ১০০ গ্রাম", "Chips 100g", "স্ন্যাকস", "প্যাকেট", 60, 5), ("সেমাই ২০০ গ্রাম", "Vermicelli 200g", "স্ন্যাকস", "প্যাকেট", 45, 3),
    ("তরল দুধ ১ লিটার", "Milk 1L", "দুগ্ধজাত", "প্যাকেট", 100, 8), ("মিষ্টি দই ৫০০ গ্রাম", "Sweet yogurt 500g", "দুগ্ধজাত", "কাপ", 160, 4),
    ("গুঁড়া দুধ ৫০০ গ্রাম", "Milk powder 500g", "দুগ্ধজাত", "প্যাকেট", 450, 4), ("ডিম ১২টি", "Eggs (12)", "দুগ্ধজাত", "ডজন", 150, 7),
    ("সাবান ১০০ গ্রাম", "Soap 100g", "প্রসাধনী", "পিস", 55, 6), ("শ্যাম্পু ১৮০ মিলি", "Shampoo 180ml", "প্রসাধনী", "বোতল", 260, 4),
    ("টুথপেস্ট ১৪০ গ্রাম", "Toothpaste 140g", "প্রসাধনী", "পিস", 140, 5), ("ডিটারজেন্ট ১ কেজি", "Detergent 1kg", "প্রসাধনী", "প্যাকেট", 190, 5),
    ("হ্যান্ডওয়াশ ২০০ মিলি", "Handwash 200ml", "প্রসাধনী", "বোতল", 120, 4), ("আটা ২ কেজি", "Flour 2kg", "চাল-ডাল", "প্যাকেট", 130, 6),
]
BRANCHES = [("ধানমন্ডি শাখা", "ঢাকা"), ("মিরপুর শাখা", "ঢাকা"), ("উত্তরা শাখা", "ঢাকা"), ("জিইসি শাখা", "চট্টগ্রাম"),
            ("আগ্রাবাদ শাখা", "চট্টগ্রাম"), ("জিন্দাবাজার শাখা", "সিলেট"), ("সাহেব বাজার শাখা", "রাজশাহী"),
            ("সোনাডাঙ্গা শাখা", "খুলনা"), ("নতুন বাজার শাখা", "বরিশাল")]
FIRST_M = ["রহিম", "করিম", "সাকিব", "তানভীর", "আরিফ", "নাঈম", "ফাহিম", "রাকিব", "সজীব", "মাহফুজ", "জুবায়ের", "ইমরান"]
FIRST_F = ["নুসরাত", "সুমাইয়া", "তাসনিম", "ফারজানা", "মিম", "রিয়া", "সাদিয়া", "জান্নাত", "শারমিন", "লামিয়া"]
LAST = ["হোসেন", "আহমেদ", "চৌধুরী", "ইসলাম", "রহমান", "খান", "সরকার", "দাস", "মিয়া", "হক"]
PAYMENTS = [("ক্যাশ", .45), ("বিকাশ", .25), ("নগদ", .12), ("কার্ড", .18)]
TIERS = [("সাধারণ", .65), ("সিলভার", .25), ("গোল্ড", .10)]

SCHEMA_SQL = """
CREATE TABLE products (product_id INTEGER PRIMARY KEY, name_bn TEXT, name_en TEXT, category TEXT, unit TEXT, unit_price REAL);
CREATE TABLE branches (branch_id INTEGER PRIMARY KEY, name TEXT, district TEXT);
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT, gender TEXT, district TEXT, tier TEXT, joined_on TEXT);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, order_date TEXT, branch_id INTEGER REFERENCES branches,
                     customer_id INTEGER REFERENCES customers, payment_method TEXT);
CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders,
                          product_id INTEGER REFERENCES products, quantity INTEGER, unit_price REAL, discount_pct REAL);
CREATE INDEX ix_orders_date ON orders(order_date);
CREATE INDEX ix_items_order ON order_items(order_id);
"""

SCHEMA_TEXT = """Tables (SQLite):
products(product_id, name_bn, name_en, category, unit, unit_price)  -- পণ্য; category: চাল-ডাল, তেল-মসলা, পানীয়, স্ন্যাকস, দুগ্ধজাত, প্রসাধনী
branches(branch_id, name, district)  -- শাখা; district: ঢাকা, চট্টগ্রাম, সিলেট, রাজশাহী, খুলনা, বরিশাল
customers(customer_id, name, gender, district, tier, joined_on)  -- গ্রাহক; gender: পুরুষ/নারী; tier: সাধারণ/সিলভার/গোল্ড
orders(order_id, order_date, branch_id, customer_id, payment_method)  -- অর্ডার; order_date 'YYYY-MM-DD'; customer_id NULL = walk-in; payment_method: ক্যাশ/বিকাশ/নগদ/কার্ড
order_items(item_id, order_id, product_id, quantity, unit_price, discount_pct)  -- অর্ডারের লাইন
Notes: বিক্রি / আয় (sales, taka) = SUM(order_items.quantity * order_items.unit_price * (1 - order_items.discount_pct / 100)).
"কয়টি / পরিমাণ / ইউনিট" = SUM(quantity). Join order_items -> orders on order_id, -> products on product_id, orders -> branches on branch_id."""


def _pick(rng, pairs, n):
    vals, p = zip(*pairs)
    return rng.choice(list(vals), size=n, p=np.array(p) / sum(p))


def build(path: Path, cfg) -> Path:
    """Create (or reuse) the demo database for cfg.start_date .. cfg.today."""
    path = Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(cfg.seed)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA_SQL)
    con.executemany("INSERT INTO products VALUES (?,?,?,?,?,?)",
                    [(i + 1, a, b, c, d, float(e)) for i, (a, b, c, d, e, _) in enumerate(PRODUCTS)])
    con.executemany("INSERT INTO branches VALUES (?,?,?)", [(i + 1, a, b) for i, (a, b) in enumerate(BRANCHES)])
    d0, d1 = date.fromisoformat(cfg.start_date), date.fromisoformat(cfg.today) - timedelta(days=1)
    days = (d1 - d0).days + 1
    districts = sorted({b for _, b in BRANCHES})
    cust = []
    for i in range(cfg.n_customers):
        g = "নারী" if rng.random() < .45 else "পুরুষ"
        first = rng.choice(FIRST_F if g == "নারী" else FIRST_M)
        joined = d0 + timedelta(days=int(rng.integers(0, days)))
        cust.append((i + 1, f"{first} {rng.choice(LAST)}", g, str(rng.choice(districts)), str(_pick(rng, TIERS, 1)[0]),
                     joined.isoformat()))
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", cust)
    pop = np.array([p[5] for p in PRODUCTS], float)
    branch_w = np.array([1.6, 1.3, 1.2, 1.4, 1.1, .8, .7, .7, .6])
    orders, items = [], []
    oid = iid = 0
    for k in range(days):
        day = d0 + timedelta(days=k)
        season = 1 + .25 * np.sin(2 * np.pi * (day.timetuple().tm_yday / 365.0)) + .08 * (k / days)
        n = rng.poisson(cfg.orders_per_day * season * (1.15 if day.weekday() in (3, 4) else 1.0))   # Thu/Fri busier
        br = rng.choice(len(BRANCHES), n, p=branch_w / branch_w.sum()) + 1
        pay = _pick(rng, PAYMENTS, n)
        for j in range(n):
            oid += 1
            joined_ok = [c for c in rng.integers(1, cfg.n_customers + 1, 3) if cust[c - 1][5] <= day.isoformat()]
            cid = int(joined_ok[0]) if joined_ok and rng.random() < .7 else None
            orders.append((oid, day.isoformat(), int(br[j]), cid, str(pay[j])))
            w = pop.copy()
            if day.month in (3, 4) and day.year == 2024 or day.month == 3 and day.year in (2025, 2026):
                w[17] *= 6; w[8] *= 1.5                                   # Ramadan / Eid: semai + sugar
            for p in rng.choice(len(PRODUCTS), int(rng.integers(1, 6)), replace=False, p=w / w.sum()):
                iid += 1
                price = PRODUCTS[p][4] * (1 + .06 * (day.year - 2024))      # yearly price rise
                disc = float(rng.choice([0, 0, 0, 5, 10]))
                items.append((iid, oid, int(p) + 1, int(rng.integers(1, 4)), round(price, 2), disc))
    con.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?,?,?,?,?,?)", items)
    con.commit()
    con.close()
    tmp.replace(path)
    return path


def stats(path) -> dict:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
           for t in ("products", "branches", "customers", "orders", "order_items")}
    out["first_day"], out["last_day"] = con.execute("SELECT MIN(order_date), MAX(order_date) FROM orders").fetchone()
    con.close()
    return out
