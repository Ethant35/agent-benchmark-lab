from support import *
import random
from itertools import groupby
def enc(t): return ''.join(f'{len(list(g))}{c}' for c, g in groupby(t))
rng = random.Random(5)
texts = ['', 'a', 'aaab', 'abc', 'zzzzzzzzzzzz', 'aAaA', '  x', 'éé!', 'a\nb']
texts += [''.join(rng.choice('ab c') * rng.randint(1, 13) for _ in range(rng.randint(1, 6))) for _ in range(30)]
equal(call_many('rle.py', 'encode', [[t] for t in texts]), [enc(t) for t in texts])
equal(call_many('rle.py', 'decode', [[enc(t)] for t in texts]), texts)
equal(call_many('rle.py', 'decode', [['12x'], ['1a10b']]), ['x' * 12, 'a' + 'b' * 10])
for bad in ('a1', '9'):
    raises('rle.py', 'encode', [bad], 'ValueError')
for bad in ('a', '3', '3a4', 'a3b'):
    raises('rle.py', 'decode', [bad], 'ValueError')
assert stdout(['python', 'rle.py', 'encode', 'aaab']).strip() == '3a1b'
assert stdout(['python', 'rle.py', 'decode', '2x3y']).strip() == 'xxyyy'

print('PASS: version 2.0 contract verified')
