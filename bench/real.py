import pathlib, subprocess as sp, sys, shutil, json, hashlib, statistics, tempfile
P=pathlib.Path
if len(sys.argv)<4 or P("real.json").exists():
    raise SystemExit("Supply BASELINE_DIR CANDIDATE_DIR VIDEO... in a directory without real.json")
def digest(x): return hashlib.sha256(x).hexdigest()
with tempfile.TemporaryDirectory(dir=".") as temp:
    cmds={}
    result={"node":sp.check_output(["node","-v"]).decode().strip(),"ffmpeg":sp.check_output(["ffmpeg","-version"]).decode().splitlines()[0],"scan":{},"cases":[]}
    for n,root in zip(["before","after"],sys.argv[1:3]):
        folder=P(temp)/n
        runner=folder/"cmd"/"runner"
        runner.mkdir(parents=True)
        for f in ["moon.mod","moon.pkg","scan.mbt","framegate.mbt"]:
            shutil.copyfile(P(root)/f,folder/f)
        result["scan"][n]=digest((folder/"scan.mbt").read_bytes())
        (runner/"moon.pkg").write_text('import { "MKcorl/framegate" @lib, "moonbitlang/core/bench", }\npkgtype(kind: "executable")\n')
        (runner/"main.mbt").write_text("""extern "js" fn read_raw() -> Bytes =
  #| () => new Uint8Array(process.getBuiltinModule("node:fs").readFileSync(0))
///|
fn main {
  let raw = read_raw()
  let first = @lib.scan_gray(raw, 14400).unwrap()
  let times : Array[Double] = []
  for _ in 0..<18 {
    let t = @bench.monotonic_clock_start()
    let w = @lib.scan_gray(raw, 14400).unwrap()
    let us = @bench.monotonic_clock_end(t)
    if w.frames != first.frames || w.count != first.count || w.interior_index != first.interior_index || w.longest_hold != first.longest_hold || w.hold_start != first.hold_start {
      abort("unstable")
    }
    times.push(us)
  }
  println(Json(times).stringify())
  println(Json(first).stringify())
}
""")
        sp.run(["moon","build","--target","js","--release"],cwd=folder,check=True)
        cmds[n]=["node",str(folder/"_build/js/release/build/cmd/runner/runner.js")]
    for k,p in enumerate(sys.argv[3:]):
        path=P(p).resolve(strict=True)
        if not path.is_file(): raise ValueError("Expected a regular file")
        raw=sp.check_output(["ffmpeg","-v","error","-threads","1","-filter_threads","1","-protocol_whitelist","file,pipe","-format_whitelist","mov,matroska,avi,mpegts,mpeg,flv","-i",str(path),"-map","0:v:0","-frames:v","1166","-vf","scale=160:90:flags=area,format=gray","-fps_mode","passthrough","-f","rawvideo","-"],timeout=180)
        assert len(raw)%14400==0 and len(raw)<=16777216
        case={"case":k,"frames":len(raw)//14400,"raw_sha256":digest(raw),"rows":[],"p50_ms":{}}
        first=None
        for i in range(4):
            for n in (list(cmds) if i%2==0 else list(cmds)[::-1]):
                ts,w=sp.check_output(cmds[n],input=raw).splitlines()
                if first is None: first=w
                assert w==first
                case["rows"].append({"target":n,"us":json.loads(ts)})
        case["witness_sha256"]=digest(first)
        for n in cmds:
            case["p50_ms"][n]=statistics.median(x for row in case["rows"] if row["target"]==n for x in row["us"][6:])/1000
        print(k,case["frames"],case["p50_ms"],flush=True)
        result["cases"].append(case)
        P("real.json").write_text(json.dumps(result,indent=2))
