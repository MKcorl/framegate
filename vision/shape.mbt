///|
/// Local edge discontinuity at a loop boundary. This is evidence for review,
/// not a playback or delivery verdict. Tile IDs run 0..143 in row-major order.
#derive(ToJson)
pub struct ShapeEvidence {
  suspect : Bool
  seam : Double
  neighbor : Double
  support : Int32
  tile : Int32
  steps : Int32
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
/// Analyze 3..900 tightly packed 160 x 90 gray8 frames. Each tile compares the
/// wrap step with its upper median over the first and last three internal steps
/// (overlaps count once). Select a suspect tile first, then the largest
/// seam - 1.5 * neighbor, breaking ties in scan order. A score is zero when
/// fewer than 12 pixels exceed the gradient dead band. Uniform unclipped
/// brightness shifts cancel. Flat flicker and motion elsewhere need other tests.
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
  let mut best : ShapeEvidence = {
    suspect: false,
    seam: 0.0,
    neighbor: 0.0,
    support: 0,
    tile: 0,
    steps,
  }
  let mut margin = -2.0
  for tile in 0..<144 {
    shape_gradients(raw, bases, tile, gx, gy)
    let (n, d, support) = shape_distance(gx, gy, 0, used - 1)
    for k in 0..<steps {
      // Never compare across the gap between the selected four-frame windows.
      let start = if used == 8 && k >= 3 { k + 1 } else { k }
      nearby[k] = shape_distance(gx, gy, start, start + 1)
    }
    nearby.sort_by(fn(a, b) { (a.0 * b.1).compare(b.0 * a.1) })
    let (p, q, _) = nearby[steps / 2]
    let suspect = shape_suspect(n, d, p, q)
    let seam = n / d
    let neighbor = p / q
    let gap = seam - 1.5 * neighbor
    if (suspect && !best.suspect) || (suspect == best.suspect && gap > margin) {
      best = { suspect, seam, neighbor, support, tile, steps, }
      margin = gap
    }
  }
  Some(best)
}
