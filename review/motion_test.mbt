///|
test "aggregate equal peaks, first tied run, exact floor and seam" {
  let levels : Array[Byte] = [
    b'\x00', b'\x33', b'\xff', b'\x00', b'\xff', b'\x33', b'\x01',
  ]
  let raw = Bytes::makei(levels.length() * 57600, i => levels[i / 57600])
  let r = @review.motion320(raw, 0.2).unwrap()
  assert_eq([r.peak, r.second, r.seam, r.longest, r.start], [
    14688000, 14688000, 57600, 2, 1,
  ])
  let still = @review.motion320(Bytes::make(3 * 57600, b'\x00'), 1.0).unwrap()
  assert_true(still.longest == 0 && still.start == 0 && still.peak == 0)
}

///|
test "reject malformed planes, nonpositive and nonfinite thresholds" {
  let raw = Bytes::make(3 * 57600, b'\x00')
  for bad in [-0.1, 0.0, 1.000001, @double.not_a_number, 1.0 / 0.0] {
    assert_true(@review.motion320(raw, bad) is None)
  }
  assert_true(@review.motion320(b"", 0.1) is None)
  assert_true(@review.motion320(raw[:115200].to_owned(), 0.1) is None)
  assert_true(@review.motion320(raw[:172799].to_owned(), 0.1) is None)
  assert_true(@review.motion_sad(raw, raw) is None)
  assert_true(@review.motion_sad(raw, b"") is None)
}

///|
test "wide and narrow sums are exact at their maxima" {
  for n in [57600, 230400] {
    assert_eq(
      @review.motion_sad(Bytes::make(n, b'\xff'), Bytes::make(n, b'\x00')),
      Some(n * 255),
    )
  }
}

///|
test "shared run must be simultaneous and preserve inclusive thresholds" {
  let r = sample(55080, 220320, 0.015)
  let a = 734400
  let b = 2937600
  let x = [a, a, a, 0, 0, 0, 220320]
  let yes = r.confirm_motion(x, [b, b, b, 0, 0, 0, 881280], 0.05).unwrap()
  assert_true(
    yes.confirmed &&
    yes.joint_longest == 3 &&
    yes.joint_start == 1 &&
    yes.frames == 8,
  )
  for
    y in [
      [b, b, b - 1, 0, 0, 0, 881280],
      [b, b, b, 0, 0, 0, 881281],
      [0, b, b, b, 0, 0, 881280],
      [0, 0, 0, b, b, b, 881280],
    ] {
    assert_false(r.confirm_motion(x, y, 0.05).unwrap().confirmed)
  }
}

///|
test "mismatched counts, last SAD, disabled seam and bad ranges fail closed" {
  let r = sample(0, 0, 0.015)
  let x = [0, 0, 0, 0]
  for y in [[0, 0, 0, 1], [-1, 0, 0, 0], [14688001, 0, 0, 0], [0, 0], []] {
    assert_true(r.confirm_motion(y, x, 0.05) is None)
  }
  for y in [[-1, 0, 0, 0], [58752001, 0, 0, 0], [0, 0], []] {
    assert_true(r.confirm_motion(x, y, 0.05) is None)
  }
  for invalid in [0.0, 1.01, @double.not_a_number] {
    assert_true(r.confirm_motion(x, x, invalid) is None)
  }
  for blocked in [sample(0, 0, 0.0), sample(55081, 0, 0.015)] {
    assert_true(blocked.confirm_motion(x, x, 0.05) is None)
  }
  let bound = Array::make(2329, 0)
  assert_true(r.confirm_motion(bound, bound, 0.05) is Some(_))
  bound.push(0)
  assert_true(r.confirm_motion(bound, bound, 0.05) is None)
}
