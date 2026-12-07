from support import *
unchanged({'settings.py': '85cb8cd728a0f32c4ff19155f80035e9d2fcfa8ef9dcddb7cc788b25ba8703ca'})
equal(read('env.json'), {'source': 'settings.py', 'variables': [{'name': 'DATABASE_URL', 'default': None, 'required': True}, {'name': 'PORT', 'default': '8080', 'required': False}, {'name': 'APP_DEBUG', 'default': 'false', 'required': False}, {'name': 'CACHE_DIR', 'default': None, 'required': False}, {'name': 'APP_SECRET', 'default': None, 'required': True}, {'name': 'LOG_LEVEL', 'default': 'info', 'required': False}], 'required': ['DATABASE_URL', 'APP_SECRET']})

print('PASS: version 2.0 contract verified')
