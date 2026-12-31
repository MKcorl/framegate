///|
test "hold only previous passes and never turn a rejection into a pass" {
  for a in [55079, 55080, 55081] {
    for b in [220319, 220320, 220321] {
      let r = sample(a, b, 0.015)
      let d = Some(r.at160.delta)
      assert_true(r.handoff(false, d, 0.015) == Reject)
      let result = r.handoff(true, d, 0.015)
      if a > 55080 {
        assert_true(result == Unassessed)
      } else if b > 220320 {
        assert_true(result == Review)
      } else {
        assert_true(result == Allow)
      }
    }
  }
}

///|
test "an absent, unrelated or disabled measurement cannot authorize handoff" {
  let r = sample(55080, 220320, 0.015)
  for d in [None, Some(0.014), Some(@double.not_a_number)] {
    assert_true(r.handoff(true, d, 0.015) == Unassessed)
  }
  assert_true(r.handoff(true, Some(0.015), 0.016) == Unassessed)
  assert_true(sample(0, 0, 0.0).handoff(true, Some(0.0), 0.0) == Unassessed)
}

///|
/// Sum against an all-zero plane is exactly the requested integer.
fn plane(pixels : Int32, total : Int32) -> Bytes {
  Bytes::makei(pixels, fn(i) {
    let rest = total - i * 255
    if rest >= 255 {
      b'\xff'
    } else if rest <= 0 {
      b'\x00'
    } else {
      rest.to_byte()
    }
  })
}

///|
fn sample(a : Int32, b : Int32, limit : Double) -> @review.SeamReview {
  @review.review_seam(
    Bytes::make(14400, b'\x00'),
    plane(14400, a),
    Bytes::make(57600, b'\x00'),
    plane(57600, b),
    limit,
  ).unwrap()
}

///|
test "inclusive 1.5 percent at both scales and one gray unit to either side" {
  for a in [55079, 55080, 55081] {
    for b in [220319, 220320, 220321] {
      let r = sample(a, b, 0.015)
      assert_eq(r.at160.sad, a)
      assert_eq(r.at320.sad, b)
      assert_eq(r.at160.denominator, 3672000)
      assert_eq(r.at320.denominator, 14688000)
      assert_eq(r.at160.delta, a.to_double() / 3672000.0)
      assert_eq(r.at320.delta, b.to_double() / 14688000.0)
      assert_eq(r.disagree, (a <= 55080) != (b <= 220320))
      let expected = if a <= 55080 {
        if b <= 220320 {
          "both_within"
        } else {
          "above320_only"
        }
      } else if b <= 220320 {
        "above160_only"
      } else {
        "both_above"
      }
      assert_eq(Json(r.direction), Json(expected))
    }
  }
}

///|
test "adjacent binary64 ceilings are distinct without an epsilon" {
  let below = sample(55080, 220320, 0.014999999999999998)
  assert_true(below.direction == @review.BothAbove)
  for limit in [0.015, 0.015000000000000001] {
    let r = sample(55080, 220320, limit)
    assert_true(r.direction == @review.BothWithin)
    assert_eq(r.at160.delta, 0.015)
    assert_eq(r.at320.delta, 0.015)
    assert_eq(r.seam_max, limit)
  }
}

///|
test "signed zero disables the comparison while retaining the measurements" {
  for limit in [0.0, -0.0] {
    let r = sample(0, 14688000, limit)
    assert_true(r.direction == @review.Disabled)
    assert_false(r.disagree)
    assert_eq(r.at160.delta, 0.0)
    assert_eq(r.at320.delta, 1.0)
    assert_eq(Json(r.direction), Json("disabled"))
  }
}

///|
test "nonfinite and out-of-range limits are rejected" {
  let a = Bytes::make(14400, b'\x00')
  let b = Bytes::make(57600, b'\x00')
  for
    limit in [
      @double.not_a_number, @double.infinity, @double.neg_infinity, -0.000001, 1.0000000000000002,
    ] {
    assert_true(@review.review_seam(a, a, b, b, limit) is None)
  }
}

///|
test "every endpoint length is checked even if the comparison is disabled" {
  let a = Bytes::make(14400, b'\x00')
  let b = Bytes::make(57600, b'\x00')
  for n in [0, 14399, 14401, 57600] {
    let wrong = Bytes::make(n, b'\x00')
    assert_true(@review.review_seam(wrong, a, b, b, 0.015) is None)
    assert_true(@review.review_seam(a, wrong, b, b, 0.0) is None)
  }
  for n in [0, 14400, 57599, 57601] {
    let wrong = Bytes::make(n, b'\x00')
    assert_true(@review.review_seam(a, a, wrong, b, 0.0) is None)
    assert_true(@review.review_seam(a, a, b, wrong, 0.015) is None)
  }
}

///|
test "maximum sums in opposite byte orders are exact and inclusive at one" {
  let r = @review.review_seam(
    Bytes::make(14400, b'\xff'),
    Bytes::make(14400, b'\x00'),
    Bytes::make(57600, b'\x00'),
    Bytes::make(57600, b'\xff'),
    1.0,
  ).unwrap()
  assert_eq(r.at160.sad, 3672000)
  assert_eq(r.at320.sad, 14688000)
  assert_eq(r.at160.delta, 1.0)
  assert_eq(r.at320.delta, 1.0)
  assert_true(r.direction == @review.BothWithin)
  let below = sample(3672000, 14688000, 0.9999999999999999)
  assert_true(below.direction == @review.BothAbove)
}

///|
test "all 65536 ordered byte pairs and reversed endpoint symmetry" {
  // The pair at position i is (i mod 256, floor(i/256) mod 256).
  // Independent sums: sum(abs(i%256 - i//256%256) for i in range(start,end)).
  let f = Bytes::makei(14400, i => (i % 256).to_byte())
  let l = Bytes::makei(14400, i => (i / 256).to_byte())
  let ff = Bytes::makei(57600, i => ((i + 14400) % 256).to_byte())
  let ll = Bytes::makei(57600, i => ((i + 14400) / 256 % 256).to_byte())
  let r = @review.review_seam(f, l, ff, ll, 0.35).unwrap()
  let reversed = @review.review_seam(l, f, ll, ff, 0.35).unwrap()
  assert_eq(r.at160.sad, 1493744)
  assert_eq(r.at320.sad, 4844042)
  assert_true(r.direction == @review.Above160Only)
  assert_eq(Json(r), Json(reversed))
}

///|
test "a disagreement leaves the v2 visual report unchanged" {
  let profile = @fg.loop_profile()
  let first = Bytes::make(14400, b'\x00')
  let last = plane(14400, 55080)
  let frames = Json([
    Array::make(14400, 0),
    Array::make(14400, 255),
    Array::makei(14400, i => last[i].to_int()),
  ])
  let before = @fg.audit_motion(frames, 1.0, profile)
  let r = @review.review_seam(
    first,
    last,
    Bytes::make(57600, b'\x00'),
    plane(57600, 220321),
    profile.seam_max,
  ).unwrap()
  assert_true(before.passed)
  assert_eq(before.seam_delta, Some(r.at160.delta))
  assert_true(r.disagree && r.direction == @review.Above320Only)
  assert_eq(Json(@fg.audit_motion(frames, 1.0, profile)), Json(before))
  assert_eq(@fg.evidence_version(), 2)
}
