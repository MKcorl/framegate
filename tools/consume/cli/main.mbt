///|
let usage = "Usage: local | published [--release VERSION | --expected FILE] | archive --zip FILE [--release VERSION | --expected FILE]; optional --archive FILE --output FILE"

///|
fn options(args : ArrayView[String]) -> Map[String, String] raise {
  guard args.length() % 2 == 0 else { fail(usage) }
  let flags : Map[String, String] = Map([])
  for i = 0; i < args.length(); i = i + 2 {
    let key = args[i]
    guard key
      is ("--output" | "--archive" | "--expected" | "--release" | "--zip") &&
      !flags.contains(key) &&
      !args[i + 1].is_empty() &&
      !args[i + 1].has_prefix("--") else {
      fail(usage)
    }
    flags[key] = args[i + 1]
  }
  guard !(flags.contains("--release") && flags.contains("--expected")) &&
    flags.get("--release").unwrap_or("0.4.0") is ("0.4.0" | "0.5.0") else {
    fail(usage)
  }
  flags
}

///|
async fn run(args : ArrayView[String]) -> Unit {
  guard args.length() >= 1 && args[0] is ("local" | "published" | "archive") else {
    fail(usage)
  }
  let flags = options(args[1:])
  let built = args[0] == "local"
  let network = args[0] == "published"
  guard (args[0] == "archive") == flags.contains("--zip") &&
    !(built && (flags.contains("--release") || flags.contains("--expected"))) else {
    fail(usage)
  }
  for key in ["--archive", "--output"] {
    if flags.get(key) is Some(name) {
      flags[key] = check_output(name)
    }
  }
  if flags.get("--archive") is Some(a) && flags.get("--output") is Some(b) {
    guard a.to_lower() != b.to_lower() else { fail("Output paths collide") }
  }
  let expected = match flags.get("--expected") {
    Some(path) => Some(@consume.expected_hashes(@fs.read_text(path)))
    None => None
  }
  let version = if built || expected is Some(_) {
    "0.5.1"
  } else {
    flags.get("--release").unwrap_or("0.4.0")
  }
  let root = @fs.realpath(".")
  let tmp = @fs.realpath(@fs.tmpdir(prefix="fg"))
  defer (@fs.remove(tmp, recursive=true) catch { _ => () })
  let mut parent = @path.Path(tmp)
  while true {
    guard !@fs.exists(child(parent.to_string(), "moon.work")) else {
      fail("Temporary directory inside another workspace")
    }
    let next = parent.dirname()
    if next == parent {
      break
    }
    parent = next
  }
  let home = child(tmp, "h")
  let project = child(tmp, "c")
  @fs.mkdir(project, permission=0o700)
  let archive = if built {
    local_package(root, tmp)
  } else if network {
    install(project, home, version)
  } else {
    // macOS /tmp may be an alias of /private/tmp. Resolve the parent and the
    // OS spelling of this file, but do not follow a symlink as the ZIP itself.
    let input = @path.Path(flags["--zip"]).resolve().to_string()
    guard @fs.kind(input, follow_symlink=false) == Regular else {
      fail("Expected a regular archive file")
    }
    @fs.realpath(input)
  }
  regular(archive)
  guard @fs.file_size(archive) <= 33554432L else { fail("Oversized archive") }
  let raw = @fs.read_binary(archive)
  let pkg = @consume.inspect_zip(raw, version)
  if expected is Some(hashes) {
    guard pkg.hashes == hashes else {
      fail("Release differs from local package")
    }
  }
  let summary : Map[String, Json] = {
    "module": Json(@consume.module_name),
    "version": Json(version),
    "members_verified": Json(pkg.hashes.length()),
    "member_map_sha256": Json(pkg.map_sha),
    "archive_sha256": Json(pkg.checksum),
  }
  if network {
    let index = child(home, "registry/index/user/MKcorl/framegate.index")
    @consume.check_index(@fs.read_text(index), version, pkg.checksum)
    let prefix = "./.mooncakes/" + @consume.module_name
    exercise(project, child(project, prefix), pkg, prefix, Some(home))
    summary["mode"] = Json("registry")
    summary["fresh_moon_home"] = Json(true)
    summary["no_index_or_archive_at_add"] = Json(true)
    summary["public_install_verified"] = Json(true)
  } else {
    if built {
      source_files(root, pkg)
    }
    let dep = child(tmp, "local")
    extract(pkg, dep)
    let manifest = "name = \"demo/qc\"\nversion = \"0.1.0\"\nimport {\n  \"\{@consume.module_name}@\{version}\",\n}\n"
    @fs.write_text(child(project, "moon.mod"), manifest, create_mode=CreateNew)
    ignore(command(tmp, "moon", ["work", "init", "c", "local"], None))
    exercise(project, dep, pkg, "./local", None)
    summary["mode"] = Json(
      if built {
        "local-package"
      } else {
        "offline-archive"
      },
    )
    if !built {
      summary["public_install_verified"] = Json(false)
    }
    summary["source"] = Json(
      if built {
        "moon package --frozen, extracted workspace dependency, no registry fetch"
      } else {
        "Supplied ZIP, extracted workspace dependency, no registry fetch"
      },
    )
    summary["moonc"] = Json(
      command(root, "moonc", ["-v"], None).trim().split("\n").to_array()[0]
      .trim()
      .to_owned(),
    )
    summary["tests_sha256"] = Json(
      pkg.hashes["scripts/consumer/api_test.mbt.in"],
    )
  }
  summary["release_deny_warn"] = @consume.totals(version)
  guard @consume.digest(@fs.read_binary(archive)) == pkg.checksum else {
    fail("Archive changed during tests")
  }
  if flags.get("--archive") is Some(dest) {
    @fs.write_binary(dest, raw, create_mode=CreateNew, permission=0o600)
  }
  if flags.get("--output") is Some(dest) {
    let full = summary.copy()
    full["member_sha256"] = Json(pkg.hashes)
    @fs.write_text(
      dest,
      Json::object(full).stringify(indent=2) + "\n",
      create_mode=CreateNew,
      permission=0o600,
    )
  }
  let marker = if built {
    "FRAMEGATE_LOCAL "
  } else if network {
    "FRAMEGATE_PUBLISHED "
  } else {
    "FRAMEGATE_ARCHIVE "
  }
  @stdio.stdout.write(
    @utf8.encode(marker + Json::object(summary).stringify() + "\n"),
  )
}

///|
async fn main {
  if @env.args() is [_, "--help"] {
    @stdio.stdout.write(@utf8.encode(usage + "\n"))
    return
  }
  run(@env.args()[1:]) catch {
    e => {
      let msg = match e {
        Failure(reason) => reason
        _ =>
          "Package check failed: invalid input, archive, filesystem or toolchain"
      }
      @stdio.stderr.write(@utf8.encode(msg + "\n"))
      @env.exit(1)
    }
  }
}
