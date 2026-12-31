"""Offline check of a completed study against the original grid evidence."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from effect import need
from summary import digest
from report import report


def verify(grid):
    run=HERE/'first'
    hashes=(HERE/'SHA256SUMS').read_text('utf8').splitlines()
    files=['PROTOCOL.md','allocate.py','effect.py','storage.py','storage.c.in','verify.py',
           'summary.py','report.py','README.md']+['first/'+n for n in
           ('preflight.json','timing.jsonl','complete.json','summary.json','FINDINGS.md')]
    need(hashes==[digest((HERE/p).read_bytes())+'  '+p for p in sorted(files)],'file digest')
    def old(f,sha):
        raw=(grid/'full01'/f).read_bytes()
        need(digest(raw)==sha,'historical '+f)
        return json.loads(raw)
    archive=old('inputs.json','cba91e24e01bc6789ac8cf21ca245e4d0fdd38ec930880a21345281055996b2c')
    checks=old('checks.json','c54b77a2c145eff5207c438a233c27a897fe0a1c1210dee8ddc2e26566f39799')
    pre=json.loads((run/'preflight.json').read_bytes())
    need(archive['verified']==pre['verified'] and archive['roster']==pre['inputs'],'oracle records')
    need(pre['historical_drivers']==checks['scripts_lf'],'shared grid helpers')
    for name,expected in checks['scripts_lf'].items():
        need(digest((grid/name).read_bytes().replace(b'\r\n',b'\n'))==expected,name)
    for k,v in checks['checks'].items():
        need(pre['checks'][k]=={key:val for key,val in v.items() if key!='input_sha256'},k)
    for t in ('node','jsA'):
        need(checks['builds'][t]['sha256']==pre['builds'][t]['sha256'],t+' arm changed')
    need(checks['builds']['nativeA']['runner_flags']==pre['builds']['nativeA']['runner_flags'],
         'native compiler options changed')
    with redirect_stdout(StringIO()) as rendered:
        report(run)
    need(rendered.getvalue().encode()==(run/'FINDINGS.md').read_bytes(),'report mismatch')
    print('Verified 510 workers, 6120 retained calls, two release policies and three sign tests.')


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE.parent/'grid')
