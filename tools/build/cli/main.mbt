///|
let windows : Bool = @path.delimiter == ';'

///|
fn core_dir() -> @path.Path raise {
  let home = match @env.get_env_var("MOON_HOME") {
    Some(dir) if dir != "" => @path.Path(dir)
    _ => {
      let key = if windows { "USERPROFILE" } else { "HOME" }
      guard @env.get_env_var(key) is Some(dir) && dir != "" else {
        raise Failure(
          "Set MOON_HOME to locate MoonBit core's NOTICE and LICENSE",
        )
      }
      @path.Path(dir) / @path.Path(".moon")
    }
  }
  home / @path.Path("lib/core")
}

///|
/// The separator is necessary: a sibling named e.g. build-1234 is not inside
/// build-123. Reject leaf symlinks and parents resolving outside the expected tree.
async fn checked_file(root : String, file : String) -> String {
  guard @fs.kind(file, follow_symlink=false) == Regular else {
    raise Failure("Expected a regular file: " + file)
  }
  let resolved = @fs.realpath(file)
  guard resolved.has_prefix(root + @path.sep.to_string()) else {
    raise Failure("File outside the expected directory: " + file)
  }
  resolved
}

///|
async fn portable(js : String) -> Bytes {
  let sources : Map[String, Bytes] = Map([])
  let root = @fs.realpath(".")
  for name in @build.launcher_files() {
    sources[name] = @fs.read_binary(checked_file(root, name))
  }
  let core = @fs.realpath(core_dir().to_string())
  let notice = (@path.Path(core) / @path.Path("NOTICE")).to_string()
  let license = (@path.Path(core) / @path.Path("LICENSE")).to_string()
  @build.portable_zip(
    sources,
    main_js=@fs.read_binary(js),
    core_notice=@fs.read_binary(checked_file(core, notice)),
    core_license=@fs.read_binary(checked_file(core, license)),
  )
}

///|
/// Run Moon against an empty target directory. Leave the normal development
/// cache alone, including the directory used by the outer moon run process.
async fn compile(
  product : @build.Product,
  stage : String,
) -> @process.ProcessResult {
  let args = [
    "build",
    product.package_path(),
    "--target",
    product.backend(),
    "--output-json",
    "--target-dir",
    stage,
    "--deny-warn",
    "--frozen",
    "-j",
    "2",
  ]
  let extra_env : Map[String, String] = Map([])
  if product == Native {
    args.push("--release")
    if windows && @env.get_env_var("MOON_CC") is None {
      extra_env["MOON_CC"] = "cl.exe"
    }
  }
  @process.run("moon", args, stdin=Empty, stdout=Collect, extra_env~)
}

///|
async fn run(args : ArrayView[String]) -> Int32 {
  let (product, out) : (@build.Product, @path.Path) = match args {
    [] => {
      let name = if windows { "framegate.exe" } else { "framegate" }
      (Native, (@path.Path("dist") / @path.Path(name)).resolve())
    }
    ["portable", path] if path != "" => (Portable, @path.Path(path).resolve())
    _ => raise Failure("Usage: build [portable OUTPUT.zip]")
  }
  let dest = out.to_string()
  if product == Portable && @fs.exists(dest) {
    raise Failure("Portable output already exists: " + dest)
  }
  let parent = out.dirname()
  @fs.mkdir(parent.to_string(), recursive=true, allow_existing=true)
  guard @env.rand(12) is Some(id) else {
    raise Failure("Cannot create build id")
  }
  let stage = (parent / @path.Path("build-" + @hex.encode(id))).to_string()
  @fs.mkdir(stage, permission=0o700, allow_existing=false)
  defer (@fs.remove(stage, recursive=true) catch { _ => () })
  let result = compile(product, stage)
  if result.exit_code != 0 {
    let log = @utf8.decode_lossy(result.stdout_binary())
    @stdio.stderr.write(@utf8.encode(@build.diagnostics(log)))
    return result.exit_code
  }
  let path = product.artifact(@utf8.decode_lossy(result.stdout_binary()))
  let file = checked_file(@fs.realpath(stage), path)
  // Publish only after a complete successful build on the same filesystem.
  match product {
    Native => {
      guard @fs.file_size(file) > 0L && @fs.can_execute(file) else {
        raise Failure("Expected a native executable")
      }
      @fs.rename(file, dest, replace=true)
      @stdio.stdout.write(@utf8.encode(dest + "\n"))
    }
    Portable => {
      let data = portable(file)
      let staged = (@path.Path(stage) / @path.Path("bundle.zip")).to_string()
      @fs.write_binary(staged, data, create_mode=CreateNew)
      guard @fs.read_binary(staged) == data else {
        raise Failure("Cannot verify staged ZIP")
      }
      // The initial existence check is only a fast path. Never replace a
      // destination that appeared while the JS core was building.
      @fs.rename(staged, dest, replace=false)
      let line = @build.digest(data) + " " + out.basename().to_owned() + "\n"
      @stdio.stdout.write(@utf8.encode(line))
    }
  }
  0
}

///|
async fn main {
  let code = run(@env.args()[1:]) catch {
    e => {
      let detail = match e {
        Failure(message) => message
        _ => e.to_string()
      }
      @stdio.stderr.write(@utf8.encode("Build failed: " + detail + "\n"))
      1
    }
  }
  @env.exit(code)
}
