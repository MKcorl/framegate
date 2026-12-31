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
  let ts = [0.0, 0.25, 0.375, 0.5, 1.0]
  let hit = @review.check_activity(a, b, ts, 4.0, 0.05).unwrap()
  assert_true(hit.supported && hit.start == 1 && hit.step_end == 3)
  assert_eq(hit.span_seconds, 0.25)
  assert_false(
    @review.check_activity(a, b, [0.0, 0.25, 0.251, 0.252, 1.0], 4.0, 0.05).unwrap().supported,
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
  let ts = [0.0, 0.1, 0.2, 0.3, 0.4]
  for
    bad in [
      [0.0, 0.1, 0.2],
      [0.0, 0.1, 0.2, 0.3, 0.3],
      [0.0, 0.1, 0.2, 0.3, 0.0],
      [0.0, 0.1, 0.2, 0.3, 0.0 / 0.0],
    ] {
    assert_true(@review.check_activity(a, b, bad, 10.0, 0.05) is None)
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
    [0.0, 0.1, 0.2, 0.201, 0.202, 0.5],
    10.0,
    0.05,
  ).unwrap()
  assert_true(hit.supported && hit.start == 3 && hit.step_end == 4)
}
