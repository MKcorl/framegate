///|
/// A bounded witness for peak change and end-to-start discontinuity.
/// The middle sample is the earliest most-different *interior* frame.
/// The last frame is included independently, so audit still sees the global peak.
#derive(ToJson)
pub(all) struct MotionWitness {
  count : Int32
  interior_index : Int32
  longest_hold : Int32
  hold_start : Int32
  frames : Array[Array[Int32]]
}

///|
/// Select three replayable frames from a contiguous, 8-bit grayscale stream.
/// Reject incomplete input. At most 16 MiB and 160 x 90 pixels per frame.
/// Hold statistics count identical consecutive downscaled frames, including
/// the first frame in a run. They are diagnostics, not rejection criteria.
pub fn scan_gray(raw : Bytes, pixels : Int32) -> MotionWitness? {
  if pixels <= 0 ||
    pixels > 14400 ||
    raw.length() > 16777216 ||
    raw.length() % pixels != 0 {
    return None
  }
  let count = raw.length() / pixels
  if count < 3 {
    return None
  }
  let mut best = -1
  let mut interior_index = 1
  let mut hold_start = 0
  let mut longest_hold = 1
  let mut run = 1
  // Every candidate has the same denominator. Comparing integer sums
  // avoids rounding and fits Int32 even at the largest supported frame.
  for index in 1..<count {
    let mut sum = 0
    let mut same = true
    let base = index * pixels
    for offset in 0..<pixels {
      let pixel = raw[base + offset]
      let diff = pixel.to_int() - raw[offset].to_int()
      // Signed shift yields 0 or -1. The difference is bounded by 255.
      let mask = diff >> 31
      sum = sum + ((diff ^ mask) - mask)
      if same && pixel != raw[base + offset - pixels] {
        same = false
      }
    }
    run = if same { run + 1 } else { 1 }
    if run > longest_hold {
      longest_hold = run
      hold_start = index + 1 - run
    }
    if index < count - 1 && sum > best {
      best = sum
      interior_index = index
    }
  }
  let frames = [0, interior_index, count - 1].map(fn(index) {
    Array::makei(pixels, fn(offset) { raw[index * pixels + offset].to_int() })
  })
  Some({ count, interior_index, longest_hold, hold_start, frames, })
}
