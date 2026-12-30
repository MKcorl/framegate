///|
test "one local flash changes two steps but has high tile contrast" {
  let raw = Bytes::makei(40 * 30, fn(i) {
    if i == 7 * 40 + 39 {
      b'\xff'
    } else {
      b'\x00'
    }
  })
  let stats = @framegate.temporal_stats(raw, 8, 5).unwrap()
  assert_eq(stats.steps, 29)
  assert_eq(stats.active_steps, 2)
  assert_eq(stats.second_delta, 0.0)
  assert_eq(stats.step_p90, 0.0)
  assert_eq(stats.peak_tile, 1.0)
}

///|
test "uniform alternating frames have full changes at every scale" {
  let raw = Bytes::makei(160 * 90 * 4, fn(i) {
    if i / 14400 % 2 == 0 {
      b'\xff'
    } else {
      b'\x00'
    }
  })
  let stats = @framegate.temporal_stats(raw, 160, 90).unwrap()
  assert_eq(stats.active_steps, 3)
  assert_eq(stats.second_delta, 1.0)
  assert_eq(stats.step_p90, 1.0)
  assert_eq(stats.peak_tile, 1.0)
}

///|
test "invalid tile geometry and partial frames" {
  let raw = Bytes::make(121, b'\x00')
  for (w, h) in [(8, 5), (0, 0), (-8, -5), (7, 5), (8, 3), (14400, 14400)] {
    assert_true(@framegate.temporal_stats(raw, w, h) is None)
  }
}
