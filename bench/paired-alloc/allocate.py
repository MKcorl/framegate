"""Windows-only allocation follow-up. See PROTOCOL.md. Existing grid scripts are reused."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import effect
import storage


def run(args, dst, tmp, grid):
    sys.path.insert(0, str(grid))
    import trial as g
    meta = json.loads((grid / 'full01/checks.json').read_bytes())
    g.need(g.sha(g.lf(grid / 'full01/checks.json')) ==
           'c54b77a2c145eff5207c438a233c27a897fe0a1c1210dee8ddc2e26566f39799', 'grid baseline')
    g.need(all(g.sha(g.lf(grid / name)) == sha for name,sha in meta['scripts_lf'].items()),
           'required historical scripts differ')
    pair, pin, generated, roster = g.stage(args.source, tmp)
    g.need(meta['generated'] == generated and meta['source_lf'] == pin, 'generated sources')
    g.need(json.loads((args.prepared / 'inputs.json').read_bytes()) == roster, 'input manifest')
    checks = {f:g.sha(g.lf(HERE / f)) for f in effect.FILES}
    start = g.stamp()
    cmds, plans, tests = g.compile_all(tmp, ['native', 'js'])
    cc = storage.build(tmp)
    asm = storage.assembly(tmp)
    binary = tmp / 'storage.exe'
    c_plan = dict(command=cc, bytes=binary.stat().st_size, sha256=g.sha(binary.read_bytes()))
    commands = {t:cmds[t] for t in ('nativeA','jsA','node')}
    builds = {t:plans[t] for t in commands}
    for kind in ('heap','static'):
        commands[kind] = [str(binary),kind]
        builds[kind] = dict(c_plan,mode=kind)
    def verify(k, raw, check):
        # The C emitter supplies 18 zero placeholders only in untimed check mode.
        first = {t:c for t,c in commands.items() if t not in ('heap','static')}
        ref = g.verify(pair, tmp, {**first,'c':commands['heap']}, k, raw, check)
        verify_static = g.verify(pair, tmp, {'c':commands['static']}, k, raw, check)
        g.need(ref == verify_static, 'oracle instability')
        return ref
    probes = {k:g.snapshot(verify(k,raw,True)) for k,raw in g.probes().items()}
    refs = {}
    for k, item in roster.items():
        data = (args.prepared / 'raw' / (k+'.gray')).read_bytes()
        g.need(len(data) == item['frames'] * g.P and g.sha(data) == item['sha256'], 'input ' + k)
        refs[k] = verify(k,data,False)
    history = json.loads((grid / 'full01/inputs.json').read_bytes())
    signatures = {k:g.snapshot(ref) for k,ref in refs.items()}
    g.need(signatures == history['verified'], 'frozen oracle mismatch')
    info = dict(start=start, host=g.host(), seed=effect.SEED, revision=g.BASE, drivers=checks,
                builds=builds, tests=tests, historical_drivers=meta['scripts_lf'],
                assembly=asm, checks=probes, inputs=roster, verified=signatures, timing_start=g.stamp())
    g.save(dst/'preflight.json',info)
    with (dst / 'timing.jsonl').open('x',encoding='utf8',newline='\n') as log:
        for i,(block,k,t) in enumerate(effect.schedule(),1):
            wall,peak,out = pair.measure([*commands[t], 'fused', k+'.gray'],tmp)
            split = out.pop() if t in ('heap','static') else None
            us = pair.inspect(out, refs[k])
            g.match(out[:2],refs[k])
            row = dict(block=block,key=k,target=t,us=us,split=split,
                       peak_bytes=peak,wall_ms=wall,result=g.snapshot(out[:2]))
            effect.check_parts(row)
            log.write(json.dumps(row,separators=(',',':'),allow_nan=False)+'\n')
            log.flush()
            if not i%30:
                print(i,'processes',flush=True)
    for k,item in roster.items():
        g.need(g.sha((tmp/(k+'.gray')).read_bytes()) == item['sha256'], 'input changed')
    for t,cmd in commands.items():
        g.need(g.sha(Path(cmd[0] if t in ('heap','static') else cmd[-1]).read_bytes())
               == builds[t]['sha256'],'program changed')
    g.save(dst/'complete.json',dict(end=g.stamp(),processes=i,hashes={
        f:g.sha((dst/f).read_bytes()) for f in ('preflight.json','timing.jsonl')}))
    print('Measurements complete',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('prepared',type=Path)
    parser.add_argument('out')
    parser.add_argument('--grid', type=Path, default=HERE.parent/'grid')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',args.out) or os.name != 'nt':
        raise ValueError('requires Windows MSVC and a fresh output name')
    for k in ('CL','_CL_','NODE_OPTIONS','MOONFLAGS','CFLAGS','CPPFLAGS','LDFLAGS'):
        if os.environ.get(k):
            raise ValueError('remove '+k+' overrides')
    os.environ.update(CC='cl',MOON_CC='cl.exe',OMP_NUM_THREADS='1',
                      OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    args.source = args.source.resolve(strict=True)
    args.prepared = args.prepared.resolve(strict=True)
    grid = args.grid.resolve(strict=True)
    dst = HERE / args.out
    dst.mkdir()
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        tmp = Path(temp).resolve()
        os.environ.update(TEMP=temp,TMP=temp,TMPDIR=temp)
        os.chdir(tmp)
        try:
            run(args,dst,tmp,grid)
        except Exception as exc:
            (dst/'incomplete.json').write_text(json.dumps(dict(reason=type(exc).__name__))+'\n',
                                               encoding='utf8',newline='\n')
            raise
        finally:
            os.chdir(HERE)


if __name__ == '__main__':
    main()
