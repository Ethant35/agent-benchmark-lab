from support import *
def grade(s): return 'A' if s >= 90 else 'B' if s >= 80 else 'C' if s >= 70 else 'D' if s >= 60 else 'F'
def parse(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            n, s = line.rsplit(',', 1); out.append({'name': n.strip(), 'score': int(s)})
    return out
texts = [(W / 'scores.txt').read_text(), '', '# only\n\n', 'Zoe,100\nAl, -3\n  Mo ,  59  \nZoe,0\n', 'a,b,70\n']
for i, text in enumerate(texts):
    rows = parse(text)
    equal(call('grades.py', 'parse_scores', [text]), rows)
    (W / f'case-{i}.txt').write_text(text)
    equal(sorted_json(cli_using('grades.py', [f'case-{i}.txt'], ['parse_scores'] + (['letter'] if rows else []))), {r['name']: grade(r['score']) for r in rows})
scores = list(range(-5, 106))
equal(call_many('grades.py', 'letter', [[s] for s in scores]), [grade(s) for s in scores])

print('PASS: version 2.0 contract verified')
