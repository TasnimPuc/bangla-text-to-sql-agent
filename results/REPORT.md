# Results — Bangla Text-to-SQL agent (LangGraph + SQLite)

Database: demo super-shop chain (80,748 orders, 242,495 order lines,
2024-01-01 → 2026-11-28), "today" = 2026-11-29. Benchmark: 49 hand-written Bangla
questions (incl. Banglish and Bangla numerals) with gold SQL. Training: 6,000 synthetic template pairs
(benchmark questions excluded).

Systems: `small` = Qwen/Qwen2.5-Coder-1.5B-Instruct; `small+lora` = Qwen/Qwen2.5-Coder-1.5B-Instruct + LoRA (ours); `big` = Qwen/Qwen2.5-Coder-7B-Instruct (4-bit).

| system | questions | valid_sql_first | exec_acc_first | exec_acc_final | exec_acc_strict | repairs_used | sec_per_q | answer_faithful | answer_checked |
|---|---|---|---|---|---|---|---|---|---|
| small | 49 | 0.510 | 0.204 | 0.224 | 0.163 | 0.490 | 3.150 | 0.889 | 9 |
| small+lora | 49 | 0.939 | 0.633 | 0.633 | 0.633 | 0.061 | 3.000 | 0.706 | 17 |
| big | 49 | 0.980 | 0.735 | 0.735 | 0.510 | 0.020 | 4.190 | 0.571 | 28 |

`exec_acc_first` = first SQL already returns the gold result; `exec_acc_final` = after the agent's check/repair
loop (max 2 repairs); `strict` = no extra columns allowed; `answer_faithful` = the Bangla answer
contains the result numbers (questions with ≤ 3 numeric values).

![accuracy](figures/accuracy.png)

Accuracy after repair by question type:

| tag | big | small | small+lora |
|---|---|---|---|
| aggregate | 0.250 | 0.000 | 0.250 |
| banglish | 1.000 | 0.000 | 1.000 |
| compare | 1.000 | 0.000 | 0.000 |
| date | 0.600 | 0.300 | 0.900 |
| groupby | 1.000 | 0.167 | 0.333 |
| having | 0.000 | 0.000 | 0.000 |
| join | 0.833 | 0.167 | 0.750 |
| simple | 0.818 | 0.364 | 0.636 |
| topk | 0.667 | 0.333 | 0.667 |

## LangGraph demo (free-form questions)
| question | sql | repairs | answer | rows | seconds |
|---|---|---|---|---|---|
| গত মাসে সবচেয়ে বেশি বিক্রি কোনটা? | SELECT p.name_bn FROM order_items oi JOIN orders o ON o.order_id = oi.order_id JOIN products p ON p.product_id = oi.product_id WHERE o.order_date BETWEEN '2026-10-01' AND '2026-10-31' GROUP BY p.product_id ORDER BY SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)) DESC LIMIT 1 | 0 | মিনিকেট চাল ৫ কেজি | [('মিনিকেট চাল ৫ কেজি',)] | 9.200 |
| চট্টগ্রামে এ বছর কোন পেমেন্ট পদ্ধতি সবচেয়ে বেশি ব্যবহার হয়েছে? | SELECT o.payment_method FROM orders o WHERE o.order_date BETWEEN '2026-01-01' AND '2026-11-28' AND o.branch_id IN (SELECT branch_id FROM branches WHERE district = 'চট্টগ্রাম') GROUP BY o.payment_method ORDER BY SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)) DESC LIMIT 1 | 2 | দুঃখিত, প্রশ্নটির জন্য সঠিক কোয়েরি বানাতে পারিনি (OperationalError: no such column: oi.quantity)। | [] | 23.400 |
| ২০২৫ সালে দুগ্ধজাত পণ্যের বিক্রি কোন মাসে সবচেয়ে কম ছিল? | SELECT strftime('%Y-%m', o.order_date) m FROM order_items oi JOIN orders o ON o.order_id = oi.order_id JOIN products p ON p.product_id = oi.product_id WHERE p.category = 'দুগ্ধজাত' AND o.order_date BETWEEN '2025-01-01' AND '2025-12-31' GROUP BY m ORDER BY SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100.0)) ASC LIMIT 1 | 0 | 2025-09 | [('2025-09',)] | 10.000 |

## Examples (big)
| question | final_sql | answer |
|---|---|---|
| মোট কয়টি পণ্য আছে? | SELECT COUNT(*) FROM products | মোট 28টি পণ্য আছে। |
| কোন কোন জেলায় আমাদের শাখা আছে? | SELECT DISTINCT district FROM branches | আমাদের শাখা ঢাকা, চট্টগ্রাম, সিলেট, রাজশাহী, খুলনা এবং বরিশাল জেলায় আছে। |
| সবচেয়ে দামি পণ্যের নাম কী? | SELECT name_bn FROM products ORDER BY unit_price DESC LIMIT 1 | সবচেয়ে দামি পণ্যের নাম "নাজিরশাইল চাল"। |
| 'পানীয়' ক্যাটাগরিতে কয়টি পণ্য আছে? | SELECT COUNT(*) FROM products WHERE category = 'পানীয়' | পানীয় ক্যাটাগরিতে ৪টি পণ্য আছে। |
| ঢাকায় আমাদের কয়টি শাখা আছে? | SELECT COUNT(*) FROM branches WHERE district = 'ঢাকা' | ঢাকায় ৩টি শাখা আছে। |
| মোট গ্রাহক কতজন? | SELECT COUNT(customer_id) AS total_customers FROM customers | মোট গ্রাহক 4000জন। |

## Remaining errors (big)
| id | tag | question | final_sql | error |
|---|---|---|---|---|
| q09 | simple | সয়াবিন তেলের দাম কত? | SELECT unit_price FROM products WHERE name_bn = 'সৌয়াবিন তেল' | – |
| q10 | topk | সবচেয়ে সস্তা ৩টি পণ্যের নাম ও দাম দেখাও। | SELECT p.name_bn AS পণ্য_নাম, p.unit_price AS দাম FROM products p ORDER BY p.unit_price DESC LIMIT 3 | – |
| q19 | date | গত ৭ দিনে মোট কয়টি অর্ডার হয়েছে? | SELECT COUNT(order_id) AS total_orders FROM orders WHERE order_date BETWEEN '2026-11-23' AND '2026-11-29' | – |
| q21 | date | ২০২৬ সালে শুক্রবারে মোট কয়টি অর্ডার হয়েছে? | SELECT COUNT(*) FROM orders WHERE order_date = '2026-11-25' | – |
| q22 | date | গত মাসে প্রতিদিন গড়ে কয়টি অর্ডার হয়েছে? | SELECT      DATE(order_date) AS order_date,     COUNT(order_id) AS total_orders FROM      orders WHERE      order_date BETWEEN '2026-10-01' AND '2026-10-31' GROUP BY      DATE(order_date) ORDER BY      order_date | – |
| q23 | join | মিরপুর শাখায় ২০২৬ সালে মোট কয়টি অর্ডার হয়েছে? | SELECT COUNT(*)  FROM orders  WHERE branch_id IN (SELECT branch_id FROM branches WHERE name = 'মিরপুর')  AND order_date BETWEEN '2026-01-01' AND '2026-12-31' | – |
| q25 | aggregate | প্রতি অর্ডারে গড়ে কয়টি আইটেম লাইন থাকে? | SELECT AVG(quantity) AS average_items_per_order FROM order_items | – |
| q34 | aggregate | গড় অর্ডার মূল্য কত টাকা? | SELECT AVG(T1.order_total) AS average_order_value FROM (     SELECT SUM(order_items.quantity * order_items.unit_price * (1 - order_items.discount_pct / 100)) AS order_total     FROM orders     JOIN order_items ON orders.order_id = order_items.order_id ) AS T1 | – |
| q36 | date | ২০২৫ সালে সেমাই কোন মাসে সবচেয়ে বেশি বিক্রি হয়েছে? (YYYY-MM) | SELECT      strftime('%Y-%m', o.order_date) AS month,     SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct / 100)) AS total_sales FROM      orders o JOIN      order_items oi ON o.order_id = oi.order_id WHERE      o.order_date BETWEEN '2025-01-01' AND '2025-12-31' GROUP BY      month ORDER BY      total_sales DESC LIMIT 1 | – |
| q38 | simple | ১০% ছাড়ে কয়টি লাইন আইটেম বিক্রি হয়েছে? | SELECT COUNT(*) FROM order_items WHERE discount_pct > 10 | – |
| q44 | aggregate | ২০২৬ সালে কার্ডে পেমেন্ট করা অর্ডারের গড় মূল্য কত? | SELECT AVG(total_amount) AS average_card_payment FROM (     SELECT SUM(T3.quantity * T3.unit_price * (1 - T3.discount_pct / 100)) AS total_amount     FROM orders AS T1     JOIN order_items AS T3 ON T1.order_id = T3.order_id     WHERE T1.payment_method = 'কার্ড' AND T1.order_date BETWEEN '2026-01-01' AND '2026-12-31' ) AS subquery | – |
| q47 | join | চা পাতা মোট কত প্যাকেট বিক্রি হয়েছে? | SELECT SUM(order_items.quantity) AS total_packets_sold FROM order_items JOIN orders ON order_items.order_id = orders.order_id JOIN products ON order_items.product_id = products.product_id WHERE products.name_bn = 'চা পাতা' | – |
| q49 | having | ২০২৫ সালে যেসব শাখার বিক্রি ৩৫ লক্ষ টাকার বেশি, সেগুলোর নাম দাও। | SELECT b.name  FROM branches b JOIN orders o ON b.branch_id = o.branch_id JOIN (     SELECT order_id, SUM(quantity * unit_price * (1 - discount_pct / 100)) AS total_sales     FROM order_items     GROUP BY order_id ) oi ON o.order_id = oi.order_id WHERE o.order_date BETWEEN '2025-01-01' AND '2025-12-31' GROUP BY b.branch_id HAVING SUM(oi.total_sales) > 350000 | – |

---
Runtime 3.7 min. The database is synthetic; results on a real schema need a schema description and
some domain questions of its own.
