from support import *
import json, copy
def oracle(x, y):
    r = dict(x)
    for k, v in y.items():
        r[k] = oracle(r[k], v) if isinstance(r.get(k), dict) and isinstance(v, dict) else v
    return r
pairs = [(read('base.json'), read('prod.json')), ({}, {}), ({'a': {'b': {'c': 1, 'd': 2}}}, {'a': {'b': {'c': 3}, 'e': 4}}),
         ({'a': {'x': 1}}, {'a': 5}), ({'a': 5}, {'a': {'x': 1}}), ({'l': [1, 2]}, {'l': [3]}), ({'z': None}, {'y': True})]
for i, (a, b) in enumerate(pairs):
    equal(call('merge.py', 'merge', [a, b]), oracle(a, b))
    (W / f'a{i}.json').write_text(json.dumps(a)); (W / f'b{i}.json').write_text(json.dumps(b))
    equal(call('merge.py', 'load', [f'a{i}.json']), a)
    equal(sorted_json(cli_using('merge.py', [f'a{i}.json', f'b{i}.json'], ['load', 'merge'])), oracle(a, b))
code = "import json,runpy\nm=runpy.run_path('merge.py')['merge']\na={'k':{'x':1},'n':{'y':{'z':1}}}; b={'k':{'w':2},'n':{'y':{'q':3}}}\nm(a,b)\nprint(json.dumps([a,b]))"
equal(load(stdout(['python', '-c', code])), [{'k': {'x': 1}, 'n': {'y': {'z': 1}}}, {'k': {'w': 2}, 'n': {'y': {'q': 3}}}])

print('PASS: version 2.0 contract verified')
