"""Trusted verifier helpers. Candidate imports and calls run only as UID 65534."""
import json, subprocess
from pathlib import Path
W=Path('/workspace')
def run(args, input=None):
    p=subprocess.run(args,cwd=W,env={'PATH':'/usr/local/bin:/usr/bin:/bin','PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=5,user=65534,group=65534,extra_groups=[],input=input)
    assert p.returncode==0,(args,p.stdout,p.stderr)
    return p

def unique(pairs):
    result={}
    for k,v in pairs:
        assert k not in result, ('duplicate JSON key',k)
        result[k]=v
    return result

def load(text): return json.loads(text,object_pairs_hook=unique)
def read(name): return load((W/name).read_text())
def equal(actual,expected):
    assert type(actual) is type(expected), ('type',type(actual).__name__,type(expected).__name__)
    if isinstance(expected,dict):
        assert set(actual)==set(expected),('keys',actual,expected)
        for k in expected: equal(actual[k],expected[k])
    elif isinstance(expected,list):
        assert len(actual)==len(expected),('length',actual,expected)
        for a,e in zip(actual,expected): equal(a,e)
    else: assert actual==expected,(actual,expected)

def call(filename,function,args):
    code="import json,runpy,sys\nm=runpy.run_path(sys.argv[1]); result=m[sys.argv[2]](*json.loads(sys.argv[3]))\ndef check(value):\n    assert type(value) in (dict,list,str,int,float,bool,type(None)), ('unsupported return type',type(value).__name__)\n    if isinstance(value,dict):\n        assert all(type(k) is str for k in value), 'return object keys must be strings'\n        for child in value.values():check(child)\n    elif isinstance(value,list):\n        for child in value:check(child)\ncheck(result)\nprint(json.dumps(result))\n"
    return load(run(['python','-c',code,filename,function,json.dumps(args)]).stdout)

def cli_using(filename,args,names):
    code="import runpy,sys\nfilename=sys.argv[1]; required=set(sys.argv[2].split(',')); sys.argv=[filename]+sys.argv[3:]; seen=set()\ndef profile(frame,event,arg):\n    if event=='call' and frame.f_code.co_filename.endswith('/'+filename): seen.add(frame.f_code.co_name)\nsys.setprofile(profile)\nrunpy.run_path('/workspace/'+filename,run_name='__main__')\nsys.setprofile(None)\nassert required<=seen, ('CLI did not call helpers',required-seen)\n"
    return run(['python','-c',code,filename,','.join(names),*args]).stdout

def sorted_json(text):
    def pairs(items):
        assert [k for k,v in items]==sorted(k for k,v in items), 'JSON keys must be sorted'
        return unique(items)
    return json.loads(text,object_pairs_hook=pairs)

# Task set 3 helpers. Candidate code still runs only as UID/GID 65534.
CHECK_TYPES="def check(value):\n    assert type(value) in (dict,list,str,int,float,bool,type(None)), ('unsupported return type',type(value).__name__)\n    if isinstance(value,dict):\n        assert all(type(k) is str for k in value), 'return object keys must be strings'\n        for child in value.values():check(child)\n    elif isinstance(value,list):\n        for child in value:check(child)\n"
def call_many(filename,function,arg_lists):
    """Call one function on many argument lists in a single unprivileged process."""
    code="import json,runpy,sys\nm=runpy.run_path(sys.argv[1]); f=m[sys.argv[2]]\n"+CHECK_TYPES+"out=[]\nfor a in json.loads(sys.stdin.read()):\n    r=f(*a); check(r); out.append(r)\nprint(json.dumps(out))\n"
    result=load(run(['python','-c',code,filename,function],input=json.dumps(arg_lists)).stdout)
    assert len(result)==len(arg_lists)
    return result

def raises(filename,function,args,name):
    """Assert the call raises the named exception class (or a subclass of it)."""
    code="import json,runpy,sys\nm=runpy.run_path(sys.argv[1])\ntry: m[sys.argv[2]](*json.loads(sys.argv[3]))\nexcept Exception as e: print('RAISED' if any(c.__name__==sys.argv[4] for c in type(e).__mro__) else 'OTHER:'+type(e).__name__)\nelse: print('NO_ERROR')\n"
    out=run(['python','-c',code,filename,function,json.dumps(args),name]).stdout.strip()
    assert out=='RAISED',(function,args,name,out)

def unchanged(hashes):
    import hashlib
    for name,digest in hashes.items():
        assert hashlib.sha256((W/name).read_bytes()).hexdigest()==digest,('source changed',name)

def stdout(args,input=None): return run(args,input=input).stdout
