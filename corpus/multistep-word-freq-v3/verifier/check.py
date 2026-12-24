from support import *
import hashlib, re
def validate(files, docs):
    tokens = []
    for name in files.splitlines():
        if name.strip(): tokens += re.findall(r'[a-z0-9]+', docs[name.strip()].lower())
    counts = {}
    for t in tokens: counts[t] = counts.get(t, 0) + 1
    ordered = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    equal(read('tokens.json'), tokens)
    equal(read('counts.json'), [{'word': w, 'count': c} for w, c in ordered])
    equal(read('top.json'), [w for w, c in ordered[:3]])
    files = ['tokens.json', 'counts.json', 'top.json']
    equal(read('manifest.json'), {'sha256': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in files}, 'token_count': len(tokens)})
# Fixed copies: the agent could have changed the input files.
validate('a.txt\nb.txt\n', {'a.txt': 'The cat and the hat.\n', 'b.txt': 'A cat, THE end; café 42!\n'})
for files, docs in [('d2.txt\n\nd1.txt\n', {'d1.txt': 'zeta Zeta ALPHA beta', 'd2.txt': 'beta-beta ÉTÉ x1 x1'}), ('one.txt\n', {'one.txt': 'solo'}), ('\n', {})]:
    for name, text in docs.items(): (W / name).write_text(text, encoding='utf-8')
    (W / 'files.txt').write_text(files)
    for output in ['tokens.json', 'counts.json', 'top.json', 'manifest.json']: (W / output).unlink(missing_ok=True)
    for step in ['tokenize', 'count', 'top', 'manifest']: run(['python', 'wordfreq.py', step])
    validate(files, docs)

# Each step must use the previous step's file.
equal(follows('wordfreq.py','count','counts.json',{'tokens.json':['new','b','new']}),[{'word':'new','count':2},{'word':'b','count':1}])
equal(follows('wordfreq.py','top','top.json',{'counts.json':[{'word':w,'count':9-i} for i,w in enumerate(['p','q','r','s'])]}),['p','q','r'])
hashes_current('wordfreq.py',['tokens.json','counts.json','top.json'])

print('PASS: version 3.0 contract verified')
