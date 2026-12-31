"""Stage only the public motion implementation. All builds are local and serial."""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import HERE,need,sha,save

MB=('native','js','wasm','wasm-gc')
ARMS=(*MB,'c-trace','sse2-trace','node-trace','c-online','sse2-online','node-online')
SOURCES=['moon.mod','moon.pkg','review/moon.pkg','review/motion.mbt']
TEMPLATES={'runner.mbt.in':'cmd/reduce/main.mbt','moon.pkg.in':'cmd/reduce/moon.pkg',
           'reference.c':'reference.c','reference.mjs':'reference.mjs'}


def setup():
    for k in ('CL','_CL_','CFLAGS','LDFLAGS','NODE_OPTIONS','MOONFLAGS'):
        need(not os.environ.get(k),'unset '+k)
    os.environ.update(MOON_CC='cl.exe',CC='cl',OPENBLAS_NUM_THREADS='1',
                      OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')


def snapshot(root):
    return {dest:p.read_bytes().replace(b'\r\n',b'\n') for dest,p in
            [(name,root/name) for name in SOURCES]+[(n,HERE/f) for f,n in TEMPLATES.items()]}


def capture(cmd,work):
    return sp.check_output(cmd,cwd=work,timeout=120).decode('utf8','replace')


def compile_all(root,work):
    need(os.name=='nt','archived build plan requires Windows x64 MSVC')
    setup()
    work.mkdir()
    data=snapshot(root)
    for name,raw in data.items():
        dest=work/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
    arms={}
    for t in MB:
        args=['moon','build','cmd/reduce','--target',t,'--release','--deny-warn',
              '--output-json','-j','1']
        flags=[]
        if t=='native':
            dry=capture(args+['--dry-run'],work)
            line,=[line for line in dry.splitlines() if 'reduce.c' in line and 'reduce.obj' in line]
            flags=re.findall(r'(?<!\S)(?:/O\w+|/M[DT]d?|/std:\w+)',line)
            need('cl.exe' in line.lower() and '/O2' in flags and '/MT' in flags,'MSVC flags')
        logs=map(json.loads,capture(args,work).splitlines())
        exe,=[Path(m['path']).resolve() for m in logs if m.get('$message_type')=='artifact'
              and m['target_backend']==t and m['package']=='MKcorl/framegate/cmd/reduce']
        need(exe.is_file() and exe.is_relative_to(work),'artifact location')
        arms[t]=dict(file=exe.relative_to(work).as_posix(),build=args,flags=flags)
        print('built',t,flush=True)
    for mode in ('trace','online'):
        for kind in ('c','sse2'):
            key=kind+'-'+mode
            exe=key+'.exe'
            cmd=['cl','/nologo','/std:c11','/O2','/MT','/DSIMD='+str(int(kind=='sse2')),
                 '/DTRACE='+str(int(mode=='trace')),'/FA','/Fa'+key+'.asm','/Fe:'+exe,'reference.c']
            capture(cmd,work)
            text=(work/(key+'.asm')).read_bytes().decode('utf8','replace').lower()
            need('qword ptr invoke' in text,'volatile dispatch not found')
            if kind=='sse2':
                need('psadbw' in text,'SSE2 missing')
            arms[key]=dict(file=exe,build=cmd,psadbw=text.count('psadbw'))
        arms['node-'+mode]=dict(file='reference.mjs',build=['node','reference.mjs',mode])
    for row in arms.values():
        raw=(work/row['file']).read_bytes()
        row.update(bytes=len(raw),sha256=sha(raw))
    record=dict(arms=arms,sources={k:sha(v) for k,v in data.items()})
    save(work/'build.json',record)


def commands(work,meta):
    result={}
    for key,row in meta['arms'].items():
        exe=str(work/row['file'])
        need(Path(exe).is_file() and sha(Path(exe).read_bytes())==row['sha256'],'artifact '+key)
        if key=='js': cmd=['node',exe]
        elif key.startswith('wasm'): cmd=['moonrun',exe]
        elif key.startswith('node-'): cmd=['node',exe,key.split('-')[1]]
        else: cmd=[exe]
        result[key]=cmd
    need(set(result)==set(ARMS),'target roster')
    return result


if __name__=='__main__':
    import sys
    compile_all(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
