from support import *
from urllib.parse import parse_qs
def oracle(q):
    if q.startswith('?'): q = q[1:]
    return parse_qs(q, keep_blank_values=True)
cases = ['', '?', 'a=1', '?a=1&b=2&a=3', 'x=hello+world', 'k=%E2%9C%93&k=', 'flag&flag=on', 'a=1&&b=2',
         'sp%20ace=caf%C3%A9', 'eq=a%3Db', 'plus=%2B', '?only', 'a=1=2']
equal(call_many('query.py', 'parse_query', [[c] for c in cases]), [oracle(c) for c in cases])
equal(load(stdout(['python', 'query.py', '?a=1&b=x+y&a=2'])), {'a': ['1', '2'], 'b': ['x y']})

print('PASS: version 2.0 contract verified')
