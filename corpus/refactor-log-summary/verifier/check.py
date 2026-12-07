from support import *
L = {'DEBUG', 'INFO', 'WARN', 'ERROR'}
def parse(line):
    p = line.strip().split(None, 2)
    if len(p) < 2 or p[1] not in L: return None
    return {'timestamp': p[0], 'level': p[1], 'message': p[2].strip() if len(p) == 3 else ''}
def summ(es):
    c, e = {}, []
    for x in es:
        c[x['level']] = c.get(x['level'], 0) + 1
        if x['level'] == 'ERROR': e.append(x['message'])
    return {'counts': c, 'errors': e}
lines = ['t INFO a', 't ERROR  spaced   msg  ', 't ERROR', 't Error x', 'INFO', '', '   ', 't DEBUG\tx\ty', 't WARN x', 't  INFO  y']
equal(call_many('logs.py', 'parse_line', [[l] for l in lines]), [parse(l) for l in lines])
texts = [(W / 'app.log').read_text(), '', 'x y z\n', '\n'.join(lines) + '\n']
for i, text in enumerate(texts):
    entries = [e for e in map(parse, text.splitlines()) if e]
    equal(call('logs.py', 'summarize', [entries]), summ(entries))
    (W / f'case-{i}.log').write_text(text)
    equal(sorted_json(cli_using('logs.py', [f'case-{i}.log'], (['parse_line'] if text.splitlines() else []) + ['summarize'])), summ(entries))

print('PASS: version 2.0 contract verified')
