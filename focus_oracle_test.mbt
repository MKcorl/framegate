///|
// Scalar reference for valid input only. Walk whole rows, scatter by tile
// number, store every score, and find equal runs from frame boundaries.
fn focus_reference(
  raw : Bytes,
  width : Int32,
  height : Int32,
) -> (@framegate.MotionWitness, @framegate.TemporalStats) {
  let pixels = width * height
  let count = raw.length() / pixels
  let distances = [0]
  let changes = []
  let breaks = [0]
  let mut tile_peak = 0
  for frame in 1..<count {
    let tiles = Array::make(40, 0)
    let mut origin = 0
    let mut step = 0
    let mut equal = true
    for p in 0..<pixels {
      let i = frame * pixels + p
      let current = raw[i].to_int()
      let previous = raw[i - pixels].to_int()
      let first = raw[p].to_int()
      if current != previous {
        equal = false
      }
      step += (current - previous).abs()
      let d = (current - first).abs()
      origin += d
      let column = p % width * 8 / width
      let row = p / width * 5 / height
      tiles[row * 8 + column] += d
    }
    if !equal {
      breaks.push(frame)
    }
    for t in tiles {
      if t > tile_peak {
        tile_peak = t
      }
    }
    distances.push(origin)
    changes.push(step)
  }
  breaks.push(count)
  let mut start = 0
  let mut longest = 0
  for i in 1..<breaks.length() {
    let length = breaks[i] - breaks[i - 1]
    if length > longest {
      longest = length
      start = breaks[i - 1]
    }
  }
  let mut best = 1
  for i in 2..<(count - 1) {
    if distances[i] > distances[best] {
      best = i
    }
  }
  let frames = [0, best, count - 1].map(fn(i) {
    Array::makei(pixels, p => raw[i * pixels + p].to_int())
  })
  distances.sort()
  changes.sort()
  let scale = pixels * 255
  let steps = changes.length()
  let witness : @framegate.MotionWitness = {
    count,
    interior_index: best,
    longest_hold: longest,
    hold_start: start,
    frames,
  }
  let stats : @framegate.TemporalStats = {
    steps,
    // Integer division avoids overflow from multiplying a step by 1000.
    active_steps: changes.filter(d => d > scale / 1000).length(),
    step_p90: changes[steps - 1 - steps / 10].to_double() / scale.to_double(),
    peak_tile: tile_peak.to_double() / (scale / 40).to_double(),
    second_delta: distances[count - 2].to_double() / scale.to_double(),
  }
  (witness, stats)
}

///|
fn focus_check(raw : Bytes, width : Int32, height : Int32) -> Unit raise {
  let (expected, stats) = focus_reference(raw, width, height)
  let (actual, fused) = @framegate.analyze_gray(raw, width, height).unwrap()
  let single = @framegate.temporal_stats(raw, width, height).unwrap()
  assert_eq(actual.count, expected.count)
  assert_eq(actual.interior_index, expected.interior_index)
  assert_eq(actual.longest_hold, expected.longest_hold)
  assert_eq(actual.hold_start, expected.hold_start)
  assert_eq(actual.frames, expected.frames)
  for s in [fused, single] {
    assert_eq(s.steps, stats.steps)
    assert_eq(s.active_steps, stats.active_steps)
    assert_eq(s.step_p90, stats.step_p90)
    assert_eq(s.peak_tile, stats.peak_tile)
    assert_eq(s.second_delta, stats.second_delta)
  }
}

///|
test "scalar differential on tile widths 1 to 21, row tails and three seeds" {
  for tile in 1..<=21 {
    let width = 8 * tile
    let height = 5 * (1 + tile % 5)
    let pixels = width * height
    // Change only the bottom-right sample of each tile, including the last byte.
    let tail = Bytes::makei(pixels * 7, fn(i) {
      let p = i % pixels
      if (p + 1) % tile == 0 && (p / width + 1) % (height / 5) == 0 {
        ((p + 37 * (i / pixels)) % 256).to_byte()
      } else {
        b'\x80'
      }
    })
    focus_check(tail, width, height)
    for seed in [1, 31719, 65535] {
      let mut state = seed
      let raw = Bytes::makei(pixels * (3 + tile % 19), fn(_) {
        state = (25173 * state + 13849) % 65536
        (state >> 8).to_byte()
      })
      focus_check(raw, width, height)
    }
  }
}

///|
test "maximal planes, opposite signs, ties, long holds and p90 ranks" {
  for (width, height) in [(8, 1800), (2880, 5), (160, 90), (168, 85)] {
    let pixels = width * height
    let raw = Bytes::makei(pixels * 5, fn(i) {
      if (i / pixels + i % width + i % pixels / width) % 2 == 0 {
        b'\xff'
      } else {
        b'\x00'
      }
    })
    focus_check(raw, width, height)
  }
  for value in [b'\x00', b'\x7f', b'\xff'] {
    focus_check(Bytes::make(40 * 257, value), 8, 5)
  }
  // Opposite equidistant interiors; the larger endpoint must stay separate.
  let levels = [100, 20, 20, 180, 180, 255]
  focus_check(Bytes::makei(240, i => levels[i / 40].to_byte()), 8, 5)
  let held = Bytes::makei(40 * 601, fn(i) {
    if i / 40 >= 151 && i / 40 < 300 {
      b'\xff'
    } else {
      b'\x00'
    }
  })
  focus_check(held, 8, 5)
  for steps in [2, 9, 10, 11, 19, 20, 21] {
    // Adjacent changes are 1, 2, ..., steps, so adjacent ranks differ.
    let raw = Bytes::makei(40 * (steps + 1), fn(i) {
      let n = i / 40
      (n * (n + 1) / 2).to_byte()
    })
    focus_check(raw, 8, 5)
  }
}

///|
test "delivery scan keeps all 40 tile boundaries and unsigned sums" {
  // Cover all 65,536 ordered byte pairs in a full-size adjacent transition.
  for block in 0..<5 {
    focus_check(
      Bytes::makei(14400 * 3, i => {
        let pair = block * 14400 + i % 14400
        if i < 14400 {
          (pair >> 8).to_byte()
        } else {
          pair.to_byte()
        }
      }),
      160,
      90,
    )
  }
  for target in 0..<40 {
    let x0 = target % 8 * 20
    let y0 = target / 8 * 18
    focus_check(
      Bytes::makei(14400 * 4, i => {
        let x = i % 160
        let y = i / 160 % 90
        let frame = i / 14400
        if frame != 0 && x >= x0 && x < x0 + 20 && y >= y0 && y < y0 + 18 {
          (if frame == 1 { 254 } else { 255 }).to_byte()
        } else {
          (i % 14400 % 2).to_byte()
        }
      }),
      160,
      90,
    )
  }
  focus_check(
    Bytes::makei(14400 * 6, i => (i / 14400 % 2 * 255).to_byte()),
    160,
    90,
  )
  let mut state = 31719
  focus_check(
    Bytes::makei(14400 * 21, _ => {
      state = (25173 * state + 13849) % 65536
      (state >> 8).to_byte()
    }),
    160,
    90,
  )
}

///|
test "all ordered byte pairs and strict activity threshold" {
  // For each magnitude, pack every valid low byte in both directions.
  for d in 0..<256 {
    let raw = Bytes::makei(4 * 520, fn(i) {
      let p = i % 520
      let low = p / 2 % (256 - d)
      (low + (p + i / 520) % 2 * d).to_byte()
    })
    focus_check(raw, 8, 65)
  }
  let levels = [0, 50, 101, 153, 101, 50, 0, 0, 0, 0, 0]
  let raw = Bytes::makei(2200, fn(i) {
    if i % 200 == 199 {
      levels[i / 200].to_byte()
    } else {
      b'\x00'
    }
  })
  focus_check(raw, 8, 25)
}

///|
test "reject bad geometry, incomplete tails and a frame-aligned oversize buffer" {
  for
    (length, w, h) in [
      (0, 8, 5),
      (40, 8, 5),
      (80, 8, 5),
      (119, 8, 5),
      (121, 8, 5),
      (43199, 160, 90),
      (43201, 160, 90),
      (120, 0, 5),
      (120, 8, 0),
      (120, -8, -5),
      (120, 4, 10),
      (120, 8, 3),
      (45600, 160, 95),
      (192, 2147483640, 2147483640),
      (33554440, 8, 5),
    ] {
    let raw = Bytes::make(length, b'\x00')
    assert_true(@framegate.analyze_gray(raw, w, h) is None)
    assert_true(@framegate.temporal_stats(raw, w, h) is None)
  }
}

///|
test "legacy evidence preserves double rounding at the inclusive 1.5 percent seam" {
  for end in [55079, 55080, 55081] {
    let sums = [0, 183600, 183600, end]
    let raw = Bytes::makei(57600, fn(i) {
      let v = sums[i / 14400] - 255 * (i % 14400)
      if v >= 255 {
        b'\xff'
      } else if v <= 0 {
        b'\x00'
      } else {
        v.to_byte()
      }
    })
    focus_check(raw, 160, 90)
    let (w, s) = focus_reference(raw, 160, 90)
    let data : Json = {
      "profile": "kv-loop-1080p",
      "probe": {
        "format": { "duration": "10", "size": "1000" },
        "streams": [
          {
            "codec_type": "video",
            "codec_name": "h264",
            "pix_fmt": "yuv420p",
            "width": 1920,
            "height": 1080,
            "avg_frame_rate": "30/1",
            "sample_aspect_ratio": "1:1",
            "duration": "10",
          },
        ],
        "second_delta": Json(s.second_delta),
      },
      "frames": Json(w.frames),
      "scan": {
        "width": 160,
        "height": 90,
        "count": Json(w.count),
        "interior_index": Json(w.interior_index),
        "longest_hold": Json(w.longest_hold),
        "hold_start": Json(w.hold_start),
        "steps": Json(s.steps),
        "active_steps": Json(s.active_steps),
        "step_p90": Json(s.step_p90),
        "peak_tile": Json(s.peak_tile),
        "second_delta": Json(s.second_delta),
      },
    }
    guard @framegate.replay_report(1, data) is Some(Object(old)) &&
      @framegate.replay_report(2, data) is Some(Object(current)) else {
      fail("replay rejected complete scan")
    }
    assert_eq(old.get("passed"), Some(Json(end < 55080)))
    assert_eq(current.get("passed"), Some(Json(end <= 55080)))
    assert_eq(
      old.get("seam_delta"),
      Some(Json(end.to_double() / 14400.0 / 255.0)),
    )
    assert_eq(
      current.get("seam_delta"),
      Some(Json(end.to_double() / 3672000.0)),
    )
  }
}
