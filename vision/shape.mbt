///|
/// Local edge discontinuity at a loop boundary. This is evidence for review,
/// not a playback or delivery verdict. Tile IDs run 0..143 in row-major order.
/// The continuity fields are separate from the original same-tile signal.
/// For "jump" and "none", delta is the seam score and reference is the largest
/// adjacent step in the surrounding 3 x 3 tiles. "none" describes the original
/// winning tile. For "mirror", delta is the maximum mirrored-pair mismatch and
/// reference the minimum change within either three-frame endpoint window.
#derive(ToJson)
pub struct ShapeEvidence {
  suspect : Bool
  seam : Double
  neighbor : Double
  support : Int32
  tile : Int32
  steps : Int32
  continuity_break : Bool
  continuity_reason : String
  continuity_tile : Int32
  continuity_delta : Double
  continuity_reference : Double
}

///|
/// Store signed 3 x 3 Sobel responses for one 10 x 10 tile in each sampled frame.
/// Replicate the image border. The stencil crosses internal tile boundaries.
/// Responses are in quarter-gray units, with no per-pixel rounding.
fn shape_gradients(
  raw : Bytes,
  bases : Array[Int32],
  tile : Int32,
  gx : Array[Int32],
  gy : Array[Int32],
) -> Unit {
  let x0 = tile % 16 * 10
  let y0 = tile / 16 * 10
  for y in y0..<(y0 + 10) {
    let row = y * 160
    let above = if y == 0 { row } else { row - 160 }
    let below = if y == 89 { row } else { row + 160 }
    for x in x0..<(x0 + 10) {
      let left = if x == 0 { x } else { x - 1 }
      let right = if x == 159 { x } else { x + 1 }
      let point = (y - y0) * 10 + x - x0
      for f, base in bases {
        let top = base + above
        let mid = base + row
        let bot = base + below
        let a = raw[bot + right].to_int() - raw[top + left].to_int()
        let b = raw[top + right].to_int() - raw[bot + left].to_int()
        let i = f * 100 + point
        gx[i] = a +
          b +
          2 * (raw[mid + right].to_int() - raw[mid + left].to_int())
        gy[i] = a - b + 2 * (raw[bot + x].to_int() - raw[top + x].to_int())
      }
    }
  }
}

///|
/// Return the score numerator, denominator and supporting pixel count.
/// The L1 difference of signed gradients tracks both edge position and polarity.
/// The 16-gray dead band and 12-pixel floor suppress weak or isolated responses.
fn shape_distance(
  gx : Array[Int32],
  gy : Array[Int32],
  first : Int32,
  second : Int32,
) -> (Double, Double, Int32) {
  let mut residual = 0
  let mut strength = 100 * 64
  let mut support = 0
  for i in 0..<100 {
    let a = first * 100 + i
    let b = second * 100 + i
    let diff = (gx[a] - gx[b]).abs() + (gy[a] - gy[b]).abs()
    if diff > 64 {
      residual += diff - 64
      support += 1
    }
    strength += gx[a].abs() + gy[a].abs() + gx[b].abs() + gy[b].abs()
  }
  let numerator = if support >= 12 { residual } else { 0 }
  (numerator.to_double(), strength.to_double(), support)
}

///|
/// seam >= 0.30 and seam > 1.5 * neighbor + 0.08. Use exact cross-products
/// at the cutoffs. Each integral term is at most 414400 and even the largest
/// scaled product fits within binary64's 53-bit integer precision.
fn shape_suspect(n : Double, d : Double, p : Double, q : Double) -> Bool {
  10.0 * n >= 3.0 * d && (50.0 * n - 4.0 * d) * q > 75.0 * p * d
}

///|
fn shape_compare(
  a : (Double, Double, Int32),
  b : (Double, Double, Int32),
) -> Int32 {
  (a.0 * b.1).compare(b.0 * a.1)
}

///|
/// A feature can move into a tile that had no edges a moment earlier. Compare
/// a possible jump with the strongest step in its immediate surroundings.
fn shape_jump(
  seams : Array[(Double, Double, Int32)],
  peaks : Array[(Double, Double, Int32)],
  fallback : Int32,
) -> (String, Int32, Double, Double) {
  let mut selected = fallback
  let mut margin = -1.0
  let mut reference = 0.0
  for tile, seam in seams {
    let (n, d, _) = seam
    if tile != fallback && 10.0 * n < 3.0 * d {
      continue
    }
    let x = tile % 16
    let y = tile / 16
    let mut highest = peaks[tile]
    for j in (y - 1)..<(y + 2) {
      if j < 0 || j >= 9 {
        continue
      }
      for i in (x - 1)..<(x + 2) {
        if i >= 0 && i < 16 {
          let other = peaks[j * 16 + i]
          if shape_compare(highest, other) < 0 {
            highest = other
          }
        }
      }
    }
    let (p, q, _) = highest
    if tile == fallback && margin < 0.0 {
      reference = p / q
    }
    if shape_suspect(n, d, p, q) {
      let gap = n / d - 1.5 * (p / q)
      if gap > margin {
        selected = tile
        reference = p / q
        margin = gap
      }
    }
  }
  let (n, d, _) = seams[selected]
  let reason = if margin < 0.0 { "none" } else { "jump" }
  (reason, selected, n / d, reference)
}

///|
/// Compare the last three frames in reverse with the first three. A mirror
/// needs three distinct states on each side and no strong easing at the turn.
/// This can also describe deliberate ping-pong animation or periodic texture.
fn shape_mirror(
  gx : Array[Int32],
  gy : Array[Int32],
  used : Int32,
  seam : (Double, Double, Int32),
  adjacent : Array[(Double, Double, Int32)],
) -> (Double, Double)? {
  if used < 6 || 4.0 * seam.0 > seam.1 {
    return None
  }
  let last = adjacent.length() - 1
  let mut activity = adjacent[0]
  for side in 0..<2 {
    let outer = adjacent[if side == 0 { 0 } else { last }]
    let inner = adjacent[if side == 0 { 1 } else { last - 1 }]
    // Endpoint step >= 80% of the next step into the clip.
    if 5.0 * outer.0 * inner.1 < 4.0 * inner.0 * outer.1 {
      return None
    }
    if shape_compare(outer, activity) < 0 {
      activity = outer
    }
    if shape_compare(inner, activity) < 0 {
      activity = inner
    }
    if 4.0 * activity.0 < activity.1 {
      return None
    }
    let start = if side == 0 { 0 } else { used - 3 }
    let span = shape_distance(gx, gy, start, start + 2)
    if shape_compare(span, activity) < 0 {
      activity = span
    }
    if 4.0 * activity.0 < activity.1 {
      return None
    }
  }
  let mut mismatch = seam
  for i in 1..<3 {
    let pair = shape_distance(gx, gy, i, used - 1 - i)
    if shape_compare(pair, mismatch) > 0 {
      mismatch = pair
    }
  }
  if 4.0 * mismatch.0 * activity.1 > activity.0 * mismatch.1 {
    None
  } else {
    Some((mismatch.0 / mismatch.1, activity.0 / activity.1))
  }
}

///|
/// Analyze 3..900 tightly packed 160 x 90 gray8 frames. Each tile compares the
/// wrap step with its upper median over the first and last three internal steps
/// (overlaps count once). Select a suspect tile first, then the largest
/// seam - 1.5 * neighbor, breaking ties in scan order. A score is zero when
/// fewer than 12 pixels exceed the gradient dead band. Uniform unclipped
/// brightness shifts cancel. Flat flicker and motion elsewhere need other tests.
///
/// Independent continuity diagnostics flag a jump above both 0.30 (inclusive)
/// and 1.5 times the neighborhood step plus 0.08 (strict), or a mirrored turn
/// with internal changes >= 0.25 and mismatch <= one quarter of that minimum.
/// Mirrors take priority, maximizing reference minus four times mismatch.
pub fn analyze_shape(raw : Bytes) -> ShapeEvidence? {
  let count = raw.length() / 14400
  if count < 3 || count > 900 || raw.length() % 14400 != 0 {
    return None
  }
  // Up to eight frames contribute. Reuse a single tile's two gradient arrays.
  let used = if count < 8 { count } else { 8 }
  let steps = if count < 7 { count - 1 } else { 6 }
  let bases = Array::makei(used, fn(i) {
    let frame = if i < 4 { i } else { count - used + i }
    frame * 14400
  })
  let gx = Array::make(used * 100, 0)
  let gy = Array::make(used * 100, 0)
  let nearby = Array::make(steps, (0.0, 1.0, 0))
  let seams = Array::make(144, (0.0, 1.0, 0))
  let peaks = Array::make(144, (0.0, 1.0, 0))
  let mut mirror = (-1, 0.0, 0.0)
  let mut best = (false, 0.0, 0.0, 0, 0)
  let mut margin = -2.0
  for tile in 0..<144 {
    shape_gradients(raw, bases, tile, gx, gy)
    seams[tile] = shape_distance(gx, gy, 0, used - 1)
    let (n, d, support) = seams[tile]
    for k in 0..<steps {
      // Never compare across the gap between the selected four-frame windows.
      let start = if used == 8 && k >= 3 { k + 1 } else { k }
      nearby[k] = shape_distance(gx, gy, start, start + 1)
    }
    // Check temporal order before sorting a tile's steps for its median.
    if shape_mirror(gx, gy, used, seams[tile], nearby) is Some((m, a)) {
      if mirror.0 < 0 || a - 4.0 * m > mirror.2 - 4.0 * mirror.1 {
        mirror = (tile, m, a)
      }
    }
    nearby.sort_by(shape_compare)
    peaks[tile] = nearby[steps - 1]
    let (p, q, _) = nearby[steps / 2]
    let suspect = shape_suspect(n, d, p, q)
    let seam = n / d
    let neighbor = p / q
    let gap = seam - 1.5 * neighbor
    if (suspect && !best.0) || (suspect == best.0 && gap > margin) {
      best = (suspect, seam, neighbor, support, tile)
      margin = gap
    }
  }
  let (suspect, seam, neighbor, support, tile) = best
  let (reason, index, delta, reference) = if mirror.0 >= 0 {
    ("mirror", mirror.0, mirror.1, mirror.2)
  } else {
    shape_jump(seams, peaks, tile)
  }
  Some({
    suspect,
    seam,
    neighbor,
    support,
    tile,
    steps,
    continuity_break: reason != "none",
    continuity_reason: reason,
    continuity_tile: index,
    continuity_delta: delta,
    continuity_reference: reference,
  })
}
