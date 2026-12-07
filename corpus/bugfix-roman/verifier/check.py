from support import *
def oracle(n):
    out = ''
    for v, s in [(1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')]:
        while n >= v:
            out += s; n -= v
    return out
numbers = list(range(1, 4000))
equal(call_many('roman.py', 'to_roman', [[n] for n in numbers]), [oracle(n) for n in numbers])
for bad in (0, -1, 4000):
    raises('roman.py', 'to_roman', [bad], 'ValueError')
for n in (4, 1994, 3999):
    assert stdout(['python', 'roman.py', str(n)]).strip() == oracle(n)

print('PASS: version 2.0 contract verified')
