from support import *
import csv, io, hashlib
def validate(stock_text, moves_text):
    stock = [{'sku': r['sku'], 'quantity': int(r['quantity'])} for r in csv.DictReader(io.StringIO(stock_text))]
    moves = list(csv.DictReader(io.StringIO(moves_text)))
    state = {r['sku']: r['quantity'] for r in stock}
    for m in moves: state[m['sku']] = state.get(m['sku'], 0) + int(m['delta'])
    equal(read('stock.json'), stock)
    equal(read('updated.json'), [{'sku': s, 'quantity': q} for s, q in state.items()])
    equal(read('low.json'), sorted(s for s, q in state.items() if q < 5))
    files = ['stock.json', 'updated.json', 'low.json']
    equal(read('manifest.json'), {'sha256': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in files}, 'move_count': len(moves)})
validate('sku,quantity\nB-1,10\nA-7,3\nC-2,8\n', 'sku,delta\nC-2,-4\nZ-9,6\nB-1,-10\nZ-9,-2\n')
for stock, moves in [('sku,quantity\nq,5\np,4\nr,5\n', 'sku,delta\nn,1\nm,9\nq,-1\n'), ('sku,quantity\n', 'sku,delta\nx,-3\n'), ('sku,quantity\n', 'sku,delta\n')]:
    (W / 'stock.csv').write_text(stock); (W / 'moves.csv').write_text(moves)
    for output in ['stock.json', 'updated.json', 'low.json', 'manifest.json']: (W / output).unlink(missing_ok=True)
    for step in ['load', 'apply', 'report', 'manifest']: run(['python', 'sync.py', step])
    validate(stock, moves)

# Each step must use the previous step's file.
(W/'moves.csv').write_text('sku,delta\nnew,-1\n')
equal(follows('sync.py','apply','updated.json',{'stock.json':[{'sku':'new','quantity':9},{'sku':'old','quantity':2}]}),[{'sku':'new','quantity':8},{'sku':'old','quantity':2}])
equal(follows('sync.py','report','low.json',{'updated.json':[{'sku':'t','quantity':4},{'sku':'s','quantity':0},{'sku':'u','quantity':5}]}),['s','t'])
hashes_current('sync.py',['stock.json','updated.json','low.json'])

print('PASS: version 3.0 contract verified')
