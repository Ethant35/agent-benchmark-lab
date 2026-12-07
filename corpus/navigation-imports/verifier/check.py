from support import *
unchanged({"app/main.py": "cf7036b83442b816bc0568e24114498a844e121aaf79f47601d2a3c7f73cb46f", "app/services.py": "95b6e3308068571a57d7e9896c80ebc94a50096d7176fc05ca8a9cdd4a0e147d", "app/db.py": "d7e6618ee0763030b2426a151bb47503810629b2162e269dc5c69456ea164612", "app/utils.py": "e3d83707636ebf45eb44453110fe1d8ca14cc9835faa7cff6379bb72ee70ab18", "app/config.py": "bde3c4debd0e5f18fbcae0aec133cc7fd192e28e86e174050403c0c2cd4c90c1", "app/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "NOTES.md": "9feada273b0490023ad7f4b6ea63d3a426f6dad1f524bed9479a20ade40e3d4a"})
equal(read('imports.json'), {'entry': 'main', 'source': 'app', 'imports': {'main': ['services', 'utils'], 'services': ['db', 'utils'], 'db': ['config'], 'utils': [], 'config': []}, 'leaves': ['config', 'utils'], 'depth': 3, 'explanation': {'deepest_chain': ['main', 'services', 'db', 'config']}})

print('PASS: version 2.0 contract verified')
