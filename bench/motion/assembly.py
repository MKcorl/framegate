"""Post-capture check of /FA output. Inspect the executed analyze function separately."""
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import HERE,need


def inspect(work):
    out={}
    for name in ('c-trace','c-online','sse2-trace','sse2-online'):
        listing=(work/(name+'.asm')).read_bytes().decode('utf8','replace').lower()
        def body(label):
            m=re.search(r'(?ms)^'+label+r'\s+proc\b(.*?)^'+label+r'\s+endp\b',listing)
            need(m is not None,'expected MSVC function '+label)
            return m.group(1)
        hot=body('analyze')
        out[name]=dict(total_psadbw=listing.count('psadbw'),standalone_psadbw=body('sad').count('psadbw'),
                       analyze_psadbw=hot.count('psadbw'),analyze_cmovs=hot.count('cmovs'),
                       analyze_calls=re.findall(r'(?m)^\s*call\s+(\S+)',hot))
    return out


def check(out,arms):
    for name in ('c-trace','c-online','sse2-trace','sse2-online'):
        item=out[name]
        vector=name.startswith('sse2-')
        need(item['total_psadbw']==arms[name]['psadbw']==(8 if vector else 2) and
             item['analyze_psadbw']==(4 if vector else 0) and
             item['standalone_psadbw']==(4 if vector else 2) and
             (vector or item['analyze_cmovs']>0) and
             ('malloc' in item['analyze_calls'])==name.endswith('-trace') and
             ('free' in item['analyze_calls'])==name.endswith('-trace') and
             'sad' not in item['analyze_calls'],name+' code generation')


if __name__=='__main__':
    work=Path(sys.argv[1])
    out=inspect(work)
    check(out,json.loads((work/'build.json').read_bytes())['arms'])
    need(out==json.loads((HERE/'assembly.json').read_bytes()),'different MSVC listing')
    print('MSVC listing verified')

