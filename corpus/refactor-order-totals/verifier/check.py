from support import *
import json, random
from decimal import Decimal, ROUND_HALF_UP
def total(o):
    s = sum(i['qty'] * i['unit_cents'] for i in o['items'])
    return int((Decimal(s) * (100 - o['discount_percent']) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
rng = random.Random(21)
orders = read('orders.json') + [{'id': 'empty', 'discount_percent': 50, 'items': []},
          {'id': 'half', 'discount_percent': 50, 'items': [{'sku': 'x', 'qty': 1, 'unit_cents': 1}]},
          {'id': 'full', 'discount_percent': 100, 'items': [{'sku': 'x', 'qty': 7, 'unit_cents': 333}]}]
for n in range(25):
    orders.append({'id': f'r{n}', 'discount_percent': rng.randint(0, 100),
                   'items': [{'sku': 's', 'qty': rng.randint(0, 9), 'unit_cents': rng.randint(0, 9999)} for _ in range(rng.randint(0, 4))]})
items = [i for o in orders for i in o['items']]
equal(call_many('orders.py', 'line_total', [[i] for i in items]), [i['qty'] * i['unit_cents'] for i in items])
equal(call_many('orders.py', 'order_total', [[o] for o in orders]), [total(o) for o in orders])
for name, data in (('orders.json', None), ('all.json', orders), ('none.json', [])):
    if data is not None: (W / name).write_text(json.dumps(data))
    chosen = data if data is not None else read('orders.json')
    expected = {o['id']: total(o) for o in chosen}
    helpers = (['order_total'] if chosen else []) + (['line_total'] if any(o['items'] for o in chosen) else [])
    output = cli_using('orders.py', [name], helpers) if helpers else stdout(['python', 'orders.py', name])
    equal(sorted_json(output), expected)

print('PASS: version 2.0 contract verified')
