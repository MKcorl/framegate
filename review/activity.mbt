///|
/// Both arrays omit frame zero. Entry i measures frame i+1 against
/// frame zero and its immediate predecessor respectively.
pub(all) struct MotionTrace {
  from_first : Array[Int32]
  adjacent : Array[Int32]
}

///|
/// The earliest triple with a common active step and sufficient elapsed time.
/// Frame indices are zero-based. All indices and values are zero on a miss.
#derive(ToJson)
pub struct Activity {
  supported : Bool
  start : Int32
  step_end : Int32
  span_seconds : Double
  step320 : Int32
  step640 : Int32
}

///|
/// Activity can veto a run but must never promote a failed confirmation.
/// Callers must supply measurements of the same presentation.
pub fn MotionConfirmation::with_activity(
  self : MotionConfirmation,
  activity : Activity,
) -> MotionConfirmation {
  {
    ..self,
    confirmed: self.confirmed &&
    activity.supported &&
    activity.start + 2 < self.frames,
  }
}

///|
fn valid_trace(trace : MotionTrace, n : Int32, scale : Int32) -> Bool {
  guard trace.from_first.length() == n && trace.adjacent.length() == n else {
    return false
  }
  let mut last = 0
  for i, v in trace.from_first {
    let step = trace.adjacent[i]
    // Triangle inequalities also require the two frame-one SADs to match.
    guard v >= 0 &&
      v <= scale &&
      step >= (v - last).abs() &&
      step <= scale &&
      step <= v + last else {
      return false
    }
    last = v
  }
  true
}

///|
/// An additional check for motion confirmation, never a standalone pass.
/// Supply strictly increasing presentation times for every frame including
/// frame zero. Invalid inputs return None. The temporal activity floor is
/// strict, while the contractual motion threshold and time span are inclusive.
pub fn check_activity(
  small : MotionTrace,
  large : MotionTrace,
  pts_seconds : Array[Double],
  fps : Double,
  motion_min : Double,
) -> Activity? {
  let n = pts_seconds.length() - 1
  guard n >= 2 &&
    n < 2330 &&
    fps.is_finite() &&
    fps > 0.0 &&
    motion_min > 0.0 &&
    motion_min <= 1.0 &&
    valid_trace(small, n, 14688000) &&
    valid_trace(large, n, 58752000) else {
    return None
  }
  for i, t in pts_seconds {
    guard t.is_finite() && (i == 0 || t > pts_seconds[i - 1]) else {
      return None
    }
  }
  let mut run = 0
  for i, a in small.from_first {
    if a.to_double() / 14688000.0 < motion_min ||
      large.from_first[i].to_double() / 58752000.0 < motion_min {
      run = 0
      continue
    }
    run += 1
    if run >= 3 {
      let span = pts_seconds[i + 1] - pts_seconds[i - 1]
      guard span.is_finite() && (span * fps).is_finite() else { return None }
      if span * fps >= 1.0 {
        for j in (i - 1)..<(i + 1) {
          if small.adjacent[j] > 14688 && large.adjacent[j] > 58752 {
            return Some({
              supported: true,
              start: i - 1,
              step_end: j + 1,
              span_seconds: span,
              step320: small.adjacent[j],
              step640: large.adjacent[j],
            })
          }
        }
      }
    }
  }
  Some({
    supported: false,
    start: 0,
    step_end: 0,
    span_seconds: 0.0,
    step320: 0,
    step640: 0,
  })
}
