from support import *
import random, json
rng = random.Random(20261207)
cases = [([], 1), ([1], 1), ([1], 0), ([2, 2, 2, 2], 2), ([1, 2, 2, 2, 3], 2), ([-5, -5, 0, 9], -5), ([1, 3], 2), ([1, 3], 4)]
for _ in range(60):
    items = sorted(rng.randint(-6, 6) for _ in range(rng.randint(0, 30)))
    cases.append((items, rng.randint(-7, 7)))
expected = [items.index(t) if t in items else -1 for items, t in cases]
equal(call_many('search.py', 'find_first', [list(c) for c in cases]), expected)
for (items, t), e in list(zip(cases, expected))[:6]:
    assert stdout(['python', 'search.py'], input=json.dumps({'items': items, 'target': t})).strip() == str(e)

print('PASS: version 2.0 contract verified')
