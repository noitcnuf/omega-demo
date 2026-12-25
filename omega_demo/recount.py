"""Every cited figure counted a second time, by another road: plain loops over the single records, no SQL beyond reading tables whole.

A query and its recount were written separately. When both make the same mistake they still agree, so this catches slips of the
query, not a wrong question."""
import datetime as dt
from collections import defaultdict

from .company import DATA_DATE

date = dt.date.fromisoformat
AUTUMN = {2025: (dt.date(2025, 9, 1), dt.date(2025, 11, 30)), 2026: (dt.date(2026, 9, 1), dt.date(2026, 11, 30))}


def ago(days):
    return DATA_DATE - dt.timedelta(days=days)


def load(db):
    data = {t: db.execute(f'SELECT * FROM {t}').fetchall() for t in
            ('customer', 'product', 'invoice', 'line', 'payment', 'purchase', 'stock')}
    lines = defaultdict(list)
    for _, invoice, product, boxes, price in data['line']:
        lines[invoice].append((product, boxes, price))
    return data, lines


def slipped(data, lines):
    paid = {invoice: date(day) for _, invoice, day, _ in data['payment']}
    old, new, shipped, overdue = (defaultdict(list) for _ in range(4))
    for number, customer, day, due in data['invoice']:
        day, due = date(day), date(due)
        total = sum(boxes * price for _, boxes, price in lines[number])
        if day > ago(90):
            shipped[customer].append(total)
        if due < DATA_DATE and number not in paid:
            overdue[customer].append(total)
        if due <= DATA_DATE:
            late = max(0, (paid.get(number, DATA_DATE) - due).days)
            if due > ago(90):
                new[customer].append(late)
            elif due > ago(455):
                old[customer].append(late)
    found = []
    for number, name in data['customer']:
        if len(old[number]) >= 3 and len(new[number]) >= 3:
            before, now = (sum(x) / len(x) for x in (old[number], new[number]))
            if now - before >= 15:
                found.append({'id': number, 'customer': name, 'before': round(before, 1), 'now': round(now, 1),
                              'shipped': sum(shipped[number]), 'overdue': sum(overdue[number])})
    return sorted(found, key=lambda r: -r['shipped'])


def latest_costs(data, since=None):
    newest = {}
    for number, product, day, _, cost in data['purchase']:
        if (since is None or date(day) > since) and (product not in newest or (day, number) > newest[product][:2]):
            newest[product] = (day, number, cost)
    return {product: cost for product, (_, _, cost) in newest.items()}


def unsold(data, lines):
    last = {}
    for number, _, day, _ in data['invoice']:
        for product, _, _ in lines[number]:
            last[product] = max(last.get(product, ''), day)
    costs, boxes = latest_costs(data), dict(data['stock'])
    return sorted(({'id': number, 'product': name, 'boxes': boxes[number], 'cost': costs[number], 'value': boxes[number] * costs[number],
                    'last_sale': last[number]} for number, name in data['product'] if date(last[number]) <= ago(180)),
                  key=lambda r: -r['value'])


def below_cost(data, lines):
    costs, names, sold = latest_costs(data, ago(90)), dict(data['product']), defaultdict(list)
    for number, _, day, _ in data['invoice']:
        if date(day) > ago(90):
            for product, boxes, price in lines[number]:
                if product in costs and price < costs[product]:
                    sold[product].append((boxes, price))
    found = []
    for product, sales in sold.items():
        boxes = sum(b for b, _ in sales)
        found.append({'id': product, 'product': names[product], 'sales': len(sales), 'boxes': boxes, 'cost': costs[product],
                      'price': float(int(sum(b * p for b, p in sales) / boxes + 0.5)), 'loss': sum(b * (costs[product] - p) for b, p in sales)})
    return sorted(found, key=lambda r: -r['loss'])


def _autumn_boxes(data, lines):
    boxes = {2025: defaultdict(int), 2026: defaultdict(int)}
    for number, customer, day, _ in data['invoice']:
        for year, (first, last) in AUTUMN.items():
            if first <= date(day) <= last:
                boxes[year][customer] += sum(b for _, b, _ in lines[number])
    return boxes


def autumn(data, lines):
    before, after = (sum(_autumn_boxes(data, lines)[year].values()) for year in (2025, 2026))
    return [{'id': 'all', 'last_year': before, 'this_year': after, 'drop_': before - after}]


def stopped(data, lines):
    last, boxes = {}, _autumn_boxes(data, lines)[2025]
    for _, customer, day, _ in data['invoice']:
        last[customer] = max(last.get(customer, ''), day)
    return sorted(({'id': n, 'customer': name, 'last_order': last[n], 'last_autumn': boxes[n]} for n, name in data['customer']
                   if last[n] < '2026-09-01' and boxes[n]), key=lambda r: -r['last_autumn'])


def _total(rows, column, count='items'):
    return [{'id': 'all', count: len(rows), column: sum(r[column] for r in rows)}]


def slipped_total(data, lines):
    rows = slipped(data, lines)
    return [{**_total(rows, 'shipped', 'customers')[0], 'overdue': sum(r['overdue'] for r in rows)}]


RECOUNTS = {'slipped': slipped, 'slipped_total': slipped_total, 'unsold': unsold, 'below_cost': below_cost, 'autumn': autumn,
            'stopped': stopped, 'unsold_total': lambda *a: _total(unsold(*a), 'value'),
            'below_cost_total': lambda *a: _total(below_cost(*a), 'loss'), 'stopped_total': lambda *a: _total(stopped(*a), 'last_autumn')}


def recount(db, name):
    return RECOUNTS[name](*load(db))
