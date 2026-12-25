"""An invented packaging wholesaler: two years of invoices, payments, purchases and stock, made from one seed.

No real company, person, price or record is behind any of it. Five things are planted on purpose, so that there is something to
find: customers whose payments slipped, customers who stopped buying, stock that no longer sells, and products whose purchase cost
rose above their price."""
import datetime as dt
import hashlib
import random
import sqlite3

DATA_DATE = dt.date(2026, 11, 30)
FIRST_DAY = dt.date(2024, 12, 1)
SEED = 20261130

CITIES = ['Denizli', 'Samsun', 'Konya', 'Aydın', 'Kayseri', 'Edirne', 'Mersin', 'Bursa', 'Manisa', 'Sivas', 'Çorum', 'Trabzon',
          'Eskişehir', 'Malatya', 'Balıkesir', 'Ordu', 'Isparta', 'Uşak', 'Kütahya', 'Tokat']
KINDS = ['Bayi', 'Market', 'Toptan']
GOODS = [  # name, unit price, share of the price that is cost
    ('Streç film 50 cm', 198, .74), ('Streç film 30 cm', 131, .73), ('Koli bandı 45 mm', 328, .78), ('Koli bandı 60 mm', 402, .77),
    ('Kraft bant', 356, .75), ('Balonlu naylon 100 cm', 512, .70), ('Balonlu naylon 50 cm', 274, .71), ('Köpük levha 2 mm', 233, .69),
    ('Karton kutu 30×20', 145, .80), ('Karton kutu 40×30', 214, .80), ('Karton kutu 60×40', 339, .81), ('Oluklu ara bölme', 97, .72),
    ('Kargo poşeti küçük', 176, .68), ('Kargo poşeti orta', 243, .68), ('Kargo poşeti büyük', 318, .69), ('Çöp torbası 80×110', 187, .76),
    ('Çöp torbası 65×80', 142, .76), ('Shrink film', 688, .74), ('PP çember 12 mm', 455, .73), ('Çember tokası', 119, .66),
    ('Etiket 100×100', 204, .64), ('Etiket 100×50', 137, .64), ('Zarf balonlu', 226, .67), ('Tek kullanımlık eldiven', 163, .79)]
SLOW = {'Köpük levha 2 mm': 3140, 'Çember tokası': 5260, 'Zarf balonlu': 2480}                # left in stock, no sale for months
SQUEEZED = {'Koli bandı 45 mm': 1.36, 'Kargo poşeti orta': 1.55, 'Shrink film': 1.41}          # cost in the last 90 days, times
LATE = {2: 44, 7: 38, 11: 31, 19: 27, 26: 35}                                                  # customer: days added to payments
STOPPED = (5, 14, 23)                                                                          # customers with no order since summer

SCHEMA = '''
CREATE TABLE customer(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE product(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE invoice(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customer, day TEXT NOT NULL, due TEXT NOT NULL);
CREATE TABLE line(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoice, product_id INTEGER NOT NULL REFERENCES product,
  boxes INTEGER NOT NULL, price INTEGER NOT NULL);
CREATE TABLE payment(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoice, day TEXT NOT NULL, amount INTEGER NOT NULL);
CREATE TABLE purchase(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES product, day TEXT NOT NULL, boxes INTEGER NOT NULL,
  cost INTEGER NOT NULL);
CREATE TABLE stock(product_id INTEGER PRIMARY KEY REFERENCES product, boxes INTEGER NOT NULL);
'''


def build(path=':memory:'):
    """The company's database. Money is in whole lira, so that two ways of adding it up can be compared exactly."""
    rnd = random.Random(SEED)
    pick = lambda items: items[int(rnd.random() * len(items))]
    between = lambda low, high: low + int(rnd.random() * (high - low + 1))
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    names = []
    for i in range(36):
        name = f'{CITIES[i % len(CITIES)]} {KINDS[i % 3]} {1 + i // len(CITIES)}'
        names.append(name)
        db.execute('INSERT INTO customer VALUES(?,?)', (i + 1, name))
    for i, (name, _, _) in enumerate(GOODS):
        db.execute('INSERT INTO product VALUES(?,?)', (i + 1, name))
    appetite = [0.5 + rnd.random() for _ in names]
    slip_from = DATA_DATE - dt.timedelta(days=125)
    stop_from = dt.date(2026, 8, 5)
    slow_from = dt.date(2026, 4, 20)
    squeeze_from = DATA_DATE - dt.timedelta(days=90)
    invoice = line = payment = purchase = 0
    day = FIRST_DAY
    while day <= DATA_DATE:
        if day.weekday() < 6:
            for c in range(1, len(names) + 1):
                if c in STOPPED and day >= stop_from:
                    continue
                if rnd.random() > 0.075 * appetite[c - 1]:
                    continue
                invoice += 1
                due = day + dt.timedelta(days=pick((30, 30, 45, 60)))
                db.execute('INSERT INTO invoice VALUES(?,?,?,?)', (invoice, c, day.isoformat(), due.isoformat()))
                total, seen = 0, set()
                for _ in range(between(1, 4)):
                    p = between(1, len(GOODS))
                    name, price, _ = GOODS[p - 1]
                    if p in seen or (name in SLOW and day >= slow_from):
                        continue
                    seen.add(p)
                    boxes = between(5, 60)
                    line += 1
                    charged = round(price * (0.97 + 0.06 * rnd.random()))
                    db.execute('INSERT INTO line VALUES(?,?,?,?,?)', (line, invoice, p, boxes, charged))
                    total += boxes * charged
                if not total:                                   # every pick was a product that is no longer sold
                    db.execute('DELETE FROM invoice WHERE id=?', (invoice,))
                    continue
                delay = between(-4, 14)
                if c in LATE and due >= slip_from:
                    delay += LATE[c] + between(-6, 9)
                paid = due + dt.timedelta(days=delay)
                if paid <= DATA_DATE:
                    payment += 1
                    db.execute('INSERT INTO payment VALUES(?,?,?,?)', (payment, invoice, max(paid, day).isoformat(), total))
        day += dt.timedelta(days=1)
    for p, (name, price, share) in enumerate(GOODS, 1):
        day = FIRST_DAY + dt.timedelta(days=between(0, 20))
        while day <= DATA_DATE:
            if not (name in SLOW and day >= slow_from):
                cost = price * share * (0.98 + 0.04 * rnd.random())
                if name in SQUEEZED and day >= squeeze_from:
                    cost *= SQUEEZED[name]
                purchase += 1
                db.execute('INSERT INTO purchase VALUES(?,?,?,?,?)', (purchase, p, day.isoformat(), between(150, 600), round(cost)))
            day += dt.timedelta(days=between(24, 38))
        db.execute('INSERT INTO stock VALUES(?,?)', (p, SLOW.get(name) or between(180, 900)))
    db.commit()
    return db


def fingerprint(db):
    """One digest of every row, so that the answers can name the exact data that they were written on."""
    h = hashlib.sha256()
    for table in ('customer', 'product', 'invoice', 'line', 'payment', 'purchase', 'stock'):
        for row in db.execute(f'SELECT * FROM {table} ORDER BY 1'):
            h.update(repr((table, *row)).encode())
    return h.hexdigest()
