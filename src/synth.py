"""Synthetic Bangla question -> SQL pairs for LoRA fine-tuning (templates x slot values x phrasings).
Every generated SQL is executed on the demo database; pairs that fail or equal a benchmark question are dropped."""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta

from .benchmark import QUESTIONS
from .shopdb import BRANCHES, PRODUCTS
from .sqltools import en_to_bn_digits

S = "oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)"
J = "FROM order_items oi JOIN orders o ON o.order_id = oi.order_id"
JP = "JOIN products p ON p.product_id = oi.product_id"
JB = "JOIN branches b ON b.branch_id = o.branch_id"
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর",
             "নভেম্বর", "ডিসেম্বর"]
CATS = sorted({p[2] for p in PRODUCTS})
DISTRICTS = sorted({b[1] for b in BRANCHES})
PAY = ["ক্যাশ", "বিকাশ", "নগদ", "কার্ড"]
TIERS = ["সাধারণ", "সিলভার", "গোল্ড"]
END = ["?", "?", "", " বলো।", " জানাও।", " দেখাও।"]


def _num(r, n):
    return en_to_bn_digits(str(n)) if r.random() < .7 else str(n)


def periods(today: date, r):
    """(Bangla phrase, start, end) for relative and absolute periods."""
    first = today.replace(day=1)
    lm_end = first - timedelta(days=1)
    lm = lm_end.replace(day=1)
    y = today.year
    out = [("গত মাসে", lm, lm_end), ("আগের মাসে", lm, lm_end), ("এ মাসে", first, today - timedelta(days=1)),
           ("চলতি মাসে", first, today - timedelta(days=1)), ("এ বছর", date(y, 1, 1), today - timedelta(days=1)),
           ("চলতি বছরে", date(y, 1, 1), today - timedelta(days=1)), ("গত বছর", date(y - 1, 1, 1), date(y - 1, 12, 31)),
           ("গত ৭ দিনে", today - timedelta(days=7), today - timedelta(days=1)),
           ("গত ৩০ দিনে", today - timedelta(days=30), today - timedelta(days=1))]
    for yy in range(2024, y + 1):
        out.append((f"{_num(r, yy)} সালে", date(yy, 1, 1), date(yy, 12, 31)))
        for m in range(1, 13):
            if date(yy, m, 1) < today:
                out.append((f"{_num(r, yy)} সালের {BN_MONTHS[m - 1]} মাসে", date(yy, m, 1),
                            date(yy, m, calendar.monthrange(yy, m)[1])))
    return out


def _cond(a, b, col="o.order_date"):
    return f"{col} BETWEEN '{a.isoformat()}' AND '{b.isoformat()}'"


def make_pairs(cfg, n: int, con=None):
    r = random.Random(cfg.seed)
    today = date.fromisoformat(cfg.today)
    prods = [p[0] for p in PRODUCTS]
    branches = [b[0] for b in BRANCHES]
    bench = {q for _, q, _, _ in QUESTIONS}
    pairs, seen = [], set()

    def P():
        return r.choice(periods(today, r))

    def prod_key(name):                                      # short distinctive part of the product name
        return name.split(" ")[0] if not name.startswith(("চা ", "তরল", "গুঁড়া", "মিষ্টি", "কোমল", "আমের", "মিনারেল")) \
            else " ".join(name.split(" ")[:2])

    T = []

    def t(fn):
        T.append(fn)
        return fn

    @t
    def total_sales():
        ph, a, b = P()
        q = r.choice([f"{ph} মোট বিক্রি কত", f"{ph} মোট কত টাকার বিক্রি হয়েছে", f"{ph} আয় কত হয়েছে",
                      f"{ph} কত টাকা বিক্রি হলো"])
        return q, f"SELECT SUM({S}) {J} WHERE {_cond(a, b)}"

    @t
    def district_sales():
        ph, a, b = P(); d = r.choice(DISTRICTS)
        q = r.choice([f"{ph} {d} জেলার শাখাগুলোর মোট বিক্রি কত", f"{d}-এর শাখাগুলোতে {ph} কত টাকার বিক্রি হয়েছে"])
        return q, f"SELECT SUM({S}) {J} {JB} WHERE b.district = '{d}' AND {_cond(a, b)}"

    @t
    def product_sales():
        ph, a, b = P(); p = r.choice(prods); k = prod_key(p)
        q = r.choice([f"{ph} {k} থেকে কত টাকার বিক্রি হয়েছে", f"{k}-এর {ph} মোট বিক্রি কত"])
        return q, f"SELECT SUM({S}) {J} {JP} WHERE p.name_bn LIKE '%{k}%' AND {_cond(a, b)}"

    @t
    def product_qty():
        ph, a, b = P(); p = r.choice(prods); k = prod_key(p)
        q = r.choice([f"{ph} {k} কয়টি বিক্রি হয়েছে", f"{ph} কত ইউনিট {k} বিক্রি হলো"])
        return q, f"SELECT SUM(oi.quantity) {J} {JP} WHERE p.name_bn LIKE '%{k}%' AND {_cond(a, b)}"

    @t
    def topk_products():
        ph, a, b = P(); k = r.choice([3, 5, 10])
        q = r.choice([f"{ph} আয়ের দিক থেকে সেরা {_num(r, k)}টি পণ্য কোনগুলো", f"{ph} সবচেয়ে বেশি বিক্রি হওয়া {_num(r, k)}টি পণ্যের নাম"])
        return q, f"SELECT p.name_bn {J} {JP} WHERE {_cond(a, b)} GROUP BY p.product_id ORDER BY SUM({S}) DESC LIMIT {k}"

    @t
    def top_product_qty():
        ph, a, b = P()
        q = r.choice([f"{ph} সবচেয়ে বেশি ইউনিট বিক্রি হয়েছে কোন পণ্যের", f"{ph} পরিমাণে সবচেয়ে বেশি বিক্রি হওয়া পণ্য কোনটি"])
        return q, f"SELECT p.name_bn {J} {JP} WHERE {_cond(a, b)} GROUP BY p.product_id ORDER BY SUM(oi.quantity) DESC LIMIT 1"

    @t
    def top_product_rev():
        ph, a, b = P()
        q = r.choice([f"{ph} সবচেয়ে বেশি বিক্রি কোন পণ্যের", f"{ph} কোন পণ্য থেকে সবচেয়ে বেশি আয় হয়েছে"])
        return q, f"SELECT p.name_bn {J} {JP} WHERE {_cond(a, b)} GROUP BY p.product_id ORDER BY SUM({S}) DESC LIMIT 1"

    @t
    def top_branch():
        ph, a, b = P(); best = r.random() < .7
        q = f"{ph} কোন শাখার বিক্রি সবচেয়ে {'বেশি' if best else 'কম'}"
        return q, (f"SELECT b.name {J} {JB} WHERE {_cond(a, b)} GROUP BY b.branch_id "
                   f"ORDER BY SUM({S}) {'DESC' if best else 'ASC'} LIMIT 1")

    @t
    def order_count():
        ph, a, b = P()
        return r.choice([f"{ph} মোট কয়টি অর্ডার হয়েছে", f"{ph} অর্ডার সংখ্যা কত"]), \
            f"SELECT COUNT(*) FROM orders o WHERE {_cond(a, b)}"

    @t
    def pay_count():
        ph, a, b = P(); m = r.choice(PAY)
        return f"{ph} {m}-এ পেমেন্ট হয়েছে এমন অর্ডার কয়টি", \
            f"SELECT COUNT(*) FROM orders o WHERE o.payment_method = '{m}' AND {_cond(a, b)}"

    @t
    def pay_group():
        ph, a, b = P()
        return f"{ph} কোন পেমেন্ট পদ্ধতিতে কয়টি অর্ডার হয়েছে", \
            f"SELECT o.payment_method, COUNT(*) FROM orders o WHERE {_cond(a, b)} GROUP BY o.payment_method"

    @t
    def cat_sales():
        ph, a, b = P(); c = r.choice(CATS)
        return f"{ph} '{c}' ক্যাটাগরির মোট বিক্রি কত", \
            f"SELECT SUM({S}) {J} {JP} WHERE p.category = '{c}' AND {_cond(a, b)}"

    @t
    def cat_group():
        ph, a, b = P()
        return f"{ph} প্রতিটি ক্যাটাগরির বিক্রি বেশি থেকে কম ক্রমে", \
            f"SELECT p.category, SUM({S}) s {J} {JP} WHERE {_cond(a, b)} GROUP BY p.category ORDER BY s DESC"

    @t
    def monthly():
        y = r.choice([2024, 2025])
        return f"{_num(r, y)} সালের প্রতি মাসের বিক্রি (মাস YYYY-MM আকারে) দেখাও", \
            (f"SELECT strftime('%Y-%m', o.order_date) m, SUM({S}) {J} WHERE o.order_date BETWEEN '{y}-01-01' AND "
             f"'{y}-12-31' GROUP BY m ORDER BY m")

    @t
    def best_month_orders():
        y = r.choice([2024, 2025])
        return f"{_num(r, y)} সালে কোন মাসে অর্ডার সবচেয়ে কম হয়েছে (YYYY-MM)", \
            (f"SELECT strftime('%Y-%m', order_date) m FROM orders WHERE order_date BETWEEN '{y}-01-01' AND '{y}-12-31' "
             "GROUP BY m ORDER BY COUNT(*) ASC LIMIT 1")

    @t
    def aov():
        ph, a, b = P()
        return f"{ph} প্রতি অর্ডারে গড়ে কত টাকার কেনাকাটা হয়েছে", \
            f"SELECT AVG(t) FROM (SELECT oi.order_id, SUM({S}) t {J} WHERE {_cond(a, b)} GROUP BY oi.order_id)"

    @t
    def cust_count():
        tr, g, d = r.choice(TIERS + [None]), r.choice(["পুরুষ", "নারী", None]), r.choice(DISTRICTS + [None])
        parts, words = [], []
        if d: parts.append(f"district = '{d}'"); words.append(f"{d}-এর")
        if tr: parts.append(f"tier = '{tr}'"); words.append(f"{tr} টিয়ারের")
        if g: parts.append(f"gender = '{g}'"); words.append(g)
        w = " AND ".join(parts) or "1=1"
        return f"{' '.join(words)} গ্রাহক কতজন".strip(), f"SELECT COUNT(*) FROM customers WHERE {w}"

    @t
    def price():
        p = r.choice(prods)
        return r.choice([f"{p}-এর দাম কত", f"{p} এর মূল্য কত টাকা"]), f"SELECT unit_price FROM products WHERE name_bn = '{p}'"

    @t
    def cat_list():
        c = r.choice(CATS)
        return f"'{c}' ক্যাটাগরিতে কোন কোন পণ্য আছে", f"SELECT name_bn FROM products WHERE category = '{c}'"

    @t
    def price_filter():
        v = r.choice([50, 100, 120, 200, 300]); gt = r.random() < .5
        return f"{_num(r, v)} টাকার {'বেশি' if gt else 'কম'} দামের পণ্যের তালিকা", \
            f"SELECT name_bn FROM products WHERE unit_price {'>' if gt else '<'} {v}"

    @t
    def joined():
        y = r.choice([2024, 2025, 2026])
        return f"{_num(r, y)} সালে কতজন নতুন গ্রাহক যুক্ত হয়েছেন", \
            f"SELECT COUNT(*) FROM customers WHERE joined_on BETWEEN '{y}-01-01' AND '{y}-12-31'"

    @t
    def best_customer():
        ph, a, b = P()
        return f"{ph} কোন গ্রাহক সবচেয়ে বেশি টাকা খরচ করেছেন", \
            (f"SELECT c.name {J} JOIN customers c ON c.customer_id = o.customer_id WHERE {_cond(a, b)} "
             f"GROUP BY c.customer_id ORDER BY SUM({S}) DESC LIMIT 1")

    @t
    def fewest_branch_orders():
        ph, a, b = P(); d = r.choice(DISTRICTS)
        return f"{ph} {d}-এর কোন শাখায় সবচেয়ে বেশি অর্ডার হয়েছে", \
            (f"SELECT b.name FROM orders o {JB} WHERE b.district = '{d}' AND {_cond(a, b)} GROUP BY b.branch_id "
             "ORDER BY COUNT(*) DESC LIMIT 1")

    @t
    def discount_total():
        ph, a, b = P()
        return f"{ph} ছাড় বাবদ মোট কত টাকা দেওয়া হয়েছে", \
            f"SELECT SUM(oi.quantity * oi.unit_price * oi.discount_pct / 100.0) {J} WHERE {_cond(a, b)}"

    @t
    def walkin():
        ph, a, b = P()
        return f"{ph} নিবন্ধনহীন (walk-in) গ্রাহকের অর্ডার কয়টি", \
            f"SELECT COUNT(*) FROM orders o WHERE o.customer_id IS NULL AND {_cond(a, b)}"

    @t
    def weekday():
        y = r.choice([2024, 2025, 2026]); dn, wd = r.choice([("শুক্রবার", 5), ("শনিবার", 6), ("রবিবার", 0), ("বৃহস্পতিবার", 4)])
        return f"{_num(r, y)} সালে {dn} দিনে কয়টি অর্ডার হয়েছে", \
            (f"SELECT COUNT(*) FROM orders WHERE order_date BETWEEN '{y}-01-01' AND '{y}-12-31' "
             f"AND strftime('%w', order_date) = '{wd}'")

    @t
    def growth():
        y1 = r.choice([2024, 2025]); y2 = y1 + 1
        if y2 >= today.year:
            y1, y2 = 2024, 2025
        return f"{_num(r, y1)} থেকে {_num(r, y2)} সালে বিক্রি কত শতাংশ বদলেছে", \
            (f"SELECT (SUM(CASE WHEN o.order_date LIKE '{y2}%' THEN {S} END) - SUM(CASE WHEN o.order_date LIKE '{y1}%' "
             f"THEN {S} END)) * 100.0 / SUM(CASE WHEN o.order_date LIKE '{y1}%' THEN {S} END) {J}")

    @t
    def having_branch():
        y = r.choice([2024, 2025]); v = r.choice([30, 40, 60])
        return f"{_num(r, y)} সালে {_num(r, v)} লাখ টাকার কম বিক্রি হয়েছে এমন শাখাগুলো", \
            (f"SELECT b.name {J} {JB} WHERE o.order_date BETWEEN '{y}-01-01' AND '{y}-12-31' GROUP BY b.branch_id "
             f"HAVING SUM({S}) < {v * 100000}")

    @t
    def tier_sales():
        ph, a, b = P()
        return f"{ph} প্রতিটি গ্রাহক টিয়ারের মোট কেনাকাটা", \
            (f"SELECT c.tier, SUM({S}) {J} JOIN customers c ON c.customer_id = o.customer_id WHERE {_cond(a, b)} "
             "GROUP BY c.tier")

    @t
    def cat_count():
        return r.choice(["প্রতিটি ক্যাটাগরিতে কয়টি করে পণ্য আছে", "ক্যাটাগরি অনুযায়ী পণ্যের সংখ্যা"]), \
            "SELECT category, COUNT(*) FROM products GROUP BY category"

    @t
    def banglish():
        ph, a, b = r.choice([("gato mase", *periods(today, r)[0][1:]), ("ei bochor", *periods(today, r)[4][1:])])
        kind = r.choice(["orders", "sales"])
        if kind == "orders":
            return f"{ph} koyta order hoyeche", f"SELECT COUNT(*) FROM orders o WHERE {_cond(a, b)}"
        return f"{ph} sobcheye beshi bikri kon product er", \
            f"SELECT p.name_bn {J} {JP} WHERE {_cond(a, b)} GROUP BY p.product_id ORDER BY SUM({S}) DESC LIMIT 1"

    tries = 0
    while len(pairs) < n and tries < n * 20:
        tries += 1
        fn = r.choice(T)
        q, sql = fn()
        q = q + r.choice(END)
        if q in seen or q in bench:
            continue
        if con is not None:
            try:
                con.execute(f"EXPLAIN QUERY PLAN {sql}")
            except Exception:
                continue
        seen.add(q)
        pairs.append(dict(question=q, sql=sql, template=fn.__name__))
    return pairs
