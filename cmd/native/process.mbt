///|
// Only search absolute PATH entries. Bare names can also search the
// working directory on Windows, which may contain untrusted media.
let tool_paths : Map[String, String] = Map([])

///|
async fn find_tool(bin : String) -> String {
  guard bin is ("ffmpeg" | "ffprobe") else { raise Failure("Unknown tool") }
  if tool_paths.get(bin) is Some(found) {
    return found
  }
  let windows = @path.delimiter == ';'
  let file = if windows { bin + ".exe" } else { bin }
  let paths = @env.get_env_var("PATH").unwrap_or("")
  for entry in paths.split(@path.delimiter.to_string()) {
    let dir = @path.Path(
      if windows {
        entry.trim(chars="\"").to_owned()
      } else {
        entry.to_owned()
      },
    )
    if !dir.is_absolute() {
      continue
    }
    let candidate = (dir / @path.Path(file)).to_string()
    if (try @fs.can_execute(candidate) && @fs.kind(candidate) is Regular catch {
        _ => false
      }) {
      tool_paths[bin] = candidate
      return candidate
    }
  }
  raise Failure("\{bin} not found on PATH")
}

///|
// The task group kills and reaps the child on timeout, read failure or overflow.
// Discard diagnostics: FFmpeg can echo private paths, tags and unbounded data.
async fn run(
  bin : String,
  args : Array[String],
  limit~ : Int32 = 16777216,
  timeout_ms~ : Int32 = 180000,
  consume? : (BytesView) -> Unit raise,
) -> Bytes {
  guard !args.any(arg => arg.contains_char('\u0000')) else {
    raise Failure("NUL in argument")
  }
  let output = Buffer()
  let mut remaining = limit
  try
    @async.with_timeout(timeout_ms, error=Failure("\{bin} timed out")) <| () => {
      let tool = find_tool(bin)
      @async.with_task_group() <| group => {
        let child = @process.spawn(
          group,
          tool,
          args,
          stdin=Empty,
          stdout=Collect,
          stderr=Discard,
          no_console_window=true,
          cancel_handler=@process.hard_cancel(),
        )
        defer child.stdout.close()
        while child.stdout.peek() is Some(chunk) {
          guard chunk.length() <= remaining else {
            raise Failure("\{bin} output exceeds \{limit} bytes")
          }
          remaining -= chunk.length()
          match consume {
            Some(accept) => accept(chunk)
            None => output.write_bytesview(chunk)
          }
          child.stdout.drop_exactly(chunk.length())
        }
        let code = child.wait()
        guard code == 0 else {
          raise Failure("\{bin} exited with code \{code}")
        }
      }
    }
  catch {
    Failure(msg) => raise Failure(msg)
    _ => raise Failure("Failed to run \{bin}")
  }
  output.to_bytes()
}
