///|
let help =
  #|FrameGate native
  #|  framegate --demo
  #|  framegate [--out NEW_DIR [--manifest]] [--strict-decode] [--evidence NEW.jsonl] [--quick] PROFILE FILE_OR_DIR ...
  #|  framegate --jsonl [--scan-motion] [--strict-decode] [--evidence NEW.jsonl] PROFILE FILE_OR_DIR ...
  #|  framegate --replay EVIDENCE.jsonl
  #|  framegate --summarize-guard REPORT.jsonl (count recorded actions, no media or replay)
  #|  framegate --guard-seam PROFILE FILE_OR_DIR ... (strict JSONL, no replay)
  #|  framegate --guard-motion PROFILE FILE_OR_DIR ... (strict JSONL, confirm motion-only failures at 320 and 640, no replay)
  #|  framegate --inspect-vision PROFILE FILE_OR_DIR ... (strict JSONL, 3-900 frames at 160x90, diagnostic only, no replay)
  #|Profiles: kv-loop-1080p, stock-loop-4k, vertical-ad-1080p, or a custom .json
  #|Text mode scans motion by default. JSONL matches preflight.mjs (sampled by default).
  #|Exit: 0 passed, 1 usage/setup, 2 rejected, incomplete or invalid evidence.

///|
async fn expand(inputs : ArrayView[String]) -> Array[String] {
  let files = []
  for item in inputs {
    guard item != "" else { raise Failure("Empty input path") }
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
      raise Failure("No supported videos in directory")
    }
  }
  files
}

///|
async fn contract(spec : String) -> (Json, @lib.Profile) {
  let value = if spec.to_lower().has_suffix(".json") {
    guard @fs.kind(spec) == Regular && @fs.file_size(spec) <= 6000000L else {
      raise Failure("Invalid profile file")
    }
    let raw = @fs.read_text(spec)
    guard raw.length() <= 1999988 else { raise Failure("Profile too large") }
    @json.parse(raw, reject_duplicate_keys=true) catch {
      _ => raise Failure("Invalid profile JSON")
    }
  } else {
    Json(spec)
  }
  guard @lib.parse_profile(value) is Some(profile) else {
    raise Failure("Unknown or malformed profile")
  }
  for f in @lib.audit(@json.null, @json.null, profile).findings {
    if f.code.has_prefix("profile.") {
      raise Failure(f.detail)
    }
  }
  (value, profile)
}

///|
priv suberror ExportFailure

///|
/// Stage evidence next to the requested path. Publish only after every
/// write and close succeeds. A media rejection still has replayable data.
async fn batch(
  files : Array[String],
  spec : Json,
  profile : @lib.Profile,
  full : Bool,
  strict : Bool,
  jsonl : Bool,
  evidence : String?,
  output? : String,
  manifest~ : Bool = false,
) -> Int32 {
  let dest = match evidence {
    Some(p) => Some(@path.Path(p).resolve().to_string())
    None => None
  }
  let folder = match output {
    Some(p) => Some(@path.Path(p).resolve().to_string())
    None => None
  }
  if dest is Some(path) {
    guard !@fs.exists(path) else {
      raise Failure("Evidence already exists. Choose a new path.")
    }
    if folder is Some(dir) {
      if manifest && path.to_lower() == (dir + ".inputs.local.jsonl").to_lower() {
        raise Failure("Evidence conflicts with the private manifest")
      }
      for reserved in ["report.txt", "results.jsonl"] {
        if path.to_lower() == child_path(dir, reserved).to_lower() {
          raise Failure("Evidence conflicts with a report name")
        }
      }
    }
  }
  if folder is Some(dir) {
    @fs.mkdir(dir, allow_existing=false, permission=0o700) catch {
      _ => raise Failure("Cannot create output directory. Choose a new path.")
    }
  }
  // This cleanup can remove only an empty directory we just created.
  let mut ready = false
  defer (if !ready && folder is Some(dir) {
    @fs.remove(dir, recursive=false) catch {
      _ => ()
    }
  })
  let stage = match dest {
    Some(path) => {
      let tmp = path + ".partial-\{@env.now()}"
      let fd = @fs.create(tmp, allow_existing=false, permission=0o600) catch {
        _ =>
          raise Failure(
            "Cannot stage evidence. Check the destination directory.",
          )
      }
      Some((tmp, fd))
    }
    None => None
  }
  let mut published = false
  defer (if !published && stage is Some((tmp, _)) {
    @fs.remove(tmp, recursive=false) catch {
      _ => ()
    }
  })
  let code = {
    let fd = stage.map(t => t.1)
    defer (if fd is Some(f) { f.close() })
    if manifest && folder is Some(dir) {
      write_manifest(dir, files)
    }
    ready = true
    let status = inspect_batch(
      files, spec, profile, full, strict, jsonl, fd, folder,
    )
    if fd is Some(f) {
      f.sync()
    }
    status
  }
  if stage is Some((tmp, _)) && dest is Some(path) {
    @fs.rename(tmp, path, replace=false) catch {
      _ =>
        raise Failure("Cannot publish evidence. Check for a conflicting file.")
    }
    published = true
  }
  code
}

///|
async fn inspect_batch(
  files : Array[String],
  spec : Json,
  profile : @lib.Profile,
  full : Bool,
  strict : Bool,
  jsonl : Bool,
  fd : @fs.File?,
  output : String?,
) -> Int32 {
  let motion = profile.motion_min > 0.0 || profile.seam_max > 0.0
  let lines : Array[String] = []
  let mut status = 0
  for i, file in files {
    let name = @path.Path(file).basename().to_owned()
    let row : Json = try {
      let capture = collect(file, motion, full, strict)
      let result = @lib.audit(capture.probe, capture.frames, profile)
      let report = Json(result)
      let output = keep(report, [
        "profile", "passed", "findings", "motion_delta", "seam_delta",
      ])
      output["file"] = Json(name)
      if capture.scan != @json.null {
        output["scan"] = capture.scan
      }
      if fd is Some(f) {
        let data : Map[String, Json] = {
          "profile": spec,
          "probe": capture.probe,
          "frames": capture.frames,
        }
        if capture.scan != @json.null {
          data["scan"] = capture.scan
        }
        if Json::object(data).stringify().length() > 2000000 {
          raise Failure("Evidence exceeds the core input limit")
        }
        save(f, i + 1, Json::object(data), report, strict) catch {
          _ => raise ExportFailure
        }
      }
      if !result.passed {
        status = 2
      }
      Json::object(output)
    } catch {
      ExportFailure => raise Failure("Evidence write failed. Export cancelled.")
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
      raise Failure("Cannot summarize batch, use --jsonl")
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
  if args.length() > 0 && args[0] == "--inspect-vision" {
    guard args.length() >= 3 && !args[1:].any(a => a.has_prefix("--")) else {
      raise Failure(help)
    }
    let (_, profile) = contract(args[1])
    return vision_batch(args[2:], profile)
  }
  if args.length() > 0 && args[0] is ("--guard-seam" | "--guard-motion") {
    let motion = args[0] == "--guard-motion"
    guard args.length() >= 3 && !args[1:].any(a => a.has_prefix("--")) else {
      raise Failure(help)
    }
    let (_, profile) = contract(args[1])
    guard profile.seam_max > 0.0 else {
      raise Failure("Guard requires a positive seam_max")
    }
    guard !motion || profile.motion_min > 0.0 else {
      raise Failure("Motion confirmation requires a positive motion_min")
    }
    return guard_batch(expand(args[2:]), profile, motion~)
  }
  if args is ["--demo"] {
    return demo()
  }
  if args is ["--summarize-guard", path] {
    let mut totals = @delivery.GuardSummary::empty()
    read_records(path, bytes => {
      let line = @utf8.decode(bytes)
      guard totals.add_line(line) is Some(next) else {
        fail("Invalid guard record")
      }
      totals = next
    }) catch {
      _ => {
        let index = totals.total.to_int64() + 1L
        @stdio.stderr.write(@utf8.encode("Cannot read guard record \{index}\n"))
        return 1
      }
    }
    guard totals.total > 0 else {
      @stdio.stderr.write(@utf8.encode("Empty guard report\n"))
      return 1
    }
    @stdio.stdout.write(@utf8.encode(Json(totals).stringify() + "\n"))
    return if totals.total == totals.allow { 0 } else { 2 }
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
  let mut manifest = false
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
      "--manifest" if !manifest => manifest = true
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
      _ => raise Failure(help)
    }
    i += 1
  }
  guard args.length() >= i + 2 &&
    !(quick && (jsonl || scan)) &&
    !(manifest && output is None) &&
    !(jsonl && output is Some(_)) else {
    raise Failure(help)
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
    manifest~,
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
