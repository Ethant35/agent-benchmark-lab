from support import *
import json, re
P = re.compile(r'\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}')
def oracle(t, v): return P.sub(lambda m: str(v[m.group(1)]) if m.group(1) in v else m.group(0), t)
cases = [('Hello {{ name }}!', {'name': 'Ada'}), ('{{a}}{{ b }}{{  c  }}', {'a': 1, 'b': 'two', 'c': 0}),
         ('{{ missing }} stays', {}), ('{{x}}', {'x': '{{y}}', 'y': 'no'}), ('{{ 1bad }} {{ ok_2 }}', {'ok_2': 'yes'}),
         ('{{name}', {'name': 'n'}), ('{ {name}}', {'name': 'n'}), ('', {}), ('no placeholders', {'a': 1}),
         ('{{\tname\n}}', {'name': 'tab'}), ('{{{name}}}', {'name': 'N'})]
equal(call_many('template.py', 'render', [list(c) for c in cases]), [oracle(*c) for c in cases])
(W / 'v.json').write_text(json.dumps({'name': 'Ada', 'count': 3}))
assert stdout(['python', 'template.py', 'welcome.txt', 'v.json']) == oracle((W / 'welcome.txt').read_text(), {'name': 'Ada', 'count': 3})

print('PASS: version 2.0 contract verified')
