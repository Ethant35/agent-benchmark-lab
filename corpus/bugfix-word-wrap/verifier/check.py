from support import *
import random
def oracle(text, width):
    lines, line = [], ''
    for word in text.split():
        if line and len(line) + 1 + len(word) <= width: line += ' ' + word
        elif line: lines.append(line); line = word
        else: line = word
    return lines + ([line] if line else [])
words = ['a', 'to', 'the', 'quick', 'brown', 'supercalifragilistic', 'é', 'xy']
rng = random.Random(3)
cases = [('', 5), ('   \n\t', 3), ('one', 1), ('hello world', 11), ('hello world', 10), ('a b c d', 3),
         ('verylongword tiny', 4)]
for _ in range(50):
    cases.append((rng.choice([' ', '  ', '\n']).join(rng.choice(words) for _ in range(rng.randint(1, 15))), rng.randint(1, 25)))
equal(call_many('wrap.py', 'wrap', [list(c) for c in cases]), [oracle(t, w) for t, w in cases])
for t, w in cases[:7]:
    assert stdout(['python', 'wrap.py', str(w)], input=t) == '\n'.join(oracle(t, w)) + '\n'

print('PASS: version 2.0 contract verified')
