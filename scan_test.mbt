///|
test "scan rejects unbounded or partial sequences" {
  for pixels in [-1, 0, 3, 4, 14401] {
    assert_true(@framegate.scan_gray(b"123456", pixels) is None)
  }
  assert_true(@framegate.scan_gray(b"1234567", 2) is None)
  assert_true(@framegate.scan_gray(Bytes::make(16777217, b'\x00'), 1) is None)
}

///|
test "scan chooses earliest tied interior maximum and preserves last" {
  let raw = Bytes::from_array([100, 100, 99, 100, 20, 180, 180, 20, 255, 255])
  let scan = @framegate.scan_gray(raw, 2).unwrap()
  assert_eq(scan.count, 5)
  assert_eq(scan.interior_index, 2)
  assert_eq(scan.frames, [[100, 100], [20, 180], [255, 255]])
  let decision = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    Json(scan.frames),
    @framegate.loop_profile(),
  )
  assert_true(has(decision, "frame.seam"))
  assert_eq(decision.motion_delta, Some(155.0 / 255.0))
}

///|
test "scan agrees with exhaustive audit on arbitrary small byte sequences" {
  for count in 3..<17 {
    for seed in 0..<12 {
      let raw = Bytes::makei(count * 8, fn(k) {
        ((seed * k * k + 17 * k + seed) % 256).to_byte()
      })
      let all = Array::makei(count, fn(i) {
        Array::makei(8, fn(j) { raw[8 * i + j].to_int() })
      })
      let scan = @framegate.scan_gray(raw, 8).unwrap()
      let probe = fixture(1920, 1080, "30/1", "10", false)
      let profile = @framegate.loop_profile()
      assert_eq(
        Json(@framegate.audit(probe, Json(scan.frames), profile)),
        Json(@framegate.audit(probe, Json(all), profile)),
      )
    }
  }
}

///|
test "constant frames still fail motion after scanning" {
  let scan = @framegate.scan_gray(Bytes::make(14400 * 3, b'\xff'), 14400).unwrap()
  assert_eq(scan.longest_hold, 3)
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    Json(scan.frames),
    @framegate.loop_profile(),
  )
  assert_true(has(r, "frame.motion"))
  assert_eq(r.motion_delta, Some(0.0))
}

///|
test "hold diagnostics include a repeated ending without merging the loop" {
  let scan = @framegate.scan_gray(b"AABCAAA", 1).unwrap()
  assert_eq(scan.longest_hold, 3)
  assert_eq(scan.hold_start, 4)
  assert_eq(scan.interior_index, 3)
}
