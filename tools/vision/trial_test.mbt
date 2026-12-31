///|
test "first-relative motion and structural evidence stay distinct" {
  let raw = Bytes::makei(14400 * 4, i => {
    if i / 14400 % 2 == 0 {
      b'\x00'
    } else {
      b'\x30'
    }
  })
  guard @vision.compare(raw) is Some(j) else { fail("no trial") }
  assert_true(
    j
    is {
      "seam": { "v051": true, "corrected": false, "structure": false, .. },
      "motion": { "v051": true, "corrected": false, "chain": false, .. },
      "flicker": { "mean": true, "reversal": true, .. },
      ..
    },
  )
  assert_true(@vision.compare(b"") is None)
}
