///|
let help =
  #|FrameGate native
  #|  framegate --demo
  #|  framegate [--out NEW_DIR] [--strict-decode] [--evidence NEW.jsonl] [--quick] PROFILE FILE_OR_DIR ...
  #|  framegate --jsonl [--scan-motion] [--strict-decode] [--evidence NEW.jsonl] PROFILE FILE_OR_DIR ...
  #|  framegate --replay EVIDENCE.jsonl
  #|Profiles: kv-loop-1080p, stock-loop-4k, vertical-ad-1080p, or a custom .json
  #|Text mode scans motion by default. JSONL matches preflight.mjs (sampled by default).
  #|Exit: 0 passed, 1 usage/setup, 2 rejected, incomplete or invalid evidence.

///|
async fn expand(inputs : ArrayView[String]) -> Array[String] {
  let files = []
  for item in inputs {
    guard item != "" else { fail("Empty input path") }
    let path = @path.Path(item).resolve()
    let dir = path.to_string()
    let folder = try @fs.kind(dir) == Directory catch {
      _ => false
    }
    if !folder {
      files.push(dir)
      continue
    }
    let before = files.length()
    // Compare UTF-16 lexically, matching the creator launcher's file indices.
    let names = @fs.readdir(dir, include_hidden=true)
    names.sort_by(String::lexical_compare)
    for name in names {
      let file = (path / @path.Path(name)).to_string()
      if @path.Path(name).extname().to_owned().to_lower()
        is (".mp4"
        | ".m4v"
        | ".mov"
        | ".mkv"
        | ".webm"
        | ".avi"
        | ".ts"
        | ".mpg"
        | ".mpeg"
        | ".flv") &&
        @fs.kind(file, follow_symlink=false) == Regular {
        files.push(file)
      }
    }
    if files.length() == before {
      fail("No supported videos in directory")
    }
  }
  files
}

///|
async fn contract(spec : String) -> (Json, @lib.Profile) {
  let value = if spec.has_suffix(".json") {
    guard @fs.kind(spec) == Regular && @fs.file_size(spec) <= 6000000L else {
      fail("Invalid profile file")
    }
    let raw = @fs.read_text(spec)
    guard raw.length() <= 1999988 else { fail("Profile too large") }
    @json.parse(raw, reject_duplicate_keys=true) catch {
      _ => fail("Invalid profile JSON")
    }
  } else {
    Json(spec)
  }
  guard @lib.parse_profile(value) is Some(profile) else {
    fail("Unknown or malformed profile")
  }
  for f in @lib.audit(@json.null, @json.null, profile).findings {
    if f.code.has_prefix("profile.") {
      fail(f.detail)
    }
  }
  (value, profile)
}

///|
async fn batch(
  files : Array[String],
  spec : Json,
  profile : @lib.Profile,
  full : Bool,
  strict : Bool,
  jsonl : Bool,
  evidence : String?,
  output? : String,
) -> Int32 {
  if output is Some(dir) {
    @fs.mkdir(dir, allow_existing=false, permission=0o700) catch {
      _ => fail("Cannot create output directory. Choose a new path.")
    }
    write_manifest(dir, files)
  }
  let fd = match evidence {
    Some(path) =>
      Some(@fs.create(path, allow_existing=false, permission=0o600)) catch {
        _ => fail("Cannot create evidence file. Choose a new path.")
      }
    None => None
  }
  defer (if fd is Some(f) { f.close() })
  let motion = profile.motion_min > 0.0 || profile.seam_max > 0.0
  let lines : Array[String] = []
  let mut status = 0
  for i, file in files {
    let name = @path.Path(file).basename().to_owned()
    let row : Json = try {
      let capture = collect(file, motion, full, strict)
      let result = @lib.audit(capture.probe, capture.frames, profile)
      let report = Json(result)
      let data : Map[String, Json] = {
        "profile": spec,
        "probe": capture.probe,
        "frames": capture.frames,
      }
      let output = keep(report, [
        "profile", "passed", "findings", "motion_delta", "seam_delta",
      ])
      output["file"] = Json(name)
      if capture.scan != @json.null {
        data["scan"] = capture.scan
        output["scan"] = capture.scan
      }
      if Json::object(data).stringify().length() > 2000000 {
        fail("Evidence exceeds the core input limit")
      }
      if fd is Some(f) {
        save(f, i + 1, Json::object(data), report, strict) catch {
          _ => fail("Evidence export incomplete")
        }
      }
      if !result.passed {
        status = 2
      }
      Json::object(output)
    } catch {
      e => {
        status = 2
        let message = match e {
          Failure(msg) => msg
          _ => "Cannot read local video or collect measurements"
        }
        {
          "file": Json(name),
          "passed": false,
          "findings": [
            {
              "code": "collector.error",
              "level": "error",
              "detail": Json(message),
            },
          ],
        }
      }
    }
    if jsonl {
      @stdio.stdout.write(@utf8.encode(row.stringify() + "\n"))
    } else {
      lines.push(row.stringify())
    }
  }
  if !jsonl {
    guard @lib.summarize_jsonl(lines.join("\n")) is Some(summary) else {
      fail("Cannot summarize batch, use --jsonl")
    }
    let mode = if full { "scan" } else { "sample" }
    let report = "Motion mode: \{mode}    Strict decode: \{strict}\n" +
      summary.text +
      "\n"
    if output is Some(dir) {
      write_new(dir, "results.jsonl", lines.join("\n") + "\n")
      write_new(dir, "report.txt", report)
    }
    @stdio.stdout.write(@utf8.encode(report))
  }
  status
}

///|
async fn execute(args : ArrayView[String]) -> Int32 {
  if args is ["--demo"] {
    return demo()
  }
  if args is ["--help"] {
    @stdio.stdout.write(@utf8.encode(help + "\n"))
    return 0
  }
  if args is ["--replay", path] {
    replay(path) catch {
      e => {
        let msg = match e {
          Failure(detail) => detail
          _ => "Unreadable or malformed evidence"
        }
        @stdio.stderr.write(@utf8.encode("Replay rejected: " + msg + "\n"))
        return 2
      }
    }
    return 0
  }
  let mut jsonl = false
  let mut quick = false
  let mut scan = false
  let mut strict = false
  let mut evidence = None
  let mut output = None
  let mut i = 0
  while i < args.length() && args[i].has_prefix("--") {
    match args[i] {
      "--out" if output is None &&
        i + 1 < args.length() &&
        !args[i + 1].has_prefix("--") &&
        args[i + 1] != "" => {
        i += 1
        output = Some(args[i])
      }
      "--jsonl" if !jsonl => jsonl = true
      "--quick" if !quick => quick = true
      "--scan-motion" if !scan => scan = true
      "--strict-decode" if !strict => strict = true
      "--evidence" if evidence is None &&
        i + 1 < args.length() &&
        !args[i + 1].has_prefix("--") &&
        args[i + 1] != "" => {
        i += 1
        evidence = Some(args[i])
      }
      _ => fail(help)
    }
    i += 1
  }
  guard args.length() >= i + 2 &&
    !(quick && (jsonl || scan)) &&
    !(jsonl && output is Some(_)) else {
    fail(help)
  }
  let (spec, profile) = contract(args[i])
  let files = expand(args[i + 1:])
  batch(
    files,
    spec,
    profile,
    scan || (!jsonl && !quick),
    strict,
    jsonl,
    evidence,
    output?,
  )
}

///|
async fn main {
  let code = execute(@env.args()[1:]) catch {
    e => {
      let msg = match e {
        Failure(detail) => detail
        _ => "Cannot read profile or directory, or write report"
      }
      @stdio.stderr.write(@utf8.encode(msg + "\n"))
      1
    }
  }
  @env.exit(code)
}
