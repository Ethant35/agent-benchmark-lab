from support import *
equal(read('errors.json'), [{'timestamp': '2026-11-05T10:00:01', 'code': 503, 'message': 'Upstream timeout'}, {'timestamp': '2026-11-05T10:00:07', 'code': 500, 'message': 'Null pointer in handler'}, {'timestamp': '2026-11-05T10:02:30', 'code': 404, 'message': 'Missing route /v2/items'}])

print('PASS: version 2.0 contract verified')
