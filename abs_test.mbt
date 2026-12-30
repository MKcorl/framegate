///|
test "every grayscale pair matches mathematical distance" {
  for x in 0..<256 {
    for y in 0..<256 {
      let diff = x.to_byte().to_int() - y.to_byte().to_int()
      let mask = diff >> 31
      let d = (diff ^ mask) - mask
      assert_eq(d, (x - y).abs())
      let stream = Bytes::from_array([
        x.to_byte(),
        y.to_byte(),
        x.to_byte(),
        y.to_byte(),
      ])
      let w = @framegate.scan_gray(stream, 1).unwrap()
      assert_eq(w.interior_index, 1)
      assert_eq(w.longest_hold, if x == y { 4 } else { 1 })
      assert_eq(w.frames, [[x], [y], [y]])
    }
  }
}
