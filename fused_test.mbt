///|
fn check_fused(raw : Bytes, width : Int32, height : Int32) -> Unit raise {
  let (witness, stats) = @framegate.analyze_gray(raw, width, height).unwrap()
  let reference = @framegate.scan_gray(raw, width * height).unwrap()
  assert_eq(witness.count, reference.count)
  assert_eq(witness.interior_index, reference.interior_index)
  assert_eq(witness.longest_hold, reference.longest_hold)
  assert_eq(witness.hold_start, reference.hold_start)
  assert_eq(witness.frames, reference.frames)
  assert_eq(
    Json(stats),
    Json(@framegate.temporal_stats(raw, width, height).unwrap()),
  )
}

///|
test "every binary motion sequence through eight frames matches both APIs" {
  for count in 3..<=8 {
    for bits in 0..<(1 << count) {
      let raw = Bytes::makei(count * 40, fn(i) {
        if ((bits >> (i / 40)) & 1) == 0 {
          b'\x00'
        } else {
          b'\xff'
        }
      })
      check_fused(raw, 8, 5)
    }
  }
}

///|
test "nonuniform tiles and extreme valid aspect ratios match both APIs" {
  for (w, h) in [(24, 15), (32, 10), (8, 1800), (2880, 5), (160, 90)] {
    let raw = Bytes::makei(w * h * 7, fn(i) {
      let offset = i % (w * h)
      let frame = i / (w * h)
      ((offset * 73 + offset / w * 19 + frame * 37) % 256).to_byte()
    })
    check_fused(raw, w, h)
  }
}

///|
test "a larger endpoint never replaces a tied interior peak or first hold" {
  let levels = [100, 100, 20, 20, 180, 180, 255]
  let raw = Bytes::makei(40 * levels.length(), i => levels[i / 40].to_byte())
  let (witness, stats) = @framegate.analyze_gray(raw, 8, 5).unwrap()
  assert_eq(witness.interior_index, 2)
  assert_eq(witness.hold_start, 0)
  assert_eq(witness.longest_hold, 2)
  assert_eq(witness.frames.map(frame => frame[0]), [100, 20, 255])
  assert_eq(stats.second_delta, 80.0 / 255.0)
  assert_eq(stats.peak_tile, 155.0 / 255.0)
}

///|
test "exact activity threshold is inactive but still breaks a hold" {
  // Of ten steps, eight are zero. One changes the last pixel by 51
  // (exactly 0.001 of 200 * 255) and the next changes it by 52.
  let raw = Bytes::makei(200 * 11, fn(i) {
    if i % 200 != 199 || i < 200 {
      b'\x00'
    } else if i < 400 {
      b'\x33'
    } else {
      b'\x67'
    }
  })
  let (witness, stats) = @framegate.analyze_gray(raw, 8, 25).unwrap()
  assert_eq(witness.interior_index, 2)
  assert_eq(witness.hold_start, 2)
  assert_eq(witness.longest_hold, 9)
  assert_eq(stats.steps, 10)
  assert_eq(stats.active_steps, 1)
  assert_eq(stats.step_p90, 0.001)
  assert_eq(stats.second_delta, 103.0 / 200.0 / 255.0)
  assert_eq(stats.peak_tile, 103.0 / 1275.0)
}

///|
test "reject invalid geometry, incomplete input and aligned oversize buffers" {
  let raw = Bytes::make(120, b'\x00')
  for
    (w, h) in [
      (0, 5),
      (8, 0),
      (-8, -5),
      (4, 10),
      (8, 3),
      (2147483647, 2147483647),
    ] {
    assert_true(@framegate.analyze_gray(raw, w, h) is None)
  }
  for length in [0, 40, 80, 119, 121, 33554440] {
    assert_true(
      @framegate.analyze_gray(Bytes::make(length, b'\x00'), 8, 5) is None,
    )
  }
  assert_true(
    @framegate.analyze_gray(Bytes::make(160 * 95 * 3, b'\x00'), 160, 95) is None,
  )
}
