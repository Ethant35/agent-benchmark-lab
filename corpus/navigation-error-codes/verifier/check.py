from support import *
unchanged({'errors.py': '08a3136a57ad969afc356f9c11564ef4f7fce752ddf90b1d76b900fd6f9500d2'})
equal(read('errors.json'), {'source': 'errors.py', 'codes': {'AppError': 1, 'NotFound': 44, 'Conflict': 49, 'Timeout': 7, 'Missing': 44, 'Gone': 41}, 'app_error_subclasses': ['Conflict', 'Gone', 'Missing', 'NotFound'], 'explanation': {'inherited_codes': {'Missing': 'NotFound'}}})

print('PASS: version 2.0 contract verified')
