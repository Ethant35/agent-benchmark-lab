from support import *
import json, random
def oracle(items, below, category=None):
    chosen = [i for i in items if i['quantity'] < below and (category is None or i['category'] == category)]
    return [{'sku': i['sku'], 'quantity': i['quantity']} for i in sorted(chosen, key=lambda i: (i['quantity'], i['sku']))]
rng = random.Random(9)
datasets = [read('inventory.json'), []]
for _ in range(12):
    datasets.append([{'sku': f'S-{rng.randint(1, 40)}-{n}', 'name': 'x', 'category': rng.choice(['a', 'b', 'A']),
                      'quantity': rng.randint(-2, 8), 'extra': n} for n in range(rng.randint(0, 12))])
calls = []
for d in datasets:
    for below in (0, 3, 5):
        for cat in (None, 'a', 'hardware'):
            calls.append([d, below, cat])
equal(call_many('report.py', 'low_stock', calls), [oracle(*c) for c in calls])
for i, d in enumerate(datasets[:4]):
    (W / f'data-{i}.json').write_text(json.dumps(d))
    equal(load(stdout(['python', 'report.py', f'data-{i}.json', '--below', '4'])), oracle(d, 4))
    equal(load(stdout(['python', 'report.py', f'data-{i}.json', '--below', '13', '--category', 'hardware'])), oracle(d, 13, 'hardware'))

print('PASS: version 2.0 contract verified')
