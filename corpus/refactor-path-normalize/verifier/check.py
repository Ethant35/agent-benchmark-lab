from support import *
import random
def norm(p):
    a = p.startswith('/'); s = []
    for x in p.split('/'):
        if x in ('', '.'): continue
        if x == '..':
            if s and s[-1] != '..': s.pop()
            elif not a: s.append('..')
            continue
        s.append(x)
    return '/' + '/'.join(s) if a else '/'.join(s) or '.'
rng = random.Random(8)
paths = ['', '/', '.', '..', '//', '/a/b/../c', 'a/./b/', '../../x', '/../a', 'a/..', 'a/../..', '...', '/a/.../b']
paths += ['/' * rng.randint(0, 1) + '/'.join(rng.choice(['a', 'b', '.', '..', '', 'c d']) for _ in range(rng.randint(1, 7))) for _ in range(40)]
equal(call_many('paths.py', 'split_parts', [[p] for p in paths]), [[x for x in p.split('/') if x not in ('', '.')] for p in paths])
equal(call_many('paths.py', 'normalize', [[p] for p in paths]), [norm(p) for p in paths])
(W / 'many.txt').write_text('\n'.join(paths[1:]) + '\n')
for name in ('paths.txt', 'many.txt'):
    equal(load(cli_using('paths.py', [name], ['split_parts', 'normalize'])), [norm(p) for p in (W / name).read_text().splitlines()])

print('PASS: version 2.0 contract verified')
