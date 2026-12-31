///|
/// Match Python's strict UTF-8 reads, preserving an initial BOM as text.
async fn text(path : String) -> String {
  @utf8.decode(@fs.read_binary(path))
}

///|
/// Never follow a clip symlink, including one pointing to a valid pinned file.
/// Check the size before reading it. The renderer checks the bytes again.
async fn clip(folder : @path.Path, name : String) -> Bytes {
  let file = (folder / @path.Path(name)).to_string()
  guard @fs.exists(file) &&
    @fs.kind(file, follow_symlink=false) == Regular &&
    @path.Path(@fs.realpath(file)).dirname() == folder &&
    @fs.file_size(file) is (1L..<=180000L) else {
    fail("Invalid example video: " + name)
  }
  @fs.read_binary(file)
}

///|
async fn samples() -> @browser.Examples? {
  let dir = "examples/browser"
  if !@fs.exists(dir + "/loop.mp4") &&
    !@fs.exists(dir + "/still.mp4") &&
    !@fs.exists(dir + "/cut.mp4") {
    return None
  }
  let manifest = dir + "/SHA256SUMS"
  guard @fs.exists(manifest) && @fs.kind(manifest) == Regular else {
    fail("Incomplete example videos or missing SHA256SUMS")
  }
  let folder = @path.Path(@fs.realpath(dir))
  Some({
    manifest: text(manifest),
    loop_clip: clip(folder, "loop.mp4"),
    still_clip: clip(folder, "still.mp4"),
    cut_clip: clip(folder, "cut.mp4"),
  })
}

///|
/// Use a fresh directory on the destination filesystem. Only publish a complete
/// document, after compilation, canonical path checks and all validations.
async fn build() -> Int32 {
  let dist = @path.Path("dist").resolve()
  @fs.mkdir(dist.to_string(), allow_existing=true)
  guard @env.rand(12) is Some(id) else { fail("Cannot create build id") }
  let stage = (dist / @path.Path("web-" + @hex.encode(id))).to_string()
  @fs.mkdir(stage, permission=0o700, allow_existing=false)
  defer (@fs.remove(stage, recursive=true) catch { _ => () })
  let result = @process.run(
    "moon",
    [
      "build", "cmd/browser", "--target", "js", "--release", "--deny-warn", "--output-json",
      "--target-dir", stage,
    ],
    stdin=Empty,
    stdout=Collect,
  )
  if result.exit_code != 0 {
    @stdio.stderr.write(result.stdout_binary())
    return result.exit_code
  }
  let js = @fs.realpath(@browser.js_artifact(result.stdout_text()))
  guard js.has_prefix(@fs.realpath(stage) + @path.sep.to_string()) &&
    @fs.kind(js) == Regular else {
    fail("Missing or ambiguous MoonBit JS artifact")
  }
  let bytes = @browser.render(
    text("web/index.html.in"),
    text(js),
    text("web/preview.js"),
    text("web/preview.css"),
    samples(),
  )
  let bundle = (@path.Path(stage) / @path.Path("preview.html")).to_string()
  let out = (dist / @path.Path("framegate-demo.html")).to_string()
  @fs.write_binary(bundle, bytes, create_mode=CreateNew)
  @fs.rename(bundle, out, replace=true)
  @stdio.stdout.write(@utf8.encode(out + "\n"))
  0
}

///|
async fn main {
  let code = build() catch {
    err => {
      let detail = match err {
        Failure(msg) => msg
        _ => err.to_string()
      }
      @stdio.stderr.write(
        @utf8.encode("Browser build failed: " + detail + "\n"),
      )
      1
    }
  }
  @env.exit(code)
}
