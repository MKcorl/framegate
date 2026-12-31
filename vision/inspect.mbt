///|
/// Evidence from a single unmodified sequence. No field grants a delivery pass.
/// Light statistics are additive, shape compares the boundary with its neighbors,
/// and motion looks for coherent translations across adjacent time steps.
#derive(ToJson)
pub struct Inspection {
  light : LightEvidence
  shape : ShapeEvidence
  motion : MotionEvidence
}

///|
/// Inspect 3..900 consecutive 160×90 8-bit luma planes in presentation order.
/// Rows are tightly packed, with no timestamps or padding. The caller owns the
/// decode and must check completeness. A malformed buffer returns None.
pub fn inspect(raw : Bytes) -> Inspection? {
  guard analyze_light(raw) is Some(light) else { return None }
  guard analyze_shape(raw) is Some(shape) else { return None }
  guard analyze_motion(raw) is Some(motion) else { return None }
  Some({ light, shape, motion, })
}
