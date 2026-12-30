///|
// FrameGate checks a deliberately bounded ffprobe + sampled-frame evidence contract.

///|
/// Missing information is never treated as a passed requirement.
#derive(FromJson, ToJson)
pub(all) struct Profile {
  name : String
  width : Int32
  height : Int32
  fps : Double
  duration_min : Double
  duration_max : Double
  max_bytes : Double
  video_codec : String
  pixel_format : String
  audio_policy : String
  motion_min : Double
  seam_max : Double
}

///|
#derive(ToJson)
pub(all) struct Finding {
  code : String
  detail : String
  level : String
}

///|
#derive(ToJson)
pub(all) struct Report {
  profile : String
  passed : Bool
  findings : Array[Finding]
  motion_delta : Double?
  seam_delta : Double?
}

///|
pub fn loop_profile() -> Profile {
  {
    name: "kv-loop-1080p",
    width: 1920,
    height: 1080,
    fps: 30.0,
    duration_min: 9.95,
    duration_max: 10.05,
    max_bytes: 100000000.0,
    video_codec: "h264",
    pixel_format: "yuv420p",
    audio_policy: "forbid",
    motion_min: 0.050,
    seam_max: 0.015,
  }
}

///|
pub fn vertical_profile() -> Profile {
  {
    name: "vertical-ad-1080p",
    width: 1080,
    height: 1920,
    fps: 30.0,
    duration_min: 15.0,
    duration_max: 60.05,
    max_bytes: 200000000.0,
    video_codec: "h264",
    pixel_format: "yuv420p",
    audio_policy: "require",
    motion_min: 0.0,
    seam_max: 0.0,
  }
}

///|

///|
pub fn stock_profile() -> Profile {
  {
    name: "stock-loop-4k",
    width: 3840,
    height: 2160,
    fps: 30.0,
    duration_min: 9.95,
    duration_max: 30.05,
    max_bytes: 500000000.0,
    video_codec: "h264",
    pixel_format: "yuv420p",
    audio_policy: "forbid",
    motion_min: 0.030,
    seam_max: 0.025,
  }
}

///|
fn field(j : Json, key : String) -> Json {
  match j {
    Object(m) => m.get(key).unwrap_or(Json::null())
    _ => Json::null()
  }
}

///|
fn str(j : Json) -> String {
  match j {
    String(s) => s
    _ => ""
  }
}

///|
fn positive_num(j : Json) -> Double? {
  let raw = match j {
    Number(n, ..) => Some(n)
    String(s) => Some(@string.parse_double(s[:])) catch { _ => None }
    _ => None
  }
  match raw {
    Some(n) if n.is_finite() && n > 0.0 => Some(n)
    _ => None
  }
}

///|
fn rational(j : Json) -> Double? {
  let s = str(j)
  match s.split_once("/") {
    Some((a, b)) => {
      let n = @string.parse_double(a) catch { _ => 0.0 }
      let d = @string.parse_double(b) catch { _ => 0.0 }
      if n.is_finite() && d.is_finite() && n > 0.0 && d > 0.0 {
        Some(n / d)
      } else {
        None
      }
    }
    None => positive_num(j)
  }
}

///|
fn error(out : Array[Finding], code : String, detail : String) -> Unit {
  out.push({ code, detail, level: "error", })
}

///|
fn warning(out : Array[Finding], code : String, detail : String) -> Unit {
  out.push({ code, detail, level: "warning", })
}

///|
fn verify_number(
  out : Array[Finding],
  code : String,
  j : Json,
  min : Double,
  max : Double,
) -> Unit {
  match positive_num(j) {
    Some(n) if n >= min && n <= max => ()
    Some(n) => error(out, code, "Measured \{n}; required [\{min}, \{max}]")
    None => error(out, code, "Missing or invalid measurement")
  }
}

///|
fn verify_text(
  out : Array[Finding],
  code : String,
  j : Json,
  expected : String,
) -> Unit {
  let s = str(j)
  if s != expected {
    error(out, code, "Measured '\{s}'; required '\{expected}'")
  }
}

///|
fn list(j : Json) -> Array[Json] {
  match j {
    Array(a) => a
    _ => []
  }
}

///|
// Frame evidence is a bounded array of same-size grayscale samples in [0,255].
// The mean absolute difference is normalized by 255. Missing/invalid samples fail closed.
fn gray_frame(j : Json) -> Array[Double]? {
  match j {
    Array(a) if a.length() > 0 && a.length() <= 14400 => {
      let r = []
      for v in a {
        match v {
          Number(n, ..) if n.is_finite() && n >= 0.0 && n <= 255.0 => r.push(n)
          _ => return None
        }
      }
      Some(r)
    }
    _ => None
  }
}

///|
priv enum RuleSet {
  LegacyV1
  CurrentV2
}

///|
/// Writers bind the stored report and its input to this rule version.
pub fn evidence_version() -> Int32 {
  2
}

///|
fn distance(rules : RuleSet, a : Array[Double], b : Array[Double]) -> Double? {
  if a.length() != b.length() || a.length() == 0 {
    return None
  }
  let mut s = 0.0
  for i in 0..<a.length() {
    s = s + (a[i] - b[i]).abs()
  }
  // For byte evidence, both operands of the final division are exact.
  // Preserve the original two roundings solely to reproduce v1 reports.
  Some(normalize_delta(rules, s, a.length().to_double()))
}

///|
fn normalize_delta(rules : RuleSet, sum : Double, pixels : Double) -> Double {
  match rules {
    LegacyV1 => sum / pixels / 255.0
    CurrentV2 => sum / (pixels * 255.0)
  }
}

///|
fn analyze_frames(
  rules : RuleSet,
  frames : Json,
  p : Profile,
  out : Array[Finding],
) -> (Double?, Double?) {
  if p.motion_min <= 0.0 && p.seam_max <= 0.0 {
    return (None, None)
  }
  let raw = list(frames)
  if raw.length() < 3 || raw.length() > 16 {
    error(
      out, "frame.evidence", "Require 3–16 ordered frames, including first and last decoded frames",
    )
    return (None, None)
  }
  let valid : Array[Array[Double]] = []
  for j in raw {
    match gray_frame(j) {
      Some(f) => valid.push(f)
      None => {
        error(
          out, "frame.evidence", "Malformed sample; use same-size decoded grayscale frames",
        )
        return (None, None)
      }
    }
  }
  let first = valid[0]
  let mut peak = 0.0
  for f in valid {
    match distance(rules, first, f) {
      Some(d) => if d > peak { peak = d }
      None => {
        error(out, "frame.evidence", "Frame dimensions differ")
        return (None, None)
      }
    }
  }
  let seam = distance(rules, first, valid[valid.length() - 1]).unwrap_or(1.0)
  if p.motion_min > 0.0 && peak < p.motion_min {
    error(out, "frame.motion", "Sampled motion too weak: \{peak}")
  }
  if p.seam_max > 0.0 && seam > p.seam_max {
    error(out, "frame.seam", "First/last difference exceeds threshold: \{seam}")
  }
  warning(
    out, "frame.limit", "Sparse luma samples do not prove seamless playback or subjective quality; inspect the actual video.",
  )
  (Some(peak), Some(seam))
}

///|
fn upright(angle : Json) -> Bool {
  let degrees = match angle {
    Null => return true
    Number(n, ..) => n
    String(s) => @string.parse_double(s[:]) catch { _ => return false }
    _ => return false
  }
  degrees.is_finite() && degrees % 360.0 == 0.0
}

///|
pub fn audit(probe : Json, frames : Json, p : Profile) -> Report {
  audit_version(CurrentV2, probe, frames, p)
}

///|
fn valid_limits(p : Profile) -> Bool {
  p.motion_min.is_finite() &&
  p.seam_max.is_finite() &&
  p.motion_min >= 0.0 &&
  p.motion_min <= 1.0 &&
  p.seam_max >= 0.0 &&
  p.seam_max <= 1.0
}

///|
/// Evaluate only the visual portion of a profile using an analyze_gray
/// witness and its runner-up. No container, track or decode checks are made.
/// This partial check requires at least one enabled visual rule.
pub fn audit_motion(
  frames : Json,
  second_delta : Double,
  p : Profile,
) -> Report {
  let out : Array[Finding] = []
  if !valid_limits(p) ||
    p.name.trim().length() == 0 ||
    (p.motion_min == 0.0 && p.seam_max == 0.0) {
    error(
      out, "profile.invalid", "Expected a named profile with valid, enabled visual limits",
    )
    return {
      profile: p.name,
      passed: false,
      findings: out,
      motion_delta: None,
      seam_delta: None,
    }
  }
  if !second_delta.is_finite() || second_delta < 0.0 || second_delta > 1.0 {
    error(out, "frame.evidence", "Invalid second-largest frame delta")
    return {
      profile: p.name,
      passed: false,
      findings: out,
      motion_delta: None,
      seam_delta: None,
    }
  }
  finish_frames(
    CurrentV2,
    { "second_delta": Json(second_delta) },
    frames,
    p,
    out,
  )
}

///|
fn audit_version(
  rules : RuleSet,
  probe : Json,
  frames : Json,
  p : Profile,
) -> Report {
  let out : Array[Finding] = []
  if p.name.trim().length() == 0 ||
    p.video_codec.trim().length() == 0 ||
    p.video_codec == "unknown" ||
    p.pixel_format.trim().length() == 0 ||
    p.pixel_format == "unknown" ||
    p.width <= 0 ||
    p.height <= 0 ||
    !p.fps.is_finite() ||
    p.fps <= 0.0 ||
    !p.duration_min.is_finite() ||
    !p.duration_max.is_finite() ||
    p.duration_min <= 0.0 ||
    p.duration_min > p.duration_max ||
    !p.max_bytes.is_finite() ||
    p.max_bytes <= 0.0 ||
    !valid_limits(p) ||
    (
      p.audio_policy != "forbid" &&
      p.audio_policy != "require" &&
      p.audio_policy != "allow"
    ) {
    error(
      out, "profile.invalid", "Invalid profile name, codec, pixel format, dimensions, range, threshold or audio policy",
    )
    return {
      profile: p.name,
      passed: false,
      findings: out,
      motion_delta: None,
      seam_delta: None,
    }
  }
  let streams = list(field(probe, "streams"))
  let video : Array[Json] = []
  let mut audio = 0
  for stream in streams {
    match str(field(stream, "codec_type")) {
      "video" =>
        match field(field(stream, "disposition"), "attached_pic") {
          Number(n, ..) if n == 1.0 =>
            warning(
              out, "video.cover_art", "Attached artwork is not a playable video track",
            )
          _ => video.push(stream)
        }
      "audio" => audio = audio + 1
      _ => ()
    }
  }
  if video.length() != 1 {
    error(
      out,
      "video.count",
      "Expected exactly one video stream; found \{video.length()}",
    )
  }
  if p.audio_policy == "forbid" && audio > 0 {
    error(out, "audio.forbidden", "Audio stream present")
  }
  if p.audio_policy == "require" && audio == 0 {
    error(out, "audio.required", "No audio stream")
  }
  // A declared audio track is insufficient when delivery requires playable audio.
  if p.audio_policy == "require" {
    for stream in streams {
      if str(field(stream, "codec_type")) == "audio" {
        let codec = str(field(stream, "codec_name"))
        if codec == "" || codec == "unknown" {
          error(out, "audio.codec", "Missing or unknown audio codec")
        }
        match positive_num(field(stream, "channels")) {
          Some(n) if n == n.floor() => ()
          _ => error(out, "audio.channels", "Missing or invalid channel count")
        }
        match positive_num(field(stream, "sample_rate")) {
          Some(n) if n == n.floor() => ()
          _ => error(out, "audio.sample_rate", "Missing or invalid sample rate")
        }
      }
    }
  }
  let format = field(probe, "format")
  verify_number(
    out,
    "format.duration",
    field(format, "duration"),
    p.duration_min,
    p.duration_max,
  )
  verify_number(out, "format.size", field(format, "size"), 1.0, p.max_bytes)
  if video.length() == 1 {
    let v = video[0]
    // A long audio track can mask a short picture in format.duration.
    // Legacy probes omit this key. New collectors send null if unmeasurable.
    if v is Object(fields) && fields.contains("duration") {
      verify_number(
        out,
        "video.duration",
        field(v, "duration"),
        p.duration_min,
        p.duration_max,
      )
    }
    if v is Object(items) && items.contains("packet_duration") {
      verify_number(
        out,
        "video.packet_duration",
        field(v, "packet_duration"),
        p.duration_min,
        p.duration_max,
      )
    }
    // Truncation exactly on a packet boundary can end with decoder status 0.
    // Compare actual counts only to explicit declarations, never duration * fps.
    if v is Object(fields) && fields.contains("frame_count") {
      let counts = field(v, "frame_count")
      let discarded = positive_num(field(counts, "discarded")).unwrap_or(0.0)
      let packets = positive_num(field(counts, "packets")).unwrap_or(0.0)
      match
        (
          positive_num(field(counts, "declared")),
          positive_num(field(counts, "decoded")),
        ) {
        (Some(a), Some(b)) if a == b && a == a.floor() => ()
        (Some(a), Some(b)) if a == packets &&
          a == b + discarded &&
          b == b.floor() &&
          discarded == discarded.floor() => ()
        (Some(a), Some(b)) =>
          error(out, "video.frame_count", "Declared \{a} frames; decoded \{b}")
        _ => error(out, "video.frame_count", "Missing or invalid frame count")
      }
    }
    verify_number(
      out,
      "video.width",
      field(v, "width"),
      p.width.to_double(),
      p.width.to_double(),
    )
    verify_number(
      out,
      "video.height",
      field(v, "height"),
      p.height.to_double(),
      p.height.to_double(),
    )
    verify_text(out, "video.codec", field(v, "codec_name"), p.video_codec)
    verify_text(out, "video.pix_fmt", field(v, "pix_fmt"), p.pixel_format)
    let sar = str(field(v, "sample_aspect_ratio"))
    // A coded width and height can still display at the wrong aspect ratio.
    if sar == "" || sar == "N/A" || sar == "0:1" {
      warning(out, "video.sar_unknown", "Pixel aspect ratio not declared")
    } else {
      match sar.split_once(":") {
        Some((a, b)) => {
          let n = @string.parse_double(a) catch { _ => 0.0 }
          let d = @string.parse_double(b) catch { _ => 0.0 }
          if !n.is_finite() || !d.is_finite() || n <= 0.0 || d <= 0.0 || n != d {
            error(
              out,
              "video.sar",
              "Delivery requires square pixels; measured \{sar}",
            )
          }
        }
        None => error(out, "video.sar", "Invalid pixel aspect ratio")
      }
    }
    match rational(field(v, "avg_frame_rate")) {
      Some(f) if f >= p.fps - 0.001 && f <= p.fps + 0.001 => ()
      Some(f) =>
        error(out, "video.fps", "Average frame rate \{f}; expected \{p.fps}")
      None => error(out, "video.fps", "Missing or invalid average frame rate")
    }
    match
      (rational(field(v, "avg_frame_rate")), rational(field(v, "r_frame_rate"))) {
      (Some(a), Some(b)) if (a - b).abs() > 0.01 =>
        warning(
          out, "video.vfr", "Average and nominal rates disagree; variable rate possible",
        )
      _ => ()
    }
    if !upright(field(field(v, "tags"), "rotate")) ||
      list(field(v, "side_data_list")).any(fn(side) {
        !upright(field(side, "rotation"))
      }) {
      error(out, "video.rotation", "Invalid rotation or nonzero display angle")
    }
  }
  finish_frames(rules, probe, frames, p, out)
}

///|
fn finish_frames(
  rules : RuleSet,
  probe : Json,
  frames : Json,
  p : Profile,
  out : Array[Finding],
) -> Report {
  let (motion, seam) = analyze_frames(rules, frames, p, out)
  // One flash can supply the entire peak. Legacy evidence has no runner-up.
  if probe is Object(fields) &&
    fields.contains("second_delta") &&
    motion is Some(peak) {
    let check_isolated = p.motion_min > 0.0 && peak >= p.motion_min
    match field(probe, "second_delta") {
      _ if rules is LegacyV1 && !check_isolated => ()
      Number(d, ..) if d >= 0.0 &&
        d <= peak &&
        (!check_isolated || d >= p.motion_min) => ()
      Number(d, ..) if check_isolated && d >= 0.0 && d < p.motion_min =>
        error(
          out,
          "frame.isolated",
          "Only one frame reaches the motion threshold; second delta \{d}",
        )
      _ => error(out, "frame.evidence", "Invalid second-largest frame delta")
    }
  }
  let mut passed = true
  for f in out {
    if f.level == "error" {
      passed = false
    }
  }
  {
    profile: p.name,
    passed,
    findings: out,
    motion_delta: motion,
    seam_delta: seam,
  }
}

///|
/// Decode either a built-in contract name or the complete custom object.
/// Semantic constraints are checked by audit, also for typed callers.
pub fn parse_profile(value : Json) -> Profile? {
  match value {
    String("kv-loop-1080p") => Some(loop_profile())
    String("vertical-ad-1080p") => Some(vertical_profile())
    String("stock-loop-4k") => Some(stock_profile())
    Object(_) as p => Some(@json.from_json(p)) catch { _ => None }
    _ => None
  }
}

///|
pub fn audit_json(text : String) -> String {
  audit_version_json(CurrentV2, text)
}

///|
// The runner-up frame itself is not saved. It must be a possible integer
// sum for this writer and its two copies must agree. Rounding reconstructs
// the candidate numerator only. The final comparison is exact.
fn valid_scan_record(rules : RuleSet, data : Json) -> Bool {
  guard field(data, "probe") is Object(probe) else { return false }
  let scan = field(data, "scan")
  if scan is Null {
    return !probe.contains("second_delta")
  }
  guard scan is Object(fields) else { return false }
  // Earlier v1 writers did not necessarily emit a runner-up.
  if rules is LegacyV1 &&
    !fields.contains("second_delta") &&
    !probe.contains("second_delta") {
    return true
  }
  guard fields.get("count") is Some(Number(count, ..)) &&
    count >= 3.0 &&
    count <= 2330.0 &&
    count == count.to_int().to_double() &&
    fields.get("steps") == Some(Json(count - 1.0)) &&
    fields.get("width") == Some(Json(160)) &&
    fields.get("height") == Some(Json(90)) &&
    fields.get("second_delta") is Some(Number(value, ..)) &&
    value >= 0.0 &&
    value <= 1.0 else {
    return false
  }
  let frames = list(field(data, "frames"))
  guard frames.length() == 3 && frames.all(f => list(f).length() == 14400) else {
    return false
  }
  let candidate = (value * 3672000.0 + 0.5).to_int()
  guard normalize_delta(rules, candidate.to_double(), 14400.0) == value else {
    return false
  }
  if count >= 4.0 {
    probe.get("second_delta") == Some(Json(value))
  } else {
    !probe.contains("second_delta")
  }
}

///|
/// Recompute an archived decision with its original rules. No version fallback.
/// Readers must separately check ordering, digest and the entire stored report.
pub fn replay_report(version : Json, data : Json) -> Json? {
  let rules = match version {
    Number(v, ..) if v == 1.0 => LegacyV1
    Number(v, ..) if v == 2.0 => CurrentV2
    _ => return None
  }
  guard data is Object(fields) &&
    fields.contains("profile") &&
    fields.get("probe") is Some(Object(_)) &&
    fields.get("frames") is Some(Array(_)) &&
    valid_scan_record(rules, data) else {
    return None
  }
  let decision = audit_version_json(rules, data.stringify())
  Some(@json.parse(decision[:])) catch {
    _ => None
  }
}

///|
fn audit_version_json(rules : RuleSet, text : String) -> String {
  if text.length() > 2_000_000 {
    return "{\"passed\":false,\"findings\":[{\"code\":\"input.too_large\",\"level\":\"error\",\"detail\":\"Input exceeds 2M code units\"}]}"
  }
  let inp = @json.parse(text[:], reject_duplicate_keys=true) catch {
    _ =>
      return "{\"passed\":false,\"findings\":[{\"code\":\"input.invalid\",\"level\":\"error\",\"detail\":\"Invalid JSON\"}]}"
  }
  let value = field(inp, "profile")
  guard parse_profile(value) is Some(profile) else {
    if value is Object(_) {
      return "{\"passed\":false,\"findings\":[{\"code\":\"profile.invalid\",\"level\":\"error\",\"detail\":\"Malformed custom profile\"}]}"
    }
    return "{\"passed\":false,\"findings\":[{\"code\":\"profile.unknown\",\"level\":\"error\",\"detail\":\"Unknown profile\"}]}"
  }
  let r = audit_version(
    rules,
    field(inp, "probe"),
    field(inp, "frames"),
    profile,
  )
  Json(r).stringify(indent=2)
}
