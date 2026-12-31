///|
/// Only a genuine motion-only refusal may enter this path. Unknown finding
/// levels, additional contract errors and incomplete visual evidence veto it.
fn motion_only(audit : @lib.Report) -> Bool {
  guard !audit.passed &&
    audit.motion_delta is Some(_) &&
    audit.seam_delta is Some(_) else {
    return false
  }
  let mut seen = false
  for finding in audit.findings {
    if finding.level == "error" &&
      finding.code is ("frame.motion" | "frame.isolated") {
      seen = true
    } else if finding.level != "warning" {
      return false
    }
  }
  seen
}

///|
/// Consume raw chunks without buffering hundreds of MiB of video.
/// One frame is assembled at a time. Retain first and previous planes for
/// SAD, and compare both 320 endpoints against the strict decode.
async fn fine_scores(
  file : String,
  pair : VerifiedEndpoints,
  width : Int32,
) -> @review.MotionTrace {
  guard (width == 320 || width == 640) && pair.count >= 3 && pair.count <= 2330 else {
    fail("Invalid motion geometry")
  }
  let height = width * 9 / 16
  let size = width * height
  let filter = "scale=\{width}:\{height}:flags=area,format=gray"
  let scores : Array[Int32] = []
  let steps : Array[Int32] = []
  let buffer = Buffer()
  let mut first = b""
  let mut previous = b""
  let mut index = 0
  fn consume(data : BytesView) -> Unit raise {
    let mut offset = 0
    while offset < data.length() {
      let n = (size - buffer.length()).min(data.length() - offset)
      buffer.write_bytesview(data[offset:offset + n])
      offset += n
      if buffer.length() == size {
        let plane = buffer.to_bytes()
        buffer.reset()
        if width == 320 &&
          (
            (index == 0 && plane != pair.first) ||
            (index == pair.count - 1 && plane != pair.last)
          ) {
          fail("Changed endpoints during motion confirmation")
        }
        if index == 0 {
          first = plane
        } else {
          guard @review.motion_sad(first, plane) is Some(sad) else {
            fail("Invalid motion frame")
          }
          scores.push(sad)
          guard @review.motion_sad(previous, plane) is Some(step) else {
            fail("Invalid adjacent frame")
          }
          steps.push(step)
        }
        previous = plane
        index += 1
      }
    }
  }
  ignore(
    run(
      "ffmpeg",
      [
        "-v",
        "error",
        "-xerror",
        ..local_input,
        "-i",
        file,
        "-map",
        "0:\{pair.index}",
        "-vf",
        filter,
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-",
      ],
      limit=size * pair.count,
      consume~,
    ),
  )
  guard index == pair.count && buffer.is_empty() else {
    fail("Incomplete motion confirmation")
  }
  { from_first: scores, adjacent: steps, }
}

///|
/// Use decoded presentation timestamps. Packet order can differ and
/// neither nominal nor average frame rate proves actual spacing.
async fn frame_times(
  file : String,
  pair : VerifiedEndpoints,
) -> @review.PresentationClock {
  let data = probe_json([
    "-select_streams",
    pair.index.to_string(),
    "-show_entries",
    "frame=pts:stream=time_base",
    "-of",
    "json",
    file,
  ])
  guard get(data, "frames") is Array(frames) && frames.length() == pair.count else {
    fail("Incomplete presentation timestamps")
  }
  guard get(data, "streams") is Array([track]) &&
    get(track, "time_base") is String(base) &&
    base.split_once("/") is Some((a, b)) else {
    fail("Invalid stream time base")
  }
  let num = @string.parse_double(a) catch {
    _ => fail("Invalid time numerator")
  }
  let den = @string.parse_double(b) catch {
    _ => fail("Invalid time denominator")
  }
  let times : Array[Double] = []
  for frame in frames {
    guard get(frame, "pts") is Number(t, ..) else {
      fail("Missing frame timestamp")
    }
    times.push(t)
  }
  { pts: times, num, den, }
}

///|
async fn confirm_file(
  file : String,
  pair : VerifiedEndpoints,
  minimum : Double,
  fps : Double,
) -> (@review.MotionConfirmation, @review.Activity?) {
  let fine = fine_scores(file, pair, 320)
  let detail = fine_scores(file, pair, 640)
  guard pair.comparison.confirm_motion(
      fine.from_first,
      detail.from_first,
      minimum,
    )
    is Some(proof) else {
    fail("Inconsistent motion confirmation")
  }
  guard proof.confirmed else { return (proof, None) }
  let pts = frame_times(file, pair)
  guard @review.check_activity(fine, detail, pts, fps, minimum)
    is Some(activity) else {
    fail("Invalid activity or presentation timestamps")
  }
  (proof.with_activity(activity), Some(activity))
}
