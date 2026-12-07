from support import *
unchanged({'tool.py': '2994efb84f837de9a20c958047ae4a8d525e641d8ca2a82fc5a371fba4dfe1f4'})
equal(read('commands.json'), {'source': 'tool.py', 'commands': [{'name': 'add', 'aliases': [], 'positionals': ['name'], 'options': ['--tag']}, {'name': 'remove', 'aliases': ['rm'], 'positionals': ['name'], 'options': ['--force']}, {'name': 'list', 'aliases': [], 'positionals': ['pattern'], 'options': ['--limit']}]})

print('PASS: version 2.0 contract verified')
