///|
/// A full-plane sum of absolute differences, scaled once by pixels × 255.
#derive(ToJson)
pub struct SeamMeasure {
  sad : Int32
  denominator : Int32
  delta : Double
}

///|
/// Above means strictly greater than the supplied inclusive seam ceiling.
#derive(Eq)
pub(all) enum SeamDirection {
  Disabled
  BothWithin
  BothAbove
  Above160Only
  Above320Only
}

///|
pub impl ToJson for SeamDirection with fn to_json(self) {
  match self {
    Disabled => Json("disabled")
    BothWithin => Json("both_within")
    BothAbove => Json("both_above")
    Above160Only => Json("above160_only")
    Above320Only => Json("above320_only")
  }
}

///|
/// Advisory measurements only. Neither resolution is treated as ground truth.
#derive(ToJson)
pub struct SeamReview {
  seam_max : Double
  at160 : SeamMeasure
  at320 : SeamMeasure
  disagree : Bool
  direction : SeamDirection
}

///|
fn measure(first : Bytes, last : Bytes) -> SeamMeasure {
  // Called only for equal lengths of 14,400 or 57,600 bytes. Each signed
  // difference is in [-255, 255], so the sum fits Int32 (max 14,688,000).
  let mut sad = 0
  for i in 0..<first.length() {
    sad = sad + (first[i].to_int() - last[i].to_int()).abs()
  }
  let denominator = first.length() * 255
  { sad, denominator, delta: sad.to_double() / denominator.to_double(), }
}

///|
/// Compare independently scaled, tightly packed 8-bit gray endpoints from
/// the same stream and decoded frame positions. Callers verify provenance,
/// dimensions and alignment. A zero ceiling disables the comparison but
/// retains both measurements. Invalid lengths or limits return None.
/// This function never creates or modifies a delivery report or evidence.
pub fn review_seam(
  first160 : Bytes,
  last160 : Bytes,
  first320 : Bytes,
  last320 : Bytes,
  seam_max : Double,
) -> SeamReview? {
  guard seam_max.is_finite() &&
    seam_max >= 0.0 &&
    seam_max <= 1.0 &&
    first160.length() == 14400 &&
    last160.length() == 14400 &&
    first320.length() == 57600 &&
    last320.length() == 57600 else {
    return None
  }
  let at160 = measure(first160, last160)
  let at320 = measure(first320, last320)
  let direction : SeamDirection = if seam_max == 0.0 {
    Disabled
  } else {
    match (at160.delta > seam_max, at320.delta > seam_max) {
      (false, false) => BothWithin
      (true, true) => BothAbove
      (true, false) => Above160Only
      (false, true) => Above320Only
    }
  }
  let disagree = direction == Above160Only || direction == Above320Only
  Some({ seam_max, at160, at320, disagree, direction, })
}
