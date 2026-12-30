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
    for tile_y in 0..<5 {
      for tile_x in 0..<8 {
        let mut tile_sum = 0
        for dy in 0..<tile_height {
          let start = (tile_y * tile_height + dy) * width + tile_x * tile_width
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
    second_delta: second.to_double() / pixels.to_double() / 255.0,
  })
}
