///|
/// Absolute differences relative to frame zero. Peak and second may tie.
/// The earliest longest qualifying run starts at a zero-based frame index.
/// Both longest and start are zero if no frame reaches the motion floor.
#derive(ToJson, Eq, Debug)
pub struct MotionRun {
  peak : Int32
  second : Int32
  seam : Int32
  longest : Int32
  start : Int32
}

///|
fn difference(a : Bytes, b : Bytes, offset : Int32, size : Int32) -> Int32 {
  let mut total = 0
  for i in 0..<size {
    total = total + (a[i].to_int() - b[offset + i].to_int()).abs()
  }
  total
}

///|
/// Integer SAD of a pair of 320x180 or 640x360 gray planes.
/// The largest possible sum is 230400 * 255 = 58752000.
pub fn motion_sad(first : Bytes, plane : Bytes) -> Int32? {
  let size = first.length()
  guard (size == 57600 || size == 230400) && size == plane.length() else {
    return None
  }
  Some(difference(first, plane, 0, size))
}

///|
fn run_stats(
  scores : Array[Int32],
  denominator : Int32,
  floor : Double,
) -> MotionRun {
  let mut peak = 0
  let mut second = 0
  let mut n = 0
  let mut start = 0
  let mut longest = 0
  for i, value in scores {
    if value >= peak {
      second = peak
      peak = value
    } else if value > second {
      second = value
    }
    n = if value.to_double() / denominator.to_double() >= floor {
      n + 1
    } else {
      0
    }
    if n > longest {
      longest = n
      start = i + 2 - n
    }
  }
  { peak, second, seam: scores[scores.length() - 1], longest, start, }
}

///|
/// Scan 3 through 2330 tightly packed 320x180 8-bit gray frames.
/// Motion is a fraction of 57600 * 255 and equality qualifies.
/// This function does no decoding and makes no delivery decision.
pub fn motion320(raw : Bytes, motion_min : Double) -> MotionRun? {
  let count = raw.length() / 57600
  guard count >= 3 &&
    count <= 2330 &&
    raw.length() % 57600 == 0 &&
    motion_min > 0.0 &&
    motion_min <= 1.0 else {
    return None
  }
  let scores = Array::makei(count - 1, i => {
    difference(raw, raw, (i + 1) * 57600, 57600)
  })
  Some(run_stats(scores, 14688000, motion_min))
}
