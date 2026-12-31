///|
/// Descriptive measurements. These never silently override a delivery rule.
#derive(ToJson)
pub(all) struct TemporalStats {
  steps : Int32
  active_steps : Int32
  step_p90 : Double
  peak_tile : Double
  second_delta : Double
}

///|
/// Measure consecutive changes and localized motion in an 8 by 5 grid.
/// All frames must be aligned grayscale planes, divisible into equal tiles.
/// Counts transitions above a normalized mean absolute change of 0.001.
pub fn temporal_stats(
  raw : Bytes,
  width : Int32,
  height : Int32,
) -> TemporalStats? {
  measure_gray(raw, width, height, ())
}

///|
/// Return the same witness as `scan_gray` and statistics as `temporal_stats`
/// in one traversal of aligned grayscale planes. The same tile geometry and
/// byte limits as `temporal_stats` apply. Only three frames are copied.
pub fn analyze_gray(
  raw : Bytes,
  width : Int32,
  height : Int32,
) -> (MotionWitness, TemporalStats)? {
  let tracker : WitnessTracker = {
    best: -1,
    interior_index: 1,
    hold_start: 0,
    longest_hold: 1,
    run: 1,
  }
  guard measure_gray(raw, width, height, tracker) is Some(stats) else {
    return None
  }
  let { interior_index, longest_hold, hold_start, .. } = tracker
  let pixels = width * height
  let count = raw.length() / pixels
  let frames = [0, interior_index, count - 1].map(fn(index) {
    Array::makei(pixels, fn(offset) { raw[index * pixels + offset].to_int() })
  })
  Some(({ count, interior_index, longest_hold, hold_start, frames, }, stats))
}

///|
// Specialize the observer so stats-only callers skip all witness work.
priv trait FrameObserver {
  fn observe(Self, Int32, Int32, Int32, Int32) -> Unit
}

///|
impl FrameObserver for Unit with fn observe(_, _, _, _, _) {
  ()
}

///|
priv struct WitnessTracker {
  mut best : Int32
  mut interior_index : Int32
  mut hold_start : Int32
  mut longest_hold : Int32
  mut run : Int32
}

///|
impl FrameObserver for WitnessTracker with fn observe(
  self,
  frame,
  count,
  total,
  from_start,
) {
  // The sum of absolute differences vanishes exactly on identical frames.
  self.run = if total == 0 { self.run + 1 } else { 1 }
  if self.run > self.longest_hold {
    self.longest_hold = self.run
    self.hold_start = frame + 1 - self.run
  }
  // Exclude the endpoint and keep the earliest interior frame on ties.
  if frame < count - 1 && from_start > self.best {
    self.best = from_start
    self.interior_index = frame
  }
}

///|
fn[T : FrameObserver] measure_gray(
  raw : Bytes,
  width : Int32,
  height : Int32,
  observer : T,
) -> TemporalStats? {
  if width <= 0 ||
    height <= 0 ||
    width > 14400 ||
    height > 14400 ||
    width % 8 != 0 ||
    height % 5 != 0 ||
    width * height > 14400 ||
    raw.length() > 33554432 {
    return None
  }
  let pixels = width * height
  let n = raw.length() / pixels
  if n < 3 || raw.length() % pixels != 0 {
    return None
  }
  let tile_width = width / 8
  let tile_height = height / 5
  let sums : Array[Int32] = []
  let mut active_steps = 0
  let mut largest = 0
  let mut first = 0
  let mut second = 0
  let denominator = pixels.to_double() * 255.0
  for frame in 1..<n {
    let base = frame * pixels
    let mut total = 0
    let mut from_start = 0
    if USE_LANES && width == 160 && height == 90 {
      let (step, origin, peak) = delivery_sums(raw, frame)
      total = step
      from_start = origin
      if peak > largest {
        largest = peak
      }
    } else {
      for tile_y in 0..<5 {
        for tile_x in 0..<8 {
          let mut tile_sum = 0
          for dy in 0..<tile_height {
            let start = (tile_y * tile_height + dy) * width +
              tile_x * tile_width
            for x in start..<(start + tile_width) {
              let value = raw[base + x].to_int()
              total = total + (value - raw[base + x - pixels].to_int()).abs()
              tile_sum = tile_sum + (value - raw[x].to_int()).abs()
            }
          }
          from_start = from_start + tile_sum
          if tile_sum > largest {
            largest = tile_sum
          }
        }
      }
    }
    observer.observe(frame, n, total, from_start)
    if from_start >= first {
      second = first
      first = from_start
    } else if from_start > second {
      second = from_start
    }
    if total.to_double() > 0.001 * denominator {
      active_steps = active_steps + 1
    }
    sums.push(total)
  }
  sums.sort()
  let steps = n - 1
  Some({
    steps,
    active_steps,
    step_p90: sums[(9 * steps - 1) / 10].to_double() / denominator,
    peak_tile: largest.to_double() / (denominator / 40.0),
    // Keep runner-up and peak on the same normalization at inclusive limits.
    second_delta: normalize_delta(
      CurrentV2,
      second.to_double(),
      pixels.to_double(),
    ),
  })
}
