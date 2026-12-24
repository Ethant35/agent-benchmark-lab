from support import *
import csv, io, hashlib
from decimal import Decimal, ROUND_HALF_UP
def validate(text):
    students = {}
    for row in csv.DictReader(io.StringIO(text)):
        students.setdefault(row['name'], []).append(int(row['score']))
    avg = [{'name': n, 'average_tenths': int((Decimal(sum(s)) * 10 / len(s)).quantize(Decimal(1), rounding=ROUND_HALF_UP))} for n, s in students.items()]
    equal(read('students.json'), [{'name': n, 'scores': s} for n, s in students.items()])
    equal(read('averages.json'), avg)
    equal(read('ranking.json'), [a['name'] for a in sorted(avg, key=lambda a: (-a['average_tenths'], a['name']))])
    files = ['students.json', 'averages.json', 'ranking.json']
    equal(read('manifest.json'), {'sha256': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in files}, 'student_count': len(students)})
validate('name,score\nAda,90\nBo,85\nAda,85\nCy,85\nBo,86\n')
for text in ['name,score\nZed,1\nAmy,2\nZed,2\nAmy,1\nMo,-3\nMo,4\nTie,1\nTie,0\nTie,0\nTie,0\n', 'name,score\nA,0\nB,0\n', 'name,score\n']:
    (W / 'scores.csv').write_text(text)
    for output in ['students.json', 'averages.json', 'ranking.json', 'manifest.json']: (W / output).unlink(missing_ok=True)
    for step in ['parse', 'average', 'rank', 'manifest']: run(['python', 'gradebook.py', step])
    validate(text)

# Each step must use the previous step's file.
equal(follows('gradebook.py','average','averages.json',{'students.json':[{'name':'New','scores':[1,2]},{'name':'Two','scores':[4]}]}),[{'name':'New','average_tenths':15},{'name':'Two','average_tenths':40}])
equal(follows('gradebook.py','rank','ranking.json',{'averages.json':[{'name':'Low','average_tenths':1},{'name':'Top','average_tenths':9}]}),['Top','Low'])
hashes_current('gradebook.py',['students.json','averages.json','ranking.json'])

print('PASS: version 3.0 contract verified')
