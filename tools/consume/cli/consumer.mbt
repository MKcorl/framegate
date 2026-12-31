///|
async fn command(
  cwd : String,
  program : String,
  args : Array[String],
  home : String?,
) -> String {
  let env : Map[String, String] = Map([])
  if home is Some(dir) {
    for key, value in @env.get_env_vars() {
      let upper = key.to_upper()
      if !upper.has_prefix("MOON") || upper == "MOON_CC" {
        env[key] = value
      }
    }
    env["MOON_HOME"] = dir
    env["NO_COLOR"] = "1"
  }
  if @path.delimiter == ';' && @env.get_env_var("MOON_CC") is None {
    env["MOON_CC"] = "cl.exe"
  }
  let proc = @async.with_timeout(
    240000,
    error=Failure("Moon command timed out"),
  ) <| () => {
    @process.run(
      program,
      args,
      cwd~,
      stdin=Empty,
      stdout=Collect,
      stderr=DuplicateStdout,
      inherit_env=home is None,
      extra_env=env,
      no_console_window=true,
      cancel_handler=@process.hard_cancel(),
    )
  }
  guard proc.exit_code == 0 else {
    match args {
      ["test", file, "--target", backend, ..] => {
        let hint = if backend == "js" {
          " (requires Node.js on PATH)"
        } else {
          ""
        }
        fail("Failed: moon test \{file} --target \{backend}\{hint}")
      }
      ["add", ..] =>
        fail("Failed: moon add (check Git on PATH and registry connectivity)")
      _ => fail("Failed: \{program} \{args[0]}")
    }
  }
  proc.stdout_text()
}

///|
async fn exercise(
  project : String,
  dep : String,
  pkg : @consume.Package,
  prefix : String,
  home : String?,
) -> Unit {
  check_tree(dep, pkg)
  for name in ["moon.pkg", "api_test.mbt"] {
    let template = child(dep, "scripts/consumer/" + name + ".in")
    @fs.write_binary(
      child(project, name),
      @fs.read_binary(template),
      create_mode=CreateNew,
    )
  }
  let readme = @consume.text(pkg.files, "README.mbt.md")
  let tests = @consume.readme_tests(readme, pkg.version)
  @fs.write_text(
    child(project, "readme_test.mbt"),
    tests,
    create_mode=CreateNew,
  )
  let (_, api, examples) = @consume.suite(pkg.version)
  for backend in @consume.targets {
    let flags = ["--target", backend, "--release", "--deny-warn", "--frozen"]
    let plan = command(
      project,
      "moon",
      ["--dry-run", "test", ".", ..flags],
      home,
    )
    @consume.check_plan(plan, pkg, prefix, backend)
    for (name, count) in [("api_test.mbt", api), ("readme_test.mbt", examples)] {
      let log = command(project, "moon", ["test", name, ..flags], home)
      @consume.check_count(log, count)
    }
  }
  check_tree(dep, pkg)
}

///|
async fn install(project : String, home : String, version : String) -> String {
  @fs.mkdir(home, permission=0o700)
  let manifest = child(project, "moon.mod")
  @fs.write_text(
    manifest,
    "name = \"external/consumer\"\nversion = \"0.0.1\"\n",
    create_mode=CreateNew,
  )
  guard @fs.readdir(home, include_hidden=true).is_empty() else {
    fail("Expected empty MOON_HOME")
  }
  let pin = @consume.module_name + "@" + version
  let log = command(project, "moon", ["add", pin], Some(home))
  guard !log.to_lower().contains("using cached") &&
    @fs.read_text(manifest).contains("\"\{pin}\"") else {
    fail("Unexpected cache hit or missing pin")
  }
  child(home, "registry/cache/MKcorl/framegate/" + version + ".zip")
}

///|
async fn local_package(root : String, tmp : String) -> String {
  guard !@fs.exists(child(root, "bench")) &&
    !@fs.readdir(child(root, "scripts"), include_hidden=true).any(name => {
      name.to_lower().has_prefix("holdout_") &&
      name.to_lower().has_suffix(".py")
    }) else {
    fail("Use a product checkout without historical validation files")
  }
  let build = child(tmp, "package")
  ignore(
    command(root, "moon", ["package", "--frozen", "--target-dir", build], None),
  )
  let folder = child(build, "publish")
  let names = @fs.readdir(folder, include_hidden=true).filter(n => {
    n.has_suffix(".zip")
  })
  guard names is ["MKcorl-framegate-0.5.1.zip"] else {
    fail("Unexpected package ZIP")
  }
  child(folder, names[0])
}
