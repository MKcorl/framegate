///|
fn child_path(dir : String, name : String) -> String {
  (@path.Path(dir) / @path.Path(name)).to_string()
}

///|
async fn write_new(dir : String, name : String, text : String) -> Unit {
  @fs.write_text(
    child_path(dir, name),
    text,
    create_mode=CreateNew,
    permission=0o600,
  )
}

///|
async fn write_manifest(dir : String, files : Array[String]) -> Unit {
  let rows = []
  for i, file in files {
    let row : Json = { "index": Json(i + 1), "file": Json(file) }
    rows.push(row.stringify())
  }
  @fs.write_text(
    dir + ".inputs.local.jsonl",
    rows.join("\n") + "\n",
    create_mode=CreateNew,
    permission=0o600,
  )
}

///|
/// Generated locally. A successful demo includes two intentional rejections.
async fn demo() -> Int32 {
  let root = @path.Path("FrameGate-demo-\{@env.now()}").resolve().to_string()
  @fs.mkdir(root, permission=0o700)
  @stdio.stderr.write(@utf8.encode("Demo: \{root}\n"))
  let spec : Json = {
    "name": "demo",
    "width": 160,
    "height": 90,
    "fps": 30,
    "duration_min": 0.99,
    "duration_max": 1.01,
    "max_bytes": 1000000,
    "video_codec": "h264",
    "pixel_format": "yuv420p",
    "audio_policy": "forbid",
    "motion_min": 0.05,
    "seam_max": 0.015,
  }
  write_new(root, "demo.json", spec.stringify(indent=2))
  let files = []
  for
    pair in [
      ("loop.mp4", "if(lt(abs(X-80+48*cos(2*PI*N/29)),24),220,24)"),
      ("still.mp4", "24"),
      ("cut.mp4", "if(gte(N,15),220,24)"),
    ] {
    let (name, filter) = pair
    let file = child_path(root, name)
    ignore(
      run("ffmpeg", [
        "-n",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=black:s=160x90:r=30:d=1",
        "-vf",
        "geq=lum='\{filter}':cb=128:cr=128",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        file,
      ]),
    )
    files.push(file)
  }
  let out = child_path(root, "output")
  let proof = child_path(out, "evidence.jsonl")
  guard @lib.parse_profile(spec) is Some(profile) else {
    fail("Invalid demo profile")
  }
  let code = batch(
    files,
    spec,
    profile,
    true,
    false,
    false,
    Some(proof),
    output=out,
  )
  let rows = @fs.read_lines(child_path(out, "results.jsonl"))
  guard code == 2 &&
    rows.length() == 3 &&
    get(@json.parse(rows[0]), "passed") is True &&
    get(@json.parse(rows[1]), "findings") is Array(still) &&
    still.any(f => get(f, "code") == Json("frame.motion")) &&
    get(@json.parse(rows[2]), "findings") is Array(cut) &&
    cut.any(f => get(f, "code") == Json("frame.seam")) else {
    fail("Demo verdict mismatch")
  }
  replay(proof)
  0
}
