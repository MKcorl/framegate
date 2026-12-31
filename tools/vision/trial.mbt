///|
/// A deliberately simple comparator. A change in the spatial mean can
/// reflect an object entering the frame as easily as a change in exposure.
fn mean_reversal(raw : Bytes) -> Bool {
  let mut last = 0
  let mut sign = 0
  for f in 0..<(raw.length() / 14400) {
    let mut sum = 0
    for i in (f * 14400)..<((f + 1) * 14400) {
      sum += raw[i].to_int()
    }
    let step = sum - last
    last = sum
    if f == 0 || step.abs() < 8 * 14400 {
      sign = 0
    } else {
      let direction = if step < 0 { -1 } else { 1 }
      if sign * direction < 0 {
        return true
      }
      sign = direction
    }
  }
  false
}

///|
/// Compare signal definitions on the same samples. The old seam test uses
/// the official inclusive endpoint rule. The motion comparator uses the
/// second difference, independent of any other profile finding.
pub fn compare(raw : Bytes) -> Json? {
  guard @signals.inspect(raw) is Some(v) &&
    @lib.analyze_gray(raw, 160, 90) is Some((w, s)) else {
    return None
  }
  let profile = @lib.loop_profile()
  let report = @lib.audit_motion(Json(w.frames), s.second_delta, profile)
  guard report.seam_delta is Some(endpoint) else { return None }
  let result : Json = {
    "vision": Json(v),
    "seam_delta": Json(endpoint),
    "second_delta": Json(s.second_delta),
    "flicker": {
      "mean": Json(mean_reversal(raw)),
      "reversal": Json(v.light.flicker_reversals > 0),
      "cyclic": Json(
        v.light.flicker_reversals > 0 || v.light.cyclic_exposure_pulses > 0,
      ),
    },
    "seam": {
      "v051": Json(endpoint > profile.seam_max),
      "corrected": Json(v.light.seam_residual > profile.seam_max),
      "structure": Json(v.shape.suspect),
      "continuity": Json(v.shape.continuity_break),
    },
    "motion": {
      "v051": Json(s.second_delta >= profile.motion_min),
      "corrected": Json(v.light.second_residual >= profile.motion_min),
      "matches": Json(v.motion.matched_steps >= 2),
      "chain": Json(v.motion.sustained_local_motion),
    },
  }
  Some(result)
}
