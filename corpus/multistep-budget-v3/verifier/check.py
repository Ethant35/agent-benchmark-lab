from support import *
import csv, io, hashlib, json
from decimal import Decimal
def validate(text, budget):
    rows = [{'category': r['category'].strip().lower(), 'cents': int(Decimal(r['amount'].strip()) * 100)} for r in csv.DictReader(io.StringIO(text))]
    totals = {}
    for r in rows: totals[r['category']] = totals.get(r['category'], 0) + r['cents']
    limits = {k: int(Decimal(v) * 100) for k, v in budget.items()}
    equal(read('expenses.json'), rows)
    equal(read('categories.json'), [{'category': c, 'cents': n} for c, n in sorted(totals.items())])
    equal(read('over.json'), [{'category': c, 'over_cents': n - limits.get(c, 0)} for c, n in sorted(totals.items()) if n > limits.get(c, 0)])
    files = ['expenses.json', 'categories.json', 'over.json']
    equal(read('manifest.json'), {'sha256': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in files}, 'expense_count': len(rows)})
# Fixed copies: the agent could have changed the input files.
validate('date,category,amount\n2026-11-01,Food,12.50\n2026-11-02, travel ,40\n2026-11-03,food,8.75\n2026-11-04,Gifts,5.05\n', {'food': '20.00', 'travel': '50'})
for text, budget in [('date,category,amount\nd,Rent,-5.10\nd,rent,10.00\nd,a,0.01\nd,b,3\n', {'rent': '4.90', 'b': '3.00'}), ('date,category,amount\n', {}), ('date,category,amount\nd,x,1.00\n', {})]:
    (W / 'expenses.csv').write_text(text); (W / 'budget.json').write_text(json.dumps(budget))
    for output in ['expenses.json', 'categories.json', 'over.json', 'manifest.json']: (W / output).unlink(missing_ok=True)
    for step in ['parse', 'summarize', 'check', 'manifest']: run(['python', 'budget.py', step])
    validate(text, budget)

# Each step must use the previous step's file.
equal(follows('budget.py','summarize','categories.json',{'expenses.json':[{'category':'z','cents':3},{'category':'k','cents':9},{'category':'z','cents':4}]}),[{'category':'k','cents':9},{'category':'z','cents':7}])
equal(follows('budget.py','check','over.json',{'categories.json':[{'category':'m','cents':250},{'category':'n','cents':50}],'budget.json':{'m':'2.00','n':'0.50'}}),[{'category':'m','over_cents':50}])
hashes_current('budget.py',['expenses.json','categories.json','over.json'])

print('PASS: version 3.0 contract verified')
