///|
const WIDTH : Int32 = 640

///|
const HEIGHT : Int32 = 360

///|
const WATER : Int32 = 236

///|
#derive(Eq)
priv struct RGB {
  r : Int32
  g : Int32
  b : Int32
}

///|
fn rgb(r : Int32, g : Int32, b : Int32) -> RGB {
  { r, g, b, }
}

///|
/// Ties go to the even integer, including negative reflection offsets.
fn nearest(value : Double) -> Int32 {
  let whole = value.floor()
  let n = whole.to_int()
  if value - whole > 0.5 || (value - whole == 0.5 && n % 2 != 0) {
    n + 1
  } else {
    n
  }
}

///|
fn mix(a : RGB, b : RGB, t : Double) -> RGB {
  rgb(
    nearest(a.r.to_double() + (b.r - a.r).to_double() * t),
    nearest(a.g.to_double() + (b.g - a.g).to_double() * t),
    nearest(a.b.to_double() + (b.b - a.b).to_double() * t),
  )
}

///|
fn ramp(stops : Array[(Int32, RGB)]) -> Array[RGB] {
  let rows = []
  for i in 1..<stops.length() {
    let (first, a) = stops[i - 1]
    let (last, b) = stops[i]
    for y in first..<last {
      rows.push(mix(a, b, (y - first).to_double() / (last - first).to_double()))
    }
  }
  rows
}

///|
fn pixel(frame : FixedArray[Byte], x : Int32, y : Int32) -> RGB {
  let p = 3 * (y * WIDTH + x)
  rgb(frame[p].to_int(), frame[p + 1].to_int(), frame[p + 2].to_int())
}

///|
fn span(
  frame : FixedArray[Byte],
  x : Int32,
  y : Int32,
  len : Int32,
  col : RGB,
) -> Unit {
  let left = x.max(0)
  let right = (x + len).min(WIDTH)
  for i in left..<right {
    let p = (y * WIDTH + i) * 3
    frame[p] = col.r.to_byte()
    frame[p + 1] = col.g.to_byte()
    frame[p + 2] = col.b.to_byte()
  }
}

///|
fn horizon(canvas : FixedArray[Byte], rng : SkyRandom) -> Unit {
  let sky = ramp([
    (0, rgb(9, 18, 53)),
    (67, rgb(43, 49, 106)),
    (144, rgb(155, 86, 147)),
    (197, rgb(251, 141, 117)),
    (WATER, rgb(255, 189, 116)),
  ])
  let bay = ramp([
    (WATER, rgb(233, 139, 130)),
    (251, rgb(147, 99, 150)),
    (296, rgb(53, 65, 132)),
    (HEIGHT, rgb(12, 31, 72)),
  ])
  for y in 0..<HEIGHT {
    span(canvas, 0, y, WIDTH, if y < WATER { sky[y] } else { bay[y - WATER] })
  }
  for _ in 0..<260 {
    let x = rng.below(WIDTH)
    let y = rng.below(130)
    let light = (1.0 - y.to_double() / 150.0) * rng.uniform(0.14, 0.95)
    let color = mix(sky[y], rgb(248, 232, 215), light)
    span(canvas, x, y, 1, color)
    if light > 0.82 {
      let glow = mix(sky[y], color, 0.35)
      for (dx, dy) in [(-1, 0), (1, 0), (0, 1), (0, -1)] {
        if y + dy >= 0 {
          span(canvas, x + dx, y + dy, 1, glow)
        }
      }
    }
  }
  for
    (cx, cy, width) in [
      (60, 98, 124),
      (151, 138, 120),
      (560, 115, 135),
      (502, 150, 40),
    ] {
    for _ in 0..<10 {
      let y = cy + rng.below(13) - 6
      let len = 16 + rng.below(width - 15)
      let start = cx - len / 2 + rng.below(55) - 27
      span(
        canvas,
        start,
        y,
        len,
        mix(sky[y], rgb(254, 193, 146), rng.uniform(0.06, 0.30)),
      )
    }
  }
  for _ in 0..<640 {
    let y = WATER + rng.below(HEIGHT - WATER)
    let x = rng.below(WIDTH)
    let len = 2 + rng.below(44)
    span(
      canvas,
      x,
      y,
      len,
      mix(bay[y - WATER], rgb(151, 190, 238), rng.uniform(0.03, 0.18)),
    )
  }
}

///|
fn mountains(
  canvas : FixedArray[Byte],
  ridge : FixedArray[Int32],
  points : Array[(Int32, Int32)],
  high : RGB,
  low : RGB,
) -> Unit {
  let colors = ramp([(0, high), (WATER - 110, high), (WATER, low)])
  for i in 1..<points.length() {
    let (xa, ya) = points[i - 1]
    let (xb, yb) = points[i]
    for x in xa..<xb {
      let s = x.to_double()
      let y = nearest(
        ya.to_double() +
        ((yb - ya) * (x - xa)).to_double() / (xb - xa).to_double() +
        1.4 * @math.sin(s * 0.31) +
        1.1 * @math.sin(s * 0.71) +
        0.7 * @math.sin(s * 1.4),
      )
      ridge[x] = ridge[x].min(y)
      for line in y..<WATER {
        span(canvas, x, line, 1, colors[line])
      }
    }
  }
}

///|
fn coast(
  canvas : FixedArray[Byte],
  ridge : FixedArray[Int32],
  rng : SkyRandom,
) -> Array[(Int32, Int32)] {
  let west = rgb(12, 30, 68)
  let east = rgb(14, 31, 65)
  let near = rgb(5, 17, 39)
  for
    (side, depth, len, level, color) in [
      (1, 99, 220, 257, west),
      (-1, 87, 173, 266, east),
      (1, 80, 201, HEIGHT, near),
      (-1, 61, 144, HEIGHT, near),
    ] {
    for i in 0..<len {
      let x = if side == 1 { i } else { WIDTH - 1 - i }
      let t = (len - i).to_double() / len.to_double()
      let top = nearest(
        level.to_double() -
        depth.to_double() * @math.pow(t, 1.1) +
        3.0 * @math.sin(i.to_double() * 0.091) +
        4.0 * @math.sin(i.to_double() * 0.052),
      )
      ridge[x] = ridge[x].min(top)
      for y in top..<level {
        span(canvas, x, y, 1, color)
      }
      if i % 4 == 0 {
        let height = ((4.0 + 51.0 * t) * rng.uniform(0.12, 0.85)).to_int()
        for j in 0..<height {
          let y = top - height + j + 3
          let r = (j.to_double() * 0.19 * (0.49 + (j % 6).to_double() / 10.0)).to_int()
          if y < level {
            span(canvas, x - r, y, 1 + 2 * r, color)
          }
        }
      }
    }
  }
  // Clip reflections to the clear channel between both headlands.
  let water = []
  for y in WATER..<HEIGHT {
    let mut left = 0
    let mut right = WIDTH
    for x in 0..<WIDTH {
      let color = pixel(canvas, x, y)
      if color == west || color == east || color == near {
        if x < WIDTH / 2 {
          left = x + 1
        } else {
          right = right.min(x)
        }
      }
    }
    water.push((left, right))
  }
  water
}
