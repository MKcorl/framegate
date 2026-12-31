///|
fn shape_clip(count : Int32, sample : (Int32, Int32, Int32) -> Int32) -> Bytes {
  Bytes::makei(count * 14400, fn(k) {
    sample(k / 14400, k % 160, k / 160 % 90).to_byte()
  })
}

///|
test "shape rejects partial planes, undersized and oversized clips" {
  for size in [0, 14400, 43199, 43201, 901 * 14400] {
    assert_true(analyze_shape(Bytes::make(size, b'\x00')) is None)
  }
  let flat = analyze_shape(Bytes::make(900 * 14400, b'\xff')).unwrap()
  assert_false(flat.suspect)
  assert_eq(flat.seam, 0.0)
  assert_eq(flat.neighbor, 0.0)
  assert_eq(flat.tile, 0)
  assert_eq(flat.steps, 6)
}

///|
test "shape signal includes 30 percent but excludes exact relative equality" {
  assert_false(shape_suspect(29999, 100000, 0, 100))
  assert_true(shape_suspect(30000, 100000, 0, 100))
  // 0.38 = 1.5 * 0.20 + 0.08
  assert_false(shape_suspect(152000, 400000, 80000, 400000))
  assert_true(shape_suspect(152001, 400000, 80000, 400000))
}

///|
test "shape dead band and spatial support boundaries" {
  let x = Array::make(200, 0)
  let y = Array::make(200, 0)
  for i in 100..<111 {
    x[i] = 1020
  }
  y[112] = 64
  let (n, _, hits) = shape_distance(x, y, 0, 1)
  assert_eq(hits, 11)
  assert_eq(n, 0.0)
  x[111] = -1020
  let (n, d, hits) = shape_distance(x, y, 0, 1)
  assert_eq(hits, 12)
  assert_eq(n, 11472.0)
  assert_eq(d, 18704.0)
}

///|
test "shape recovers the exact score of a one-pixel stripe displacement" {
  for vertical in [true, false] {
    let raw = shape_clip(8, fn(f, x, y) {
      let pos = if vertical { x - 34 } else { y - 84 }
      if pos == f / 4 {
        255
      } else {
        0
      }
    })
    let a = analyze_shape(raw).unwrap()
    // Four affected columns (or rows) times ten. Each has d = s = 255.
    assert_true(a.suspect)
    assert_eq(a.seam, 9560.0 / 11800.0)
    assert_eq(a.neighbor, 0.0)
    assert_eq(a.tile, if vertical { 3 } else { 128 })
    assert_eq(a.support, 40)
    assert_eq(a.steps, 6)
  }
}

///|
test "shape detects a four-pixel feature moved locally but ignores one hot pixel" {
  for size in [1, 4] {
    let raw = shape_clip(8, fn(f, x, y) {
      let pos = if size == 4 { 34 + f / 4 } else if f < 4 { -1 } else { 34 }
      if x == pos && y >= 43 && y < 43 + size {
        255
      } else {
        0
      }
    })
    let a = analyze_shape(raw).unwrap()
    assert_eq(a.suspect, size == 4)
    if size == 4 {
      assert_eq(a.tile, 67)
      assert_true(a.support >= 12 && a.seam >= 0.30)
    } else {
      assert_eq(a.seam, 0.0)
    }
  }
}

///|
test "shape replicates image borders and keeps the sign of each edge" {
  let border = shape_clip(8, fn(f, x, _) {
    if f >= 4 && x == 159 {
      255
    } else {
      0
    }
  })
  let a = analyze_shape(border).unwrap()
  assert_eq(a.tile, 15)
  assert_eq(a.support, 20)
  assert_eq(a.seam, 4780.0 / 6700.0)
  let opposite = shape_clip(8, fn(f, x, _) {
    if (x < 35) == (f < 4) {
      255
    } else {
      0
    }
  })
  let b = analyze_shape(opposite).unwrap()
  assert_eq(b.seam, 9880.0 / 11800.0)
  assert_true(b.suspect)
}

///|
test "shape suppresses uniform exposure shifts and bounded temporal noise" {
  let raw = shape_clip(10, fn(f, x, y) {
    let texture = if (x + y) % 7 < 3 { 50 } else { 140 }
    let noise = (17 * x + 11 * y + 13 * f) % 5 - 2
    texture + f * 8 + noise
  })
  let a = analyze_shape(raw).unwrap()
  assert_false(a.suspect)
  assert_eq(a.seam, 0.0)
  assert_eq(a.support, 0)
}

///|
test "shape compares only actual adjacent steps and counts overlaps once" {
  for count in 3..<10 {
    let raw = shape_clip(count, fn(f, x, _) {
      // A repeated stripe pattern shifts once. For two steps, upper median
      // includes that shift. From three steps on the other steps dominate.
      let offset = if f < count / 2 { 0 } else { 1 }
      if x % 10 == 4 + offset {
        255
      } else {
        0
      }
    })
    let a = analyze_shape(raw).unwrap()
    assert_eq(a.steps, if count < 7 { count - 1 } else { 6 })
    assert_eq(a.seam, 9560.0 / 11800.0)
    assert_eq(a.neighbor, if count == 3 { a.seam } else { 0.0 })
    assert_eq(a.suspect, count != 3)
  }
}

///|
test "shape does not flag a wrap step matching ongoing texture motion" {
  let raw = shape_clip(12, fn(f, x, _) {
    if x % 10 == 4 + f % 2 {
      255
    } else {
      0
    }
  })
  let a = analyze_shape(raw).unwrap()
  assert_true(a.seam > 0.8)
  assert_eq(a.neighbor, a.seam)
  assert_false(a.suspect)
}

///|
test "shape ignores the middle gap but counts the very last step" {
  for late in [false, true] {
    let end = if late { 0 } else { 1 }
    let positions = [0, 0, 1, 0, 1, 0, 1, 0, end, end, end, 1]
    let raw = shape_clip(12, fn(f, x, _) {
      if x % 10 == 4 + positions[f] {
        255
      } else {
        0
      }
    })
    let a = analyze_shape(raw).unwrap()
    // Two versus three changes among six steps shifts the upper median.
    assert_eq(a.neighbor, if late { a.seam } else { 0.0 })
    assert_eq(a.suspect, !late)
  }
}

///|
test "shape prioritizes a suspect tile over a larger subthreshold margin" {
  let positions = [0, 0, 1, 0, 1, 0, 1, 1]
  let raw = shape_clip(8, fn(f, x, _) {
    if x == 14 + f / 4 {
      37
    } else if x == 34 + positions[f] {
      if f == 0 || f == 7 {
        255
      } else {
        64
      }
    } else {
      0
    }
  })
  let a = analyze_shape(raw).unwrap()
  assert_true(a.suspect)
  assert_eq(a.tile, 3)
  assert_eq(a.seam, 9560.0 / 11800.0)
  assert_eq(a.neighbor, 1920.0 / 4160.0)
  // Tile 1 has no adjacent motion and seam 840/3080, below 0.30.
  assert_true(a.seam - 1.5 * a.neighbor < 840.0 / 3080.0)
}
