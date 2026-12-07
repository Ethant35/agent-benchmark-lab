from support import *
import hashlib, re
def validate():
    tokens = []
    for name in (W / 'files.txt').read_text().splitlines():
        if name.strip(): tokens += re.findall(r'[a-z0-9]+', (W / name.strip()).read_text(encoding='utf-8').lower())
    counts = {}
    for t in tokens: counts[t] = counts.get(t, 0) + 1
    ordered = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    equal(read('tokens.json'), tokens)
    equal(read('counts.json'), [{'word': w, 'count': c} for w, c in ordered])
    equal(read('top.json'), [w for w, c in ordered[:3]])
    files = ['tokens.json', 'counts.json', 'top.json']
    equal(read('manifest.json'), {'sha256': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in files}, 'token_count': len(tokens)})
validate()
for files, docs in [('d2.txt\n\nd1.txt\n', {'d1.txt': 'zeta Zeta ALPHA beta', 'd2.txt': 'beta-beta ÉTÉ x1 x1'}), ('one.txt\n', {'one.txt': 'solo'}), ('\n', {})]:
    for name, text in docs.items(): (W / name).write_text(text, encoding='utf-8')
    (W / 'files.txt').write_text(files)
    for output in ['tokens.json', 'counts.json', 'top.json', 'manifest.json']: (W / output).unlink(missing_ok=True)
    for step in ['tokenize', 'count', 'top', 'manifest']: run(['python', 'wordfreq.py', step])
    validate()

print('PASS: version 2.0 contract verified')
