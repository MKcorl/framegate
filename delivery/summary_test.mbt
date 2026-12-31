///|
fn sample() -> Json {
  {
    "schema": "framegate.guard.v1",
    "file": "A.mp4",
    "strict": true,
    "replayable": false,
    "passed": true,
    "action": "allow",
    "audit": {
      "file": "A.mp4",
      "profile": "loop",
      "scan": { "count": 10 },
      "passed": true,
      "findings": [],
      "seam_delta": 0.015,
    },
    "review": {
      "direction": "both_within",
      "disagree": false,
      "seam_max": 0.015,
      "at160": { "sad": 55080, "denominator": 3672000, "delta": 0.015 },
      "at320": { "sad": 220320, "denominator": 14688000, "delta": 0.015 },
    },
  }
}

///|
fn fields(j : Json) -> Map[String, Json] {
  guard j is Object(m) else { abort("test object") }
  m
}

///|
fn held() -> Json {
  let row = sample()
  let m = fields(row)
  let r = fields(m["review"])
  r["direction"] = "above320_only"
  r["disagree"] = true
  r["at320"] = {
    "sad": 220321,
    "denominator": 14688000,
    "delta": Json(220321.0 / 14688000.0),
  }
  m["passed"] = false
  m["action"] = "review"
  row
}

///|
fn refused() -> Json {
  let row = sample()
  let m = fields(row)
  m["action"] = "reject"
  m["passed"] = false
  m["audit"] = {
    "file": "A.mp4",
    "profile": "loop",
    "passed": false,
    "motion_delta": 0.001,
    "seam_delta": 0.015,
    "scan": { "count": 10 },
    "findings": [{ "code": "frame.motion", "level": "error" }],
  }
  row
}

///|
fn restored() -> Json {
  let row = refused()
  let m = fields(row)
  m["schema"] = "framegate.motion.v1"
  m["action"] = "allow"
  m["passed"] = true
  m["motion"] = {
    "confirmed": true,
    "frames": 10,
    "motion_min": 0.05,
    "joint_start": 1,
    "joint_longest": 3,
    "at320": {
      "peak": 900000,
      "second": 734400,
      "seam": 220320,
      "longest": 3,
      "start": 1,
    },
    "at640": {
      "peak": 3600000,
      "second": 2937600,
      "seam": 881280,
      "longest": 3,
      "start": 1,
    },
  }
  m["activity"] = {
    "supported": true,
    "start": 1,
    "step_end": 2,
    "span_seconds": 0.1,
    "step320": 165600,
    "step640": 662400,
  }
  row
}

///|
test "accumulate top-level actions, including a restored audit and missing measurement" {
  let missing : Json = {
    "file": "missing.mp4",
    "schema": "framegate.motion.v1",
    "strict": true,
    "passed": false,
    "action": "unassessed",
    "error": "cannot decode",
    "replayable": false,
  }
  let mut total = @delivery.GuardSummary::empty()
  for row in [sample(), held(), refused(), restored(), missing] {
    total = total.add_line(row.stringify()).unwrap()
  }
  let counts : Json = {
    "total": 5,
    "allow": 2,
    "review": 1,
    "reject": 1,
    "unassessed": 1,
    "restored": 1,
    "errors": 1,
  }
  assert_eq(Json(total), counts)
}

///|
test "reject malformed JSON, duplicate keys and ambiguous envelope values" {
  let empty = @delivery.GuardSummary::empty()
  for
    invalid in [
      "",
      "{",
      "false",
      "{\"passed\":0," + sample().stringify()[1:].to_owned(),
    ] {
    assert_true(empty.add_line(invalid) is None)
  }
  let wrong : Map[String, Json] = {
    "file": "B.mp4",
    "strict": 1,
    "passed": false,
    "action": "pass",
    "replayable": true,
    "schema": "unknown",
    "error": "partial",
  }
  for k, v in wrong {
    let x = sample()
    fields(x)[k] = v
    assert_true(@delivery.disposition(x) is None)
  }
}

///|
test "exact integer seam measurement and strict review disposition" {
  for key in ["profile", "scan"] {
    let partial = sample()
    fields(fields(partial)["audit"]).remove(key)
    assert_true(@delivery.disposition(partial) is None)
  }
  let disabled = sample()
  let review = fields(fields(disabled)["review"])
  review["direction"] = "disabled"
  review["seam_max"] = 0
  assert_true(@delivery.disposition(disabled) is None)
  let row = held()
  let r = fields(fields(row)["review"])
  fields(r["at320"])["sad"] = 220320
  assert_true(@delivery.disposition(row) is None)
  let other = sample()
  fields(fields(other)["review"])["disagree"] = true
  assert_true(@delivery.disposition(other) is None)
}

///|
test "error on a refused file is counted once and never becomes allow" {
  let row = refused()
  fields(row)["error"] = "motion input changed"
  let result = @delivery.GuardSummary::empty().add(row).unwrap()
  assert_eq(result.reject, 1)
  assert_eq(result.errors, 1)
  let fake = restored()
  fields(fake)["error"] = "partial"
  assert_true(@delivery.disposition(fake) is None)
}

///|
test "a motion exception cannot hide other errors, unsafe restores, or missing proof" {
  let extra = restored()
  fields(fields(extra)["audit"])["findings"] = [
    { "code": "video.duration", "level": "error" },
  ]
  assert_true(@delivery.disposition(extra) is None)
  let no_proof = restored()
  fields(no_proof).remove("activity")
  assert_true(@delivery.disposition(no_proof) is None)
  let wrong = restored()
  fields(wrong)["schema"] = "framegate.guard.v1"
  assert_true(@delivery.disposition(wrong) is None)
  let cases : Map[String, Json] = {
    "supported": false,
    "start": 0,
    "step_end": 6,
    "step320": 14688,
    "step640": 58752,
    "span_seconds": 0,
  }
  for k, v in cases {
    let row = restored()
    fields(fields(row)["activity"])[k] = v
    assert_true(@delivery.disposition(row) is None)
  }
  let high = restored()
  fields(fields(fields(high)["motion"])["at640"])["seam"] = 881281
  assert_true(@delivery.disposition(high) is None)
}
