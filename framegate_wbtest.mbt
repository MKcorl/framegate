///|
test "legacy replay and current normalization diverge at exactly the inclusive seam" {
  let p = loop_profile()
  assert_true(normalize_delta(LegacyV1, 55080.0, 14400.0) > p.seam_max)
  assert_eq(normalize_delta(CurrentV2, 55080.0, 14400.0), p.seam_max)
  assert_true(normalize_delta(CurrentV2, 55079.0, 14400.0) < p.seam_max)
  assert_true(normalize_delta(CurrentV2, 55081.0, 14400.0) > p.seam_max)
}

///|
test "a missing runner-up on a three-frame scan differs from an explicit zero" {
  let frames : Json = [[0], [255], [0]]
  let p = loop_profile()
  let sparse = finish_frames(CurrentV2, {}, frames, p, [])
  let measured = audit_motion(frames, 0.0, p)
  assert_true(sparse.passed)
  assert_false(measured.passed)
  assert_true(measured.findings.any(f => f.code == "frame.isolated"))
  assert_eq(measured.seam_delta, sparse.seam_delta)
  assert_eq(measured.motion_delta, sparse.motion_delta)
}
