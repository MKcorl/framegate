"""Build a local, dependency-light zip. No compiler or user files in the archive."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]).resolve()
home = Path(os.environ.get('MOON_HOME', Path.home()/'.moon'))
subprocess.run(['moon','build','--target','js'], cwd=root, check=True)
files = {name:root/name for name in (
    'framegate.mjs','FrameGate.cmd','CREATORS.md','LICENSE',
    'scripts/preflight.mjs','scripts/replay.mjs',
    'examples/profile.json','examples/cc-loop.json',
    '_build/js/debug/build/cmd/main/main.js')}
for name in ['NOTICE','LICENSE']:
    files['moonbit-core/'+name]=home/'lib/core'/name
data={name:path.read_bytes() for name,path in files.items()}
data['FrameGate.cmd']=data['FrameGate.cmd'].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
data['SHA256SUMS']=''.join(hashlib.sha256(b).hexdigest()+'  '+name+'\n'
                           for name,b in sorted(data.items())).encode()
with zipfile.ZipFile(output,'x') as z:
    for name,b in sorted(data.items()):
        z.writestr(zipfile.ZipInfo('FrameGate/'+name),b,compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(output) as z:
    assert z.testzip() is None
print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)
