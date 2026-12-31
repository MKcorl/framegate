///|
/// Supporting measurements only. The caller must verify the input stream,
/// identities, frame counts, original audit and absence of other failures.
#derive(ToJson)
pub struct MotionConfirmation {
  frames : Int32
  motion_min : Double
  at320 : MotionRun
  at640 : MotionRun
  joint_longest : Int32
  joint_start : Int32
  confirmed : Bool
}

///|
/// One SAD per post-first frame at each scale, in presentation order.
/// Both scales must exceed or equal the original floor on the *same* three
/// consecutive frames. A new high-scale seam failure vetoes confirmation.
/// Invalid evidence returns None. This is not an overall audit decision.
pub fn SeamReview::confirm_motion(
  self : SeamReview,
  scores320 : Array[Int32],
  scores640 : Array[Int32],
  motion_min : Double,
) -> MotionConfirmation? {
  let n = scores320.length()
  guard n >= 2 &&
    n < 2330 &&
    n == scores640.length() &&
    motion_min > 0.0 &&
    motion_min <= 1.0 &&
    self.seam_max > 0.0 &&
    self.direction == BothWithin &&
    scores320[n - 1] == self.at320.sad else {
    return None
  }
  let mut length = 0
  let mut start = 0
  let mut longest = 0
  for i, a in scores320 {
    let b = scores640[i]
    guard a >= 0 && a <= 14688000 && b >= 0 && b <= 58752000 else {
      return None
    }
    if a.to_double() / 14688000.0 >= motion_min &&
      b.to_double() / 58752000.0 >= motion_min {
      length = length + 1
      if length > longest {
        longest = length
        start = i + 2 - length
      }
    } else {
      length = 0
    }
  }
  let at320 = run_stats(scores320, 14688000, motion_min)
  let at640 = run_stats(scores640, 58752000, motion_min)
  Some({
    frames: n + 1,
    motion_min,
    at320,
    at640,
    joint_longest: longest,
    joint_start: start,
    confirmed: longest >= 3 &&
    at640.seam.to_double() / 58752000.0 <= self.seam_max,
  })
}
