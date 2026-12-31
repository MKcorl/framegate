///|
/// An aggregate of the decisions actually recorded by the two guard modes.
/// Restored rows are part of allow. Errors can accompany reject or unassessed.
/// These are operational totals, not accuracy or replay evidence.
#derive(Eq, Debug, ToJson)
pub struct GuardSummary {
  total : Int32
  allow : Int32
  review : Int32
  reject : Int32
  unassessed : Int32
  restored : Int32
  errors : Int32
}

///|
pub fn GuardSummary::empty() -> GuardSummary {
  {
    total: 0,
    allow: 0,
    review: 0,
    reject: 0,
    unassessed: 0,
    restored: 0,
    errors: 0,
  }
}

///|
/// A structurally consistent report. There is no cryptographic binding to the
/// original clip. Do not use this as authentication or as a new QC decision.
pub struct Disposition {
  file : String
  action : @review.Handoff
  restored : Bool
  has_error : Bool
}

///|
fn prop(j : Json, key : String) -> Json {
  match j {
    Object(fields) => fields.get(key).unwrap_or(@json.null)
    _ => @json.null
  }
}

///|
fn endpoint(j : Json, scale : Double) -> Double? {
  guard prop(j, "sad") is Number(value, ..) &&
    value >= 0.0 &&
    value <= scale &&
    value.trunc() == value &&
    prop(j, "denominator") == Json(scale) &&
    prop(j, "delta") == Json(value / scale) else {
    return None
  }
  Some(value / scale)
}

///|
fn restoration(fields : Map[String, Json], limit : Double) -> Bool {
  guard fields.get("motion") is Some(motion) &&
    fields.get("activity") is Some(activity) &&
    prop(motion, "confirmed") is True &&
    prop(activity, "supported") is True &&
    prop(motion, "frames") is Number(n, ..) &&
    n >= 4 &&
    n <= 2330 &&
    n.trunc() == n &&
    prop(prop(fields["audit"], "scan"), "count") == Json(n) &&
    prop(motion, "joint_longest") is Number(length, ..) &&
    length.trunc() == length &&
    length >= 3 &&
    length < n &&
    prop(motion, "joint_start") is Number(first, ..) &&
    first.trunc() == first &&
    first >= 1 &&
    first + length <= n &&
    prop(motion, "motion_min") is Number(floor, ..) &&
    floor > 0 &&
    floor <= 1 &&
    prop(activity, "start") is Number(start, ..) &&
    start.trunc() == start &&
    start >= 1 &&
    start + 2 < n &&
    prop(activity, "step_end") is Number(step, ..) &&
    (step == start + 1 || step == start + 2) &&
    prop(activity, "span_seconds") is Number(span, ..) &&
    span.is_finite() &&
    span > 0 &&
    prop(motion, "at320") is Object(at320) &&
    at320.get("seam") == Some(prop(prop(fields["review"], "at320"), "sad")) else {
    return false
  }
  for
    (tag, key, scale) in [
      ("at320", "step320", 14688000.0),
      ("at640", "step640", 58752000.0),
    ] {
    let run = prop(motion, tag)
    guard prop(run, "longest") is Number(longest, ..) &&
      longest.trunc() == longest &&
      longest >= length &&
      longest < n &&
      prop(run, "peak") is Number(peak, ..) &&
      prop(run, "second") is Number(second, ..) &&
      peak.trunc() == peak &&
      second.trunc() == second &&
      peak <= scale &&
      peak >= second &&
      second / scale >= floor &&
      prop(run, "seam") is Number(seam, ..) &&
      seam >= 0 &&
      seam.trunc() == seam &&
      seam / scale <= limit &&
      prop(activity, key) is Number(change, ..) &&
      change.trunc() == change &&
      change / scale > 0.001 &&
      change <= scale else {
      return false
    }
  }
  true
}

///|
/// Check strict-mode handoff fields and their relation to the recorded audit.
/// Measurements are not reconstructed. The original report can still show a
/// motion failure on a restored pass. Only the top-level action is tallied.
pub fn disposition(row : Json) -> Disposition? {
  guard row is Object(fields) &&
    fields.get("schema") is Some(String(schema)) &&
    schema is ("framegate.guard.v1" | "framegate.motion.v1") &&
    fields.get("file") is Some(String(file)) &&
    file != "" &&
    fields.get("replayable") is Some(False) &&
    fields.get("strict") is Some(True) else {
    return None
  }
  let action : @review.Handoff = match fields.get("action") {
    Some(String("allow")) => Allow
    Some(String("reject")) => Reject
    Some(String("review")) => Review
    Some(String("unassessed")) => Unassessed
    _ => return None
  }
  guard fields.get("passed") == Some(Json(action == Allow)) else { return None }
  let has_error = match fields.get("error") {
    None => false
    Some(String(message)) if !message.trim().is_empty() => true
    _ => return None
  }
  let outcome = Disposition::{ file, action, has_error, restored: false, }
  let proof = fields.contains("motion") || fields.contains("activity")
  if has_error && (action == Allow || action == Review || proof) {
    return None
  }
  if action == Unassessed {
    return if has_error { Some(outcome) } else { None }
  }
  guard fields.get("audit") is Some(audit) &&
    prop(audit, "file") == Json(file) &&
    prop(audit, "profile") is String(profile) &&
    !profile.trim().is_empty() &&
    prop(audit, "passed") is (True | False) &&
    prop(audit, "findings") is Array(findings) else {
    return None
  }
  let accepted = prop(audit, "passed") is True
  let mut failed = false
  let mut only_motion = true
  for f in findings {
    guard prop(f, "code") is String(code) && code != "" else { return None }
    match prop(f, "level") {
      String("error") => {
        failed = true
        if code != "frame.motion" && code != "frame.isolated" {
          only_motion = false
        }
      }
      String("warning") => ()
      _ => return None
    }
  }
  if failed == accepted {
    return None
  }
  if has_error {
    return if failed && action == Reject { Some(outcome) } else { None }
  }
  guard fields.get("review") is Some(check) &&
    prop(prop(audit, "scan"), "count") is Number(count, ..) &&
    count >= 3 &&
    count <= 2330 &&
    count.trunc() == count &&
    prop(check, "seam_max") is Number(limit, ..) &&
    limit > 0 &&
    limit <= 1 &&
    endpoint(prop(check, "at160"), 3672000.0) is Some(lo) &&
    endpoint(prop(check, "at320"), 14688000.0) is Some(hi) &&
    prop(audit, "seam_delta") == Json(lo) else {
    return None
  }
  let direction = match (lo <= limit, hi <= limit) {
    (true, true) => "both_within"
    (false, false) => "both_above"
    (true, false) => "above320_only"
    (false, true) => "above160_only"
  }
  guard prop(check, "direction") == Json(direction) &&
    prop(check, "disagree") == Json((lo <= limit) != (hi <= limit)) else {
    return None
  }
  if accepted {
    guard !proof &&
      lo <= limit &&
      action == (if hi <= limit { Allow } else { Review }) else {
      return None
    }
    return Some(outcome)
  }
  if proof {
    guard schema == "framegate.motion.v1" &&
      only_motion &&
      direction == "both_within" &&
      fields.get("motion") is Some(motion) &&
      prop(motion, "confirmed") == Json(action == Allow) else {
      return None
    }
    if action == Allow {
      guard restoration(fields, limit) else { return None }
      return Some({ ..outcome, restored: true, })
    }
    if fields.contains("activity") &&
      prop(fields["activity"], "supported") != Json(false) {
      return None
    }
  }
  if action == Reject {
    Some(outcome)
  } else {
    None
  }
}

///|
fn bit(v : Bool) -> Int32 {
  if v {
    1
  } else {
    0
  }
}

///|
/// Fold one row without retaining filenames. Unknown actions, a contradictory
/// top-level pass and counter overflow all invalidate the result.
pub fn GuardSummary::add(self : GuardSummary, row : Json) -> GuardSummary? {
  guard self.total < 2147483647 && disposition(row) is Some(entry) else {
    return None
  }
  Some({
    total: self.total + 1,
    allow: self.allow + bit(entry.action == Allow),
    review: self.review + bit(entry.action == Review),
    reject: self.reject + bit(entry.action == Reject),
    unassessed: self.unassessed + bit(entry.action == Unassessed),
    restored: self.restored + bit(entry.restored),
    errors: self.errors + bit(entry.has_error),
  })
}

///|
/// Parse one physical JSONL record, rejecting ambiguous duplicate keys.
pub fn GuardSummary::add_line(
  self : GuardSummary,
  line : StringView,
) -> GuardSummary? {
  guard line.length() <= 4000000 else { return None }
  let row = @json.parse(line, reject_duplicate_keys=true) catch {
    _ => return None
  }
  self.add(row)
}
