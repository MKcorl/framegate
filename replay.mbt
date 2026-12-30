///|
// Replay checks the writer's stored byte planes. The general audit API
// still accepts arbitrary, equally sized samples for non-CLI clients.
fn byte_plane(frame : Json, size : Int32) -> Bool {
  let samples = list(frame)
  samples.length() == size &&
  samples.all(fn(v) {
    v is Number(n, ..) && n >= 0.0 && n <= 255.0 && n.to_int().to_double() == n
  })
}

///|
fn scan_integer(scan : Json, key : String, low : Int32, high : Int32) -> Int32? {
  guard field(scan, key) is Number(n, ..) &&
    n >= low.to_double() &&
    n <= high.to_double() &&
    n.to_int().to_double() == n else {
    return None
  }
  Some(n.to_int())
}

///|
// Rounding locates the only possible byte sum. A candidate must still
// reproduce the exact stored value, with no tolerance.
fn exact_sum(value : Double, scale : Double) -> Int32? {
  guard value >= 0.0 && value <= 1.0 else { return None }
  let total = (value * scale + 0.5).to_int()
  if total.to_double() / scale == value {
    Some(total)
  } else {
    None
  }
}

///|
fn valid_scan_record(rules : RuleSet, data : Json) -> Bool {
  guard field(data, "probe") is Object(probe) else { return false }
  let scan = field(data, "scan")
  let frames = list(field(data, "frames"))
  if scan is Null {
    // A metadata-only or failed measurement has no frames. Quick mode
    // samples 3..5 planes. Full-size planes always require their trace.
    return !probe.contains("second_delta") &&
      (
        frames.is_empty() ||
        (
          frames.length() >= 3 &&
          frames.length() <= 5 &&
          frames.all(f => byte_plane(f, 576))
        )
      )
  }
  guard scan is Object(fields) &&
    scan_integer(scan, "count", 3, 2330) is Some(count) &&
    scan_integer(scan, "interior_index", 1, count - 2) is Some(_) &&
    scan_integer(scan, "longest_hold", 1, count) is Some(hold) &&
    scan_integer(scan, "hold_start", 0, count - hold) is Some(start) &&
    (hold > 1 || start == 0) &&
    fields.get("width") == Some(Json(160)) &&
    fields.get("height") == Some(Json(90)) &&
    frames.length() == 3 &&
    frames.all(f => byte_plane(f, 14400)) else {
    return false
  }
  // The first v1 writer had only the six witness fields. A subsequent
  // writer added four temporal statistics before runner-up support.
  let legacy = rules is LegacyV1 && !probe.contains("second_delta")
  if fields.length() == 6 {
    return legacy
  }
  let steps = count - 1
  guard fields.get("steps") == Some(Json(steps)) &&
    scan_integer(scan, "active_steps", 0, count - hold) is Some(active) &&
    field(scan, "step_p90") is Number(p90, ..) &&
    exact_sum(p90, 3672000.0) is Some(_) &&
    (p90 > 0.001) == (active > steps / 10) &&
    field(scan, "peak_tile") is Number(tile, ..) &&
    exact_sum(tile, 91800.0) is Some(_) else {
    return false
  }
  if fields.length() == 10 {
    return legacy
  }
  guard fields.length() == 11 &&
    fields.get("second_delta") is Some(Number(value, ..)) &&
    value >= 0.0 &&
    value <= 1.0 else {
    return false
  }
  let candidate = (value * 3672000.0 + 0.5).to_int()
  guard normalize_delta(rules, candidate.to_double(), 14400.0) == value else {
    return false
  }
  // The interior is maximal among *all* interior frames. The runner-up
  // lies between the two retained distances. If the last frame wins
  // or the witness contains every frame, it is determined exactly.
  guard gray_frame(frames[0]) is Some(first) &&
    gray_frame(frames[1]) is Some(middle) &&
    gray_frame(frames[2]) is Some(last) &&
    distance(rules, first, middle) is Some(mid) &&
    distance(rules, first, last) is Some(end) else {
    return false
  }
  if value > mid || value < (if mid < end { mid } else { end }) {
    return false
  }
  if count == 3 {
    !probe.contains("second_delta") &&
    value == (if mid < end { mid } else { end })
  } else {
    probe.get("second_delta") == Some(Json(value))
  }
}
