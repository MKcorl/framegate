///|
// Byte planes with exactly the requested integer sum. Avoid deriving the
// expected decisions by calling the gate under test.
fn plane_sum(total : Int32) -> Array[Int32] {
  Array::makei(14400, fn(i) {
    let rest = total - 255 * i
    if rest >= 255 {
      255
    } else if rest > 0 {
      rest
    } else {
      0
    }
  })
}

///|
fn boundary_frames(peak : Int32, seam : Int32) -> Json {
  Json([plane_sum(0), plane_sum(peak), plane_sum(seam)])
}

///|
test "160x90 seam ceiling includes the exact fraction but excludes one more gray unit" {
  let p = @framegate.loop_profile()
  let probe = fixture(1920, 1080, "30/1", "10", false)
  for total in [55079, 55080, 55081] {
    let frames = boundary_frames(183600, total)
    let r = @framegate.audit(probe, frames, p)
    assert_eq(r.passed, total <= 55080)
    assert_eq(has(r, "frame.seam"), total > 55080)
    assert_eq(r.seam_delta, Some(total.to_double() / 3672000.0))
    let visual = @framegate.audit_motion(frames, 0.05, p)
    assert_eq(visual.passed, r.passed)
    assert_eq(visual.seam_delta, r.seam_delta)
  }
}

///|
test "adjacent binary64 profile limits are distinct and no epsilon is used" {
  let frames = boundary_frames(73440, 55080)
  for
    (ceiling, ok) in [
      (0.014999999999999998, false),
      (0.015, true),
      (0.015000000000000001, true),
    ] {
    let p = {
      ..@framegate.loop_profile(),
      seam_max: ceiling,
      motion_min: 0.02,
    }
    let r = @framegate.audit_motion(frames, 0.02, p)
    assert_eq(r.passed, ok)
    assert_eq(r.seam_delta, Some(0.015))
    assert_eq(r.motion_delta, Some(0.02))
  }
  for
    (floor, ok) in [
      (0.019999999999999997, true),
      (0.02, true),
      (0.020000000000000004, false),
    ] {
    let p = { ..@framegate.loop_profile(), motion_min: floor, }
    let r = @framegate.audit_motion(frames, 0.02, p)
    assert_eq(r.passed, ok)
    assert_eq(has(r, "frame.motion"), !ok)
  }
}

///|
test "the runner-up and peak use the same denominator even when tied" {
  let p = { ..@framegate.loop_profile(), motion_min: 0.02, }
  for total in [73439, 73440, 73441] {
    let values = [
      plane_sum(0),
      plane_sum(73441),
      plane_sum(total),
      plane_sum(0),
    ]
    let bytes = Bytes::makei(57600, fn(i) {
      values[i / 14400][i % 14400].to_byte()
    })
    let (w, stats) = @framegate.analyze_gray(bytes, 160, 90).unwrap()
    assert_eq(stats.second_delta, total.to_double() / 3672000.0)
    let r = @framegate.audit_motion(Json(w.frames), stats.second_delta, p)
    assert_eq(has(r, "frame.isolated"), total < 73440)
    assert_eq(r.passed, total >= 73440)
  }
}

///|
test "replay keeps the v1 double rounding and never substitutes the new decision" {
  let spec = fixture(1920, 1080, "30/1", "10", false)
  guard spec is Object(probe) else { fail("expected probe") }
  probe["second_delta"] = Json(0.05)
  let data : Json = {
    "profile": "kv-loop-1080p",
    "probe": spec,
    "frames": boundary_frames(183600, 55080),
    "scan": {
      "width": 160,
      "height": 90,
      "count": 4,
      "steps": 3,
      "second_delta": 0.05,
      "interior_index": 1,
      "longest_hold": 2,
      "hold_start": 1,
      "active_steps": 2,
      "step_p90": 0.05,
      "peak_tile": Json(5.0 / 18.0),
    },
  }
  assert_eq(@framegate.evidence_version(), 2)
  let first = @framegate.replay_report(1, data).unwrap()
  let second = @framegate.replay_report(2, data).unwrap()
  guard first is Object(old) && second is Object(current) else {
    fail("bad shape")
  }
  assert_eq(old.get("passed"), Some(Json(false)))
  assert_eq(current.get("passed"), Some(Json(true)))
  assert_eq(old.get("seam_delta"), Some(Json(0.015000000000000001)))
  assert_eq(current.get("seam_delta"), Some(Json(0.015)))
  let invalid : Array[Json] = [0, -1, 1.5, 3, "2", true, [], {}, null]
  for version in invalid {
    assert_true(@framegate.replay_report(version, data) is None)
  }
  assert_true(@framegate.replay_report(2, {}) is None)
}

///|
test "replaying a scan binds the runner-up to its exact version and probe" {
  let frames = boundary_frames(183600, 0)
  let make = fn(delta : Double, copy : Double) -> Json {
    {
      "profile": "kv-loop-1080p",
      "probe": { "second_delta": Json(copy) },
      "frames": frames,
      "scan": {
        "width": 160,
        "height": 90,
        "count": 4,
        "steps": 3,
        "interior_index": 1,
        "longest_hold": 1,
        "hold_start": 0,
        "active_steps": 3,
        "step_p90": 0.05,
        "peak_tile": Json(5.0 / 18.0),
        "second_delta": Json(delta),
      },
    }
  }
  let old = make(0.019999999999999997, 0.019999999999999997)
  let current = make(0.02, 0.02)
  assert_true(@framegate.replay_report(1, old) is Some(_))
  assert_true(@framegate.replay_report(2, old) is None)
  assert_true(@framegate.replay_report(1, current) is None)
  assert_true(@framegate.replay_report(2, current) is Some(_))
  assert_true(@framegate.replay_report(2, make(0.02, 0.01)) is None)
  assert_true(
    @framegate.replay_report(
      2,
      make(0.020000000000000004, 0.020000000000000004),
    )
    is None,
  )
}

///|
test "the visual-only entry rejects incomplete frames and inconsistent runner-ups" {
  let frames : Json = [[0], [51], [0]]
  let p = @framegate.loop_profile()
  for d in [-0.01, 0.201, 1.01, 0.0 / 0.0] {
    assert_true(has(@framegate.audit_motion(frames, d, p), "frame.evidence"))
  }
  assert_true(
    has(@framegate.audit_motion([[1], [1]], 0.1, p), "frame.evidence"),
  )
  for
    spec in [
      { ..p, seam_max: -0.1, },
      { ..p, motion_min: 1.1, },
      { ..p, seam_max: 0.0, motion_min: 0.0, },
    ] {
    assert_true(
      has(@framegate.audit_motion(frames, 0.1, spec), "profile.invalid"),
    )
  }
  let off = { ..p, motion_min: 0.0, }
  assert_true(has(@framegate.audit_motion(frames, 0.3, off), "frame.evidence"))
  assert_true(@framegate.audit_motion(frames, 0.0, off).passed)
}
