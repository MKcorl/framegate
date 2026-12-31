///|
/// Skip relative PATH entries and implicit Windows working-directory lookup.
async fn find_probe() -> String? {
  let windows = @path.delimiter == ';'
  let file = @path.Path(if windows { "ffprobe.exe" } else { "ffprobe" })
  for
    entry in @env.get_env_var("PATH")
    .unwrap_or("")
    .split(@path.delimiter.to_string()) {
    let dir = @path.Path(
      if windows {
        entry.trim(chars="\"").to_owned()
      } else {
        entry.to_owned()
      },
    )
    if dir.is_absolute() {
      let path = (dir / file).to_string()
      if (try @fs.kind(path) == Regular && @fs.can_execute(path) catch {
          _ => false
        }) {
        return Some(path)
      }
    }
  }
  None
}

///|
/// Bound the two-field response and suppress diagnostics containing filenames.
async fn metadata(tool : String, path : String) -> Json {
  let output = Buffer()
  @async.with_timeout(60000) <| () => {
    @async.with_task_group() <| group => {
      let child = @process.spawn(
        group,
        tool,
        [
          "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist",
          "mov", "-show_entries", "format=format_name:format_tags=major_brand", "-of",
          "json", path,
        ],
        stdin=Empty,
        stdout=Collect,
        stderr=Discard,
        no_console_window=true,
        cancel_handler=@process.hard_cancel(),
      )
      defer child.stdout.close()
      while child.stdout.read() is Some(bytes) {
        guard bytes.length() <= 4096 - output.length() else {
          fail("Excess metadata")
        }
        output.write_bytesview(bytes)
      }
      guard child.wait() == 0 else { fail("FFprobe failed") }
    }
  }
  @json.parse(@utf8.decode(output.to_bytes()), reject_duplicate_keys=true)
}

///|
async fn inspect_file(
  tool : String?,
  name : String,
) -> Result[Unit, @mp4.Rejection] {
  guard !name.is_empty() else { return Err(MeasurementFailed) }
  let path = @path.Path(name).resolve()
  let file = path.to_string()
  guard @fs.kind(file) == Regular else { return Err(MeasurementFailed) }
  guard path.extname().to_lower() == ".mp4" else { return Err(Suffix) }
  let fd = @fs.open(file, mode=ReadOnly)
  defer fd.close()
  let size = fd.size()
  guard size >= 16L else { return Err(Short) }
  match @mp4.check_header(fd.read_exactly(16), size) {
    Err(rejection) => Err(rejection)
    Ok(header) => {
      guard tool is Some(probe) else { return Err(MeasurementFailed) }
      header.check_probe(metadata(probe, file))
    }
  }
}

///|
async fn main {
  let files = @env.args()[1:]
  if files.is_empty() {
    @stdio.stderr.write(
      @utf8.encode(
        "Usage: moon run tools/mp4/cli --target native --release --deny-warn -- FILE...\n",
      ),
    )
    @env.exit(1)
  }
  let tool = find_probe()
  let mut status = 0
  for i, file in files {
    let result = inspect_file(tool, file) catch { _ => Err(MeasurementFailed) }
    let reason = match result {
      Ok(_) => "accepted"
      Err(reason) => {
        if reason == MeasurementFailed {
          status = 1
        } else if status == 0 {
          status = 2
        }
        reason.code()
      }
    }
    let row : Json = {
      "index": Json(i + 1),
      "accepted": Json(result is Ok(_)),
      "reason": Json(reason),
    }
    @stdio.stdout.write(@utf8.encode(row.stringify() + "\n"))
  }
  @env.exit(status)
}
