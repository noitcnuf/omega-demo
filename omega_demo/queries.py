"""The queries that the answers cite. Each has a second query that lists the records behind one row of it.

`rows` are read by the answers; `behind` returns the single records of one row (:key is that row's first column), and `adds_up`
names the column of `rows` that the last column of `behind` must sum to, exactly."""
import datetime as dt
import sqlite3
from typing import NamedTuple

from .company import DATA_DATE

DAY = {'end': DATA_DATE.isoformat(), 'd90': (DATA_DATE - dt.timedelta(days=90)).isoformat(),
       'd180': (DATA_DATE - dt.timedelta(days=180)).isoformat(), 'd455': (DATA_DATE - dt.timedelta(days=455)).isoformat()}


class Query(NamedTuple):
    rows: str
    behind: str
    adds_up: str


# How many days late an invoice was paid, or is by the data date when it is still open. An invoice paid early counts as on time.
DELAY = '''delay AS (
  SELECT i.id, i.customer_id, i.day, i.due, p.day AS paid,
         max(0, julianday(coalesce(p.day, :end)) - julianday(i.due)) AS late
  FROM invoice i LEFT JOIN payment p ON p.invoice_id = i.id WHERE i.due <= :end)'''

SLIPPED = f'''WITH {DELAY},
split AS (SELECT customer_id,
    avg(CASE WHEN due <= :d90 AND due > :d455 THEN late END) AS before, sum(due <= :d90 AND due > :d455) AS n_before,
    avg(CASE WHEN due > :d90 THEN late END) AS now, sum(due > :d90) AS n_now
  FROM delay GROUP BY customer_id),
sent AS (SELECT i.customer_id, sum(l.boxes * l.price) AS shipped
  FROM invoice i JOIN line l ON l.invoice_id = i.id WHERE i.day > :d90 GROUP BY i.customer_id),
owed AS (SELECT i.customer_id, sum(l.boxes * l.price) AS overdue
  FROM invoice i JOIN line l ON l.invoice_id = i.id LEFT JOIN payment p ON p.invoice_id = i.id
  WHERE p.id IS NULL AND i.due < :end GROUP BY i.customer_id)
SELECT c.id AS id, c.name AS customer, round(s.before, 1) AS before, round(s.now, 1) AS now,
       coalesce(sent.shipped, 0) AS shipped, coalesce(owed.overdue, 0) AS overdue
FROM split s JOIN customer c ON c.id = s.customer_id LEFT JOIN sent ON sent.customer_id = c.id LEFT JOIN owed ON owed.customer_id = c.id
WHERE s.n_before >= 3 AND s.n_now >= 3 AND s.now - s.before >= 15'''

QUERIES = {
    'slipped': Query(
        SLIPPED + ' ORDER BY shipped DESC',
        '''SELECT 'invoice ' || i.id AS record, i.day AS day, i.due AS due, sum(l.boxes * l.price) AS amount
           FROM invoice i JOIN line l ON l.invoice_id = i.id WHERE i.customer_id = :key AND i.day > :d90 GROUP BY i.id ORDER BY i.day''',
        'shipped'),
    'slipped_total': Query(
        f'''SELECT 'all' AS id, count(*) AS customers, sum(shipped) AS shipped, sum(overdue) AS overdue FROM ({SLIPPED})''',
        f'''SELECT customer AS record, before, now, shipped AS amount FROM ({SLIPPED}) WHERE :key = 'all' ORDER BY shipped DESC''',
        'shipped'),
    'unsold': Query(
        '''SELECT p.id AS id, p.name AS product, s.boxes AS boxes,
             (SELECT cost FROM purchase u WHERE u.product_id = p.id ORDER BY day DESC, u.id DESC LIMIT 1) AS cost,
             s.boxes * (SELECT cost FROM purchase u WHERE u.product_id = p.id ORDER BY day DESC, u.id DESC LIMIT 1) AS value,
             (SELECT max(i.day) FROM invoice i JOIN line l ON l.invoice_id = i.id WHERE l.product_id = p.id) AS last_sale
           FROM product p JOIN stock s ON s.product_id = p.id
           WHERE NOT EXISTS (SELECT 1 FROM invoice i JOIN line l ON l.invoice_id = i.id WHERE l.product_id = p.id AND i.day > :d180)
           ORDER BY value DESC''',
        '''SELECT 'stock count' AS record, p.name AS product, s.boxes AS boxes, s.boxes * (SELECT cost FROM purchase u
             WHERE u.product_id = p.id ORDER BY day DESC, u.id DESC LIMIT 1) AS amount
           FROM product p JOIN stock s ON s.product_id = p.id WHERE p.id = :key''',
        'value'),
    'unsold_total': Query('', '', 'value'),
    'below_cost': Query(
        '''WITH latest AS (SELECT product_id, cost FROM (SELECT product_id, cost, row_number() OVER
             (PARTITION BY product_id ORDER BY day DESC, id DESC) AS n FROM purchase WHERE day > :d90) WHERE n = 1)
           SELECT p.id AS id, p.name AS product, count(*) AS sales, sum(l.boxes) AS boxes, la.cost AS cost,
             round(1.0 * sum(l.boxes * l.price) / sum(l.boxes)) AS price, sum(l.boxes * (la.cost - l.price)) AS loss
           FROM line l JOIN invoice i ON i.id = l.invoice_id JOIN product p ON p.id = l.product_id JOIN latest la ON la.product_id = p.id
           WHERE i.day > :d90 AND l.price < la.cost GROUP BY p.id ORDER BY loss DESC''',
        '''WITH latest AS (SELECT cost FROM purchase WHERE product_id = :key AND day > :d90 ORDER BY day DESC, id DESC LIMIT 1)
           SELECT 'invoice ' || i.id AS record, i.day AS day, l.boxes AS boxes, l.price AS price, (SELECT cost FROM latest) AS cost,
             l.boxes * ((SELECT cost FROM latest) - l.price) AS amount
           FROM line l JOIN invoice i ON i.id = l.invoice_id
           WHERE l.product_id = :key AND i.day > :d90 AND l.price < (SELECT cost FROM latest) ORDER BY i.day''',
        'loss'),
    'below_cost_total': Query('', '', 'loss'),
    'autumn': Query(
        '''SELECT 'all' AS id, sum(CASE WHEN i.day BETWEEN '2025-09-01' AND '2025-11-30' THEN l.boxes ELSE 0 END) AS last_year,
             sum(CASE WHEN i.day BETWEEN '2026-09-01' AND '2026-11-30' THEN l.boxes ELSE 0 END) AS this_year,
             sum(CASE WHEN i.day BETWEEN '2025-09-01' AND '2025-11-30' THEN l.boxes ELSE 0 END)
               - sum(CASE WHEN i.day BETWEEN '2026-09-01' AND '2026-11-30' THEN l.boxes ELSE 0 END) AS drop_
           FROM invoice i JOIN line l ON l.invoice_id = i.id''',
        '''SELECT c.name AS record, sum(CASE WHEN i.day < '2026-01-01' THEN l.boxes ELSE 0 END) AS last_year,
             sum(CASE WHEN i.day >= '2026-01-01' THEN l.boxes ELSE 0 END) AS this_year,
             sum(CASE WHEN i.day < '2026-01-01' THEN l.boxes ELSE -l.boxes END) AS amount
           FROM invoice i JOIN line l ON l.invoice_id = i.id JOIN customer c ON c.id = i.customer_id
           WHERE :key = 'all' AND (i.day BETWEEN '2025-09-01' AND '2025-11-30' OR i.day BETWEEN '2026-09-01' AND '2026-11-30')
           GROUP BY c.id ORDER BY amount DESC''',
        'drop_'),
    'stopped': Query(
        '''SELECT c.id AS id, c.name AS customer, max(i.day) AS last_order,
             sum(CASE WHEN i.day BETWEEN '2025-09-01' AND '2025-11-30' THEN l.boxes ELSE 0 END) AS last_autumn
           FROM customer c JOIN invoice i ON i.customer_id = c.id JOIN line l ON l.invoice_id = i.id
           GROUP BY c.id HAVING max(i.day) < '2026-09-01' AND last_autumn > 0 ORDER BY last_autumn DESC''',
        '''SELECT 'invoice ' || i.id AS record, i.day AS day, sum(l.boxes) AS amount FROM invoice i JOIN line l ON l.invoice_id = i.id
           WHERE i.customer_id = :key AND i.day BETWEEN '2025-09-01' AND '2025-11-30' GROUP BY i.id ORDER BY i.day''',
        'last_autumn'),
    'stopped_total': Query('', '', 'last_autumn'),
}


def _total(name, extra=''):
    inner, column = QUERIES[name].rows, QUERIES[name].adds_up
    label = 'product' if 'AS product' in inner else 'customer'
    return Query(f"SELECT 'all' AS id, count(*) AS items, sum({column}) AS {column}{extra} FROM ({inner})",
                 f"SELECT {label} AS record, {column} AS amount FROM ({inner}) WHERE :key = 'all' ORDER BY amount DESC", column)


for _name in ('unsold', 'below_cost', 'stopped'):
    QUERIES[_name + '_total'] = _total(_name)


def _only_reads(action, arg1, arg2, database, trigger):
    allowed = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY


def read(db, sql, **values):
    """Run one statement that can only read: SQLite itself refuses anything else, whatever the text says."""
    db.set_authorizer(_only_reads)
    try:
        cursor = db.execute(sql, {**DAY, **values})
        names = [d[0] for d in cursor.description]
        return [dict(zip(names, row)) for row in cursor]
    finally:
        db.set_authorizer(lambda *_: sqlite3.SQLITE_OK)     # Python 3.10 has no way to take an authorizer off


def run(db, name):
    return read(db, QUERIES[name].rows)


def behind(db, name, key):
    return read(db, QUERIES[name].behind, key=key)
