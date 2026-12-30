"""Local rehearsal only. Creates and deletes a private pair of temporary source copies.
Invoke against an unmodified checkout of the experiment, not a patched product.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"bench/integer"))
from variant import need, sha
import cli
import threshold


def build(path, upgrade):
    files = cli.snapshot()[0]["abs"]
    more = ["cmd/main/moon.pkg", "cmd/main/main.mbt", "scripts/preflight.mjs", "scripts/replay.mjs"]
    for name in more:
        files[name]=(ROOT/name).read_bytes()
    for name,raw in files.items():
        (path/name).parent.mkdir(parents=True,exist_ok=True)
        (path/name).write_bytes(raw.replace(b"\r\n",b"\n"))
    if upgrade:
        # Temporary tree only. No alternate reader is added to the installed CLI.
        sp.run(["git","apply","--no-index",str(HERE/"endpoint.patch")],cwd=path,check=True)
    sp.run(["moon","build","--target","js"],cwd=path,check=True)
    sp.run([sys.executable,"-I","-B","-X","utf8","scripts/build-native.py"],cwd=path,check=True)
    exe=path/"dist"/("framegate.exe" if os.name=="nt" else "framegate")
    return {"native":[str(exe)],"js":["node",str(path/"scripts/preflight.mjs")]}, {
        "native":[str(exe),"--replay"], "js":["node",str(path/"scripts/replay.mjs")]}


def inspect(cmd, proof, profile, clips, version):
    result=sp.run([*cmd,*threshold.FLAGS,"--evidence",str(proof),profile,*clips],
                  stdin=sp.DEVNULL,capture_output=True,timeout=500)
    need(result.returncode==2 and proof.exists(),"expected completed batch with rejections")
    records=[json.loads(line) for line in proof.read_bytes().splitlines()]
    rows=[json.loads(line) for line in result.stdout.splitlines()]
    need(len(records)==len(clips)==len(rows) and all(r["version"]==version for r in records),
         "wrong version or incomplete output")
    return rows


def replay(cmd, proof, status, reports=None):
    result=sp.run([*cmd,proof],capture_output=True,timeout=220)
    need(result.returncode==status,("unexpected replay exit",proof.name,result.returncode))
    if status==0:
        rows=[json.loads(line) for line in result.stdout.splitlines()]
        expected=[dict(index=i, verified=True, passed=v["passed"]) for i,v in enumerate(reports,1)]
        need(rows==expected,"unexpected replay content")
    return result.returncode


def run(media,work):
    cli.check_media(media,cli.manifest())
    full=[media/k for k in sorted(cli.manifest())]
    short=[threshold.sample(work,d) for d in (-1,0,1)]
    clips=[work/r["file"] for r in short]
    profile=work/"seam.json"
    profile.write_text(json.dumps(threshold.PROFILE),"utf8")
    general=work/"field.json"
    general.write_text(json.dumps(dict(json.loads(cli.field.PROFILE.read_bytes())["original_profile"],
                                      motion_min=.05,seam_max=.015)),"utf8")
    writers,readers={},{}
    records=dict(patch=sha((HERE/"endpoint.patch").read_bytes()),study=sha(Path(__file__).read_bytes()),
                 exact=[r["expected_pass"] for r in short], endpoints=[],interoperability=[],archived={})
    for version in (1,2):
        writers[version],readers[version]=build(work/str(version),version==2)
    for version in (1,2):
        for name,cmd in writers[version].items():
            proof=work/f"{version}-{name}.jsonl"
            rows=inspect(cmd,proof,profile,clips,version)
            result=[r["passed"] for r in rows]
            need(result==([True,False,False] if version==1 else records["exact"]),"decision")
            for observed,mathematical in zip(rows,short,strict=True):
                need(observed["file"]==mathematical["file"],"wrong file")
                errors=[r["code"] for r in observed["findings"] if r["level"]=="error"]
                need(errors==([] if observed["passed"] else ["frame.seam"]),"other finding")
            records["endpoints"].append(dict(version=version,writer=name,passed=result,
                scores=[r["seam_delta"] for r in rows],evidence=sha(proof.read_bytes())))
            for kind,clients in readers.items():
                for reader,command in clients.items():
                    status=2 if (version==2 and kind==1) else 0
                    replay(command,proof,status,rows)
                    records["interoperability"].append([version,name,kind,reader,status])
    originals={}
    for version in (1,2):
        path=work/f"originals-{version}.jsonl"
        rows=originals[version]=inspect(writers[version]["native"],path,general,full,version)
        for reader,command in readers[2].items():
            replay(command,path,0,rows)
            records["archived"][f"v{version}-to-{reader}"]=len(rows)
        if version==2:
            # Separate payload changes from version checking. Generate test
            # records via the same compact JSON encoding used by the JS writer.
            for case in ("tamper","unknown","wrong-type"):
                obj=json.loads(path.read_bytes().splitlines()[0])
                tmp=work/(case+".jsonl")
                if case=="tamper":
                    obj["report"]["passed"]=not obj["report"]["passed"]
                    tmp.write_text(json.dumps(obj)+"\n","utf8")
                else:
                    obj["version"]=3 if case=="unknown" else "2"
                    obj.pop("digest")
                    packed=sp.check_output(["node","-e",
                        "process.stdout.write(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8'))))"],
                        input=json.dumps(obj).encode(),timeout=10)
                    tmp.write_bytes(packed[:-1]+b',"digest":"'+sha(packed).encode()+b'"}\n')
                for command in readers[2].values():
                    replay(command,tmp,2)
    def errors(r):
        return [f["code"] for f in r["findings"] if f["level"]=="error"]
    changed=[]
    for a,b in zip(originals[1],originals[2],strict=True):
        need((a["file"],a["passed"],errors(a),a["scan"]) ==
             (b["file"],b["passed"],errors(b),b["scan"]),"field regression")
        if a["seam_delta"]!=b["seam_delta"]:
            changed.append(dict(file=a["file"],v1=a["seam_delta"],v2=b["seam_delta"]))
    records["changed_seam_values"]=changed
    records["archived"]["same_final_verdict"]=len(full)
    records["invalid_lines_rejected"]=6
    records["invalid_inputs"]=["modified report","unknown version 3","string version 2"]
    return records


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("media",type=Path)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    need(not args.output.exists(),"use a fresh output")
    with tempfile.TemporaryDirectory(prefix="seam-") as folder:
        data=run(args.media.resolve(),Path(folder).resolve())
    with args.output.open("x",encoding="utf8",newline="\n") as output:
        json.dump(data,output,allow_nan=False,indent=2)
        output.write("\n")
    print("isolated v1/v2 replay checks",data["archived"])
    print("old readers reject new version, shifted output values",len(data["changed_seam_values"]))
