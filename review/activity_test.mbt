///|
fn milliseconds(pts : Array[Double]) -> @review.PresentationClock {
  { pts, num: 1.0, den: 1000.0, }
}

///|
test "timestamps and active step inside the same triple" {
  let a : @review.MotionTrace = {
    from_first: [734400, 734400, 734400, 0],
    adjacent: [734400, 14688, 14689, 734400],
  }
  let b : @review.MotionTrace = {
    from_first: [2937600, 2937600, 2937600, 0],
    adjacent: [2937600, 58752, 58753, 2937600],
  }
  let ts = milliseconds([0.0, 250.0, 375.0, 500.0, 1000.0])
  let hit = @review.check_activity(a, b, ts, 4.0, 0.05).unwrap()
  assert_true(hit.supported && hit.start == 1 && hit.step_end == 3)
  assert_eq(hit.span_seconds, 0.25)
  // 0.5 - 0.4 as floating seconds is below 0.1. Preserve equality in ticks.
  for end in [499.0, 500.0, 501.0] {
    let window = milliseconds([0.0, 400.0, 450.0, end, 900.0])
    assert_eq(
      @review.check_activity(a, b, window, 10.0, 0.05).unwrap().supported,
      end >= 500.0,
    )
  }
  for den in [0.0, -1.0, 1.5, 1.0 / 0.0] {
    let broken : @review.PresentationClock = { ..ts, den, }
    assert_true(@review.check_activity(a, b, broken, 10.0, 0.05) is None)
  }
  let huge : @review.PresentationClock = { ..ts, num: 9007199254740991.0, }
  assert_true(@review.check_activity(a, b, huge, 10.0, 0.05) is None)
  assert_false(
    @review.check_activity(
      a,
      b,
      milliseconds([0.0, 250.0, 251.0, 252.0, 1000.0]),
      4.0,
      0.05,
    ).unwrap().supported,
  )
  let still : @review.MotionTrace = { ..a, adjacent: [734400, 0, 0, 734400], }
  assert_false(
    @review.check_activity(still, b, ts, 4.0, 0.05).unwrap().supported,
  )
  let alternate : @review.MotionTrace = {
    ..b,
    adjacent: [2937600, 58753, 58752, 2937600],
  }
  assert_false(
    @review.check_activity(a, alternate, ts, 4.0, 0.05).unwrap().supported,
  )
}

///|
test "missing or inconsistent activity cannot support recovery" {
  let a : @review.MotionTrace = {
    from_first: [734400, 734400, 734400, 0],
    adjacent: [734400, 0, 15000, 734400],
  }
  let b : @review.MotionTrace = {
    from_first: [2937600, 2937600, 2937600, 0],
    adjacent: [2937600, 0, 60000, 2937600],
  }
  let ts = milliseconds([0.0, 100.0, 200.0, 300.0, 400.0])
  for
    bad in [
      [0.0, 1.0, 2.0],
      [0.0, 1.0, 2.0, 3.0, 3.0],
      [0.0, 1.0, 2.0, 3.0, 0.0],
      [0.0, 1.0, 2.0, 3.0, 0.0 / 0.0],
      [0.0, 1.0, 2.0, 3.0, 3.5],
      [-9007199254740991.0, 0.0, 1.0, 2.0, 3.0],
    ] {
    assert_true(
      @review.check_activity(a, b, milliseconds(bad), 10.0, 0.05) is None,
    )
  }
  for
    bad in [
      [],
      [734401, 0, 15000, 734400],
      [734400, 0, 14688001, 734400],
      [734400, 0, -1, 734400],
    ] {
    let altered : @review.MotionTrace = { ..a, adjacent: bad, }
    assert_true(@review.check_activity(altered, b, ts, 10.0, 0.05) is None)
  }
  assert_true(@review.check_activity(a, b, ts, 0.0, 0.05) is None)
  assert_true(@review.check_activity(a, b, ts, 10.0, 1.1) is None)
}

///|
test "later active window may qualify after frozen or compressed windows" {
  let a : @review.MotionTrace = {
    from_first: [734400, 734400, 734400, 734400, 734400],
    adjacent: [734400, 0, 0, 20000, 0],
  }
  let b : @review.MotionTrace = {
    from_first: [2937600, 2937600, 2937600, 2937600, 2937600],
    adjacent: [2937600, 0, 0, 80000, 0],
  }
  let hit = @review.check_activity(
    a,
    b,
    milliseconds([0.0, 100.0, 200.0, 201.0, 202.0, 500.0]),
    10.0,
    0.05,
  ).unwrap()
  assert_true(hit.supported && hit.start == 3 && hit.step_end == 4)
}
