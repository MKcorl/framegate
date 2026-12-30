///|
async test "ffprobe output limit cancels the producer and the next probe works" {
  // 60,000 synthetic frames. No source asset, huge file or shell required.
  let message = try {
    ignore(
      run("ffprobe", [
        "-v", "error", "-f", "lavfi", "-i", "color=s=16x16:r=30:d=2000", "-show_frames",
        "-of", "json",
      ]),
    )
    "unexpected success"
  } catch {
    Failure(msg) => msg
    e => raise e
  }
  assert_eq(message, "ffprobe output exceeds 16777216 bytes")
  assert_true(run("ffprobe", ["-version"]).length() > 0)
}

///|
async test "a timed out media child does not block the next invocation" {
  // Exercise the production timeout and hard cancellation at a shorter deadline.
  let message = try {
    ignore(
      run(
        "ffmpeg",
        [
          "-v", "error", "-re", "-f", "lavfi", "-i", "color=s=16x16:r=30:d=10", "-f",
          "null", "-",
        ],
        timeout_ms=350,
      ),
    )
    "unexpected success"
  } catch {
    Failure(msg) => msg
    e => raise e
  }
  assert_eq(message, "ffmpeg timed out")
  assert_true(run("ffmpeg", ["-version"]).length() > 0)
}
