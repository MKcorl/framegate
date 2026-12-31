///|
test "endpoint count, numbering and exact witness are required" {
  let pixels = Json(Array::make(14400, 0))
  let frames : Json = [pixels, pixels, pixels]
  let good = Bytes::makei(172800, i => if i == 200 { b'\xff' } else { b'\x00' })
  let r = check_endpoints(good, frames, 0.015)
  assert_true(r.at160.sad == 0 && r.at320.sad == 0)
  for
    data in [
      good[:86400].to_owned(),
      good[:172799].to_owned(),
      Bytes::make(172801, b'\x00'),
      Bytes::make(172800, b'\x00'),
      ..[0, 86400 + 200, 86400 + 89 * 320 + 159].map(p => {
        Bytes::makei(172800, i => if p == i { b'\xff' } else { good[i] })
      }),
    ] {
    let rejected = try {
      ignore(check_endpoints(data, frames, 0.015))
      false
    } catch {
      Failure(_) => true
      err => raise err
    }
    assert_true(rejected)
  }
}
