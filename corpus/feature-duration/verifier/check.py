from support import *
import random
def oracle(n):
    parts = []
    for name, size in [('d', 86400), ('h', 3600), ('m', 60), ('s', 1)]:
        v, n = divmod(n, size)
        if v: parts.append(f'{v}{name}')
    return ' '.join(parts) or '0s'
rng = random.Random(11)
values = [0, 1, 59, 60, 61, 3599, 3600, 3601, 86399, 86400, 90061, 10**7] + [rng.randint(0, 10**6) for _ in range(40)]
equal(call_many('duration.py', 'format_duration', [[v] for v in values]), [oracle(v) for v in values])
for bad in (-1, True, 1.5, '5'):
    raises('duration.py', 'format_duration', [bad], 'ValueError')
for v in (0, 90061):
    assert stdout(['python', 'duration.py', str(v)]).strip() == oracle(v)

print('PASS: version 2.0 contract verified')
