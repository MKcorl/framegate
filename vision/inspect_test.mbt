///|
test "public inspection rejects truncated, short and overlong input" {
  for size in [0, 14400 * 2, 14400 * 3 - 1, 14400 * 3 + 1, 14400 * 901] {
    assert_true(@vision.inspect(Bytes::make(size, b'\x00')) is None)
  }
}

///|
test "a constant exposure shift leaves spatial and motion evidence unchanged" {
  let sequence = fn(offset : Int32) {
    Bytes::makei(14400 * 12, i => {
      let t = i / 14400
      let x = i % 160 - t
      let y = i % 14400 / 160
      let on = x >= 50 && x < 78 && y >= 32 && y < 58
      (offset + (if on { 160 } else { 24 })).to_byte()
    })
  }
  let a = @vision.inspect(sequence(0)).unwrap()
  let b = @vision.inspect(sequence(30)).unwrap()
  assert_true(a.motion.sustained_local_motion)
  assert_true(a.shape.suspect)
  assert_true(Json(a) == Json(b))
}

///|
test "closed illumination pulse has no residual shape or translation" {
  let raw = Bytes::makei(9 * 14400, i => {
    let t = i / 14400
    let base = i % 160
    (base + (if t == 0 || t == 8 { 36 } else { 0 })).to_byte()
  })
  let r = @vision.inspect(raw).unwrap()
  assert_eq(r.light.cyclic_exposure_pulses, 1)
  assert_eq(r.light.peak_residual, 0.0)
  assert_false(r.shape.suspect)
  assert_false(r.motion.sustained_local_motion)
}
