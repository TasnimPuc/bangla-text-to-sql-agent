"""Hand-written Bangla benchmark (gold SQL) for the demo database with today = 2026-11-29.
Phrasings are written independently of the training templates; tags group the questions by skill."""
from __future__ import annotations

S = "oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)"
J = "FROM order_items oi JOIN orders o ON o.order_id = oi.order_id"
LAST_MONTH = "o.order_date BETWEEN '2026-10-01' AND '2026-10-31'"

QUESTIONS = [
    # --- simple lookups / counts ---
    ("q01", "মোট কয়টি পণ্য আছে?", "SELECT COUNT(*) FROM products", "simple"),
    ("q02", "কোন কোন জেলায় আমাদের শাখা আছে?", "SELECT DISTINCT district FROM branches", "simple"),
    ("q03", "সবচেয়ে দামি পণ্যের নাম কী?", "SELECT name_bn FROM products ORDER BY unit_price DESC LIMIT 1", "topk"),
    ("q04", "'পানীয়' ক্যাটাগরিতে কয়টি পণ্য আছে?", "SELECT COUNT(*) FROM products WHERE category = 'পানীয়'", "simple"),
    ("q05", "ঢাকায় আমাদের কয়টি শাখা আছে?", "SELECT COUNT(*) FROM branches WHERE district = 'ঢাকা'", "simple"),
    ("q06", "মোট গ্রাহক কতজন?", "SELECT COUNT(*) FROM customers", "simple"),
    ("q07", "গোল্ড টিয়ারের নারী গ্রাহক কতজন আছেন?",
     "SELECT COUNT(*) FROM customers WHERE tier = 'গোল্ড' AND gender = 'নারী'", "simple"),
    ("q08", "১৫০ টাকার বেশি দামের পণ্যগুলো কী কী?", "SELECT name_bn FROM products WHERE unit_price > 150", "simple"),
    ("q09", "সয়াবিন তেলের দাম কত?", "SELECT unit_price FROM products WHERE name_bn LIKE '%সয়াবিন%'", "simple"),
    ("q10", "সবচেয়ে সস্তা ৩টি পণ্যের নাম ও দাম দেখাও।",
     "SELECT name_bn, unit_price FROM products ORDER BY unit_price ASC LIMIT 3", "topk"),
    ("q11", "কোন ক্যাটাগরিতে পণ্যের সংখ্যা সবচেয়ে বেশি?",
     "SELECT category FROM products GROUP BY category ORDER BY COUNT(*) DESC LIMIT 1", "groupby"),
    ("q12", "প্রতিটি জেলায় কয়টি করে শাখা আছে?", "SELECT district, COUNT(*) FROM branches GROUP BY district", "groupby"),
    ("q13", "পুরুষ ও নারী গ্রাহকের সংখ্যা আলাদা করে দেখাও।", "SELECT gender, COUNT(*) FROM customers GROUP BY gender",
     "groupby"),
    ("q14", "কোন জেলার গ্রাহক সংখ্যা সবচেয়ে বেশি?",
     "SELECT district FROM customers GROUP BY district ORDER BY COUNT(*) DESC LIMIT 1", "groupby"),
    ("q15", "২০২৬ সালে নতুন কতজন গ্রাহক যোগ দিয়েছেন?",
     "SELECT COUNT(*) FROM customers WHERE joined_on BETWEEN '2026-01-01' AND '2026-12-31'", "date"),
    # --- orders ---
    ("q16", "২০২৫ সালে মোট কয়টি অর্ডার হয়েছে?",
     "SELECT COUNT(*) FROM orders WHERE order_date BETWEEN '2025-01-01' AND '2025-12-31'", "date"),
    ("q17", "বিকাশে পেমেন্ট করা অর্ডার মোট কয়টি?", "SELECT COUNT(*) FROM orders WHERE payment_method = 'বিকাশ'", "simple"),
    ("q18", "প্রতিটি পেমেন্ট পদ্ধতিতে কয়টি অর্ডার হয়েছে?",
     "SELECT payment_method, COUNT(*) FROM orders GROUP BY payment_method", "groupby"),
    ("q19", "গত ৭ দিনে মোট কয়টি অর্ডার হয়েছে?",
     "SELECT COUNT(*) FROM orders WHERE order_date BETWEEN '2026-11-22' AND '2026-11-28'", "date"),
    ("q20", "ওয়াক-ইন (নিবন্ধন ছাড়া) গ্রাহকদের অর্ডার কয়টি?", "SELECT COUNT(*) FROM orders WHERE customer_id IS NULL",
     "simple"),
    ("q21", "২০২৬ সালে শুক্রবারে মোট কয়টি অর্ডার হয়েছে?",
     "SELECT COUNT(*) FROM orders WHERE order_date BETWEEN '2026-01-01' AND '2026-12-31' AND strftime('%w', order_date) = '5'",
     "date"),
    ("q22", "গত মাসে প্রতিদিন গড়ে কয়টি অর্ডার হয়েছে?",
     "SELECT COUNT(*) * 1.0 / COUNT(DISTINCT order_date) FROM orders o WHERE " + LAST_MONTH, "date"),
    ("q23", "মিরপুর শাখায় ২০২৬ সালে মোট কয়টি অর্ডার হয়েছে?",
     "SELECT COUNT(*) FROM orders o JOIN branches b ON b.branch_id = o.branch_id WHERE b.name LIKE '%মিরপুর%' "
     "AND o.order_date BETWEEN '2026-01-01' AND '2026-12-31'", "join"),
    ("q24", "২০২৫ সালের কোন মাসে সবচেয়ে বেশি অর্ডার হয়েছে? (YYYY-MM আকারে)",
     "SELECT strftime('%Y-%m', order_date) m FROM orders WHERE order_date BETWEEN '2025-01-01' AND '2025-12-31' "
     "GROUP BY m ORDER BY COUNT(*) DESC LIMIT 1", "date"),
    ("q25", "প্রতি অর্ডারে গড়ে কয়টি আইটেম লাইন থাকে?",
     "SELECT AVG(c) FROM (SELECT order_id, COUNT(*) c FROM order_items GROUP BY order_id)", "aggregate"),
    ("q26", "গত মাসে ঢাকার কোন শাখায় সবচেয়ে কম অর্ডার হয়েছে?",
     "SELECT b.name FROM orders o JOIN branches b ON b.branch_id = o.branch_id WHERE b.district = 'ঢাকা' AND "
     + LAST_MONTH + " GROUP BY b.branch_id ORDER BY COUNT(*) ASC LIMIT 1", "join"),
    # --- sales (revenue) ---
    ("q27", "গত মাসে মোট বিক্রি কত টাকা?", f"SELECT SUM({S}) {J} WHERE {LAST_MONTH}", "date"),
    ("q28", "gato mase total koto taka bikri hoyeche?", f"SELECT SUM({S}) {J} WHERE {LAST_MONTH}", "banglish"),
    ("q29", "গত মাসে সবচেয়ে বেশি বিক্রি হয়েছে কোন পণ্য?",
     f"SELECT p.name_bn {J} JOIN products p ON p.product_id = oi.product_id WHERE {LAST_MONTH} "
     f"GROUP BY p.product_id ORDER BY SUM({S}) DESC LIMIT 1", "join"),
    ("q30", "গত মাসে সবচেয়ে বেশি পরিমাণে (ইউনিট সংখ্যায়) বিক্রি হয়েছে কোন পণ্য?",
     f"SELECT p.name_bn {J} JOIN products p ON p.product_id = oi.product_id WHERE {LAST_MONTH} "
     "GROUP BY p.product_id ORDER BY SUM(oi.quantity) DESC LIMIT 1", "join"),
    ("q31", "এ বছর (২০২৬) কোন শাখার বিক্রি সবচেয়ে বেশি?",
     f"SELECT b.name {J} JOIN branches b ON b.branch_id = o.branch_id WHERE o.order_date BETWEEN '2026-01-01' AND "
     f"'2026-12-31' GROUP BY b.branch_id ORDER BY SUM({S}) DESC LIMIT 1", "join"),
    ("q32", "চট্টগ্রামের শাখাগুলোর গত মাসের মোট বিক্রি কত?",
     f"SELECT SUM({S}) {J} JOIN branches b ON b.branch_id = o.branch_id WHERE b.district = 'চট্টগ্রাম' AND {LAST_MONTH}",
     "join"),
    ("q33", "২০২৫ সালের প্রতি মাসের মোট বিক্রি দেখাও (মাস YYYY-MM আকারে, ক্রমানুসারে)।",
     f"SELECT strftime('%Y-%m', o.order_date) m, SUM({S}) {J} WHERE o.order_date BETWEEN '2025-01-01' AND '2025-12-31' "
     "GROUP BY m ORDER BY m", "date"),
    ("q34", "গড় অর্ডার মূল্য কত টাকা?",
     f"SELECT AVG(t) FROM (SELECT oi.order_id, SUM({S}) t FROM order_items oi GROUP BY oi.order_id)", "aggregate"),
    ("q35", "'দুগ্ধজাত' ক্যাটাগরির ২০২৬ সালের মোট বিক্রি কত?",
     f"SELECT SUM({S}) {J} JOIN products p ON p.product_id = oi.product_id WHERE p.category = 'দুগ্ধজাত' AND "
     "o.order_date BETWEEN '2026-01-01' AND '2026-12-31'", "join"),
    ("q36", "২০২৫ সালে সেমাই কোন মাসে সবচেয়ে বেশি বিক্রি হয়েছে? (YYYY-MM)",
     f"SELECT strftime('%Y-%m', o.order_date) m {J} JOIN products p ON p.product_id = oi.product_id WHERE "
     "p.name_bn LIKE '%সেমাই%' AND o.order_date BETWEEN '2025-01-01' AND '2025-12-31' GROUP BY m "
     f"ORDER BY SUM({S}) DESC LIMIT 1", "date"),
    ("q37", "সিলেটের শাখা থেকে ২০২৬ সালে কোন পণ্য সবচেয়ে বেশি বিক্রি হয়েছে?",
     f"SELECT p.name_bn {J} JOIN products p ON p.product_id = oi.product_id JOIN branches b ON b.branch_id = o.branch_id "
     f"WHERE b.district = 'সিলেট' AND o.order_date BETWEEN '2026-01-01' AND '2026-12-31' GROUP BY p.product_id "
     f"ORDER BY SUM({S}) DESC LIMIT 1", "join"),
    ("q38", "১০% ছাড়ে কয়টি লাইন আইটেম বিক্রি হয়েছে?", "SELECT COUNT(*) FROM order_items WHERE discount_pct = 10",
     "simple"),
    ("q39", "২০২৫ সালে ডিসকাউন্ট বাবদ মোট কত টাকা ছাড় দেওয়া হয়েছে?",
     f"SELECT SUM(oi.quantity * oi.unit_price * oi.discount_pct / 100.0) {J} WHERE o.order_date BETWEEN '2025-01-01' AND "
     "'2025-12-31'", "aggregate"),
    ("q40", "কোন গ্রাহক সবচেয়ে বেশি টাকার কেনাকাটা করেছেন?",
     f"SELECT c.name {J} JOIN customers c ON c.customer_id = o.customer_id GROUP BY c.customer_id "
     f"ORDER BY SUM({S}) DESC LIMIT 1", "join"),
    ("q41", "২০২৪-এর তুলনায় ২০২৫ সালে মোট বিক্রি কত শতাংশ বেড়েছে?",
     f"SELECT (SUM(CASE WHEN o.order_date LIKE '2025%' THEN {S} END) - SUM(CASE WHEN o.order_date LIKE '2024%' THEN {S} END))"
     f" * 100.0 / SUM(CASE WHEN o.order_date LIKE '2024%' THEN {S} END) {J}", "compare"),
    ("q42", "২০২৬ সালে প্রতিটি ক্যাটাগরির মোট বিক্রি বেশি থেকে কম ক্রমে দেখাও।",
     f"SELECT p.category, SUM({S}) s {J} JOIN products p ON p.product_id = oi.product_id WHERE o.order_date BETWEEN "
     "'2026-01-01' AND '2026-12-31' GROUP BY p.category ORDER BY s DESC", "groupby"),
    ("q43", "সব সময় মিলিয়ে আয়ের দিক থেকে সেরা ৫টি পণ্য কোনগুলো?",
     f"SELECT p.name_bn FROM order_items oi JOIN products p ON p.product_id = oi.product_id GROUP BY p.product_id "
     f"ORDER BY SUM({S}) DESC LIMIT 5", "topk"),
    ("q44", "২০২৬ সালে কার্ডে পেমেন্ট করা অর্ডারের গড় মূল্য কত?",
     f"SELECT AVG(t) FROM (SELECT oi.order_id, SUM({S}) t {J} WHERE o.payment_method = 'কার্ড' AND o.order_date "
     "BETWEEN '2026-01-01' AND '2026-12-31' GROUP BY oi.order_id)", "aggregate"),
    ("q45", "গোল্ড গ্রাহকরা ২০২৫ সালে মোট কত টাকার কেনাকাটা করেছেন?",
     f"SELECT SUM({S}) {J} JOIN customers c ON c.customer_id = o.customer_id WHERE c.tier = 'গোল্ড' AND "
     "o.order_date BETWEEN '2025-01-01' AND '2025-12-31'", "join"),
    ("q46", "রাজশাহীর গ্রাহকরা কোন পেমেন্ট পদ্ধতি সবচেয়ে বেশি ব্যবহার করেন?",
     "SELECT o.payment_method FROM orders o JOIN customers c ON c.customer_id = o.customer_id WHERE c.district = 'রাজশাহী' "
     "GROUP BY o.payment_method ORDER BY COUNT(*) DESC LIMIT 1", "join"),
    ("q47", "চা পাতা মোট কত প্যাকেট বিক্রি হয়েছে?",
     "SELECT SUM(oi.quantity) FROM order_items oi JOIN products p ON p.product_id = oi.product_id WHERE p.name_bn LIKE '%চা পাতা%'",
     "join"),
    ("q48", "এ মাসে (নভেম্বর ২০২৬) এখন পর্যন্ত মোট বিক্রি কত?",
     f"SELECT SUM({S}) {J} WHERE o.order_date BETWEEN '2026-11-01' AND '2026-11-30'", "date"),
    ("q49", "২০২৫ সালে যেসব শাখার বিক্রি ৩৫ লক্ষ টাকার বেশি, সেগুলোর নাম দাও।",
     f"SELECT b.name {J} JOIN branches b ON b.branch_id = o.branch_id WHERE o.order_date BETWEEN '2025-01-01' AND "
     f"'2025-12-31' GROUP BY b.branch_id HAVING SUM({S}) > 3500000", "having"),
]


def items():
    return [dict(id=i, question=q, sql=s, tag=t) for i, q, s, t in QUESTIONS]
