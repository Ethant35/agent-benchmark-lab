from support import *
import csv, json, random
def oracle(line):
    return [''] if line == '' else next(csv.reader([line]))
cases = ['a,b,c', '"a,b",c', '"he said ""hi""",x', ',,', '"",x', 'single', '', ' spaced , out ',
         '"multi,,comma"', 'x,"y ""z"""', '"",""', 'end,']
rng = random.Random(7)
pieces = ['a', 'b c', ' ', 'q"', ',', 'é']
for _ in range(40):
    row = []
    for _ in range(rng.randint(1, 5)):
        value = ''.join(rng.choice(pieces) for _ in range(rng.randint(0, 3)))
        row.append('"' + value.replace('"', '""') + '"' if (',' in value or '"' in value or rng.random() < .3) else value)
    cases.append(','.join(row))
equal(call_many('csvline.py', 'parse_line', [[c] for c in cases]), [oracle(c) for c in cases])
for c in cases[:5]:
    equal(load(stdout(['python', 'csvline.py'], input=c + '\n')), oracle(c))

print('PASS: version 2.0 contract verified')
