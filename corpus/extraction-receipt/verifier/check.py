from support import *
equal(read('receipt.json'), {'store': 'CORNER MARKET', 'date': '2026-11-03', 'items': [{'name': 'Apples', 'quantity': 3, 'unit_cents': 85, 'line_cents': 255}, {'name': 'Bread', 'quantity': 1, 'unit_cents': 349, 'line_cents': 349}, {'name': 'Milk 2%', 'quantity': 2, 'unit_cents': 199, 'line_cents': 398}, {'name': 'Coffee beans', 'quantity': 1, 'unit_cents': 1200, 'line_cents': 1200}], 'subtotal_cents': 2202, 'tax_cents': 154, 'total_cents': 2356})

print('PASS: version 2.0 contract verified')
