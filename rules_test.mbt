///|
/// One mutation at a time. The expected result is specified in this corpus,
/// independently of the implementation. Unexpected extra errors also fail.
fn check_rule(
  probe : Json,
  frames : Json,
  profile : @framegate.Profile,
  expected : String,
) -> Unit raise {
  let r = @framegate.audit(probe, frames, profile)
  let errors = r.findings
    .filter(fn(f) { f.level == "error" })
    .map(fn(f) { f.code })
  assert_eq(errors.join(","), expected)
  assert_eq(r.passed, expected == "")
}

///|
test "isolated video rule positives and negatives" {
  let cases : Array[(String, Json, Json, String)] = [
    ("width", 1920, 1919, "video.width"),
    ("height", 1080, 1081, "video.height"),
    ("duration", "10", "9.9", "video.duration"),
    ("codec_name", "h264", "hevc", "video.codec"),
    ("pix_fmt", "yuv420p", "yuv444p", "video.pix_fmt"),
    ("avg_frame_rate", "30/1", "30000/1001", "video.fps"),
    ("sample_aspect_ratio", "2:2", "4:3", "video.sar"),
    ("tags", { "rotate": "0" }, { "rotate": "90" }, "video.rotation"),
    ("tags", { "rotate": "360" }, { "rotate": "n/a" }, "video.rotation"),
    (
      "side_data_list",
      [{ "rotation": -720 }],
      [{ "rotation": "90" }],
      "video.rotation",
    ),
    ("packet_duration", "10.0", "8.5", "video.packet_duration"),
    (
      "side_data_list",
      [{ "rotation": 0 }],
      [{ "rotation": 90 }],
      "video.rotation",
    ),
    ("disposition", { "attached_pic": 0 }, { "attached_pic": 1 }, "video.count"),
    (
      "frame_count",
      { "declared": "300", "decoded": 300 },
      { "declared": 300, "decoded": 299 },
      "video.frame_count",
    ),
  ]
  for (key, good, bad, code) in cases {
    for (value, expected) in [(good, ""), (bad, code)] {
      let probe = fixture(1920, 1080, "30/1", "10", false)
      guard probe is Object(obj) else { fail("fixture") }
      guard obj.get("streams") is Some(Array(streams)) else { fail("streams") }
      guard streams[0] is Object(v) else { fail("video") }
      v[key] = value
      check_rule(probe, motion_frames(), @framegate.loop_profile(), expected)
    }
  }
}

///|
test "isolated format and motion limits including seam equality" {
  let p = { ..@framegate.loop_profile(), motion_min: 0.20, seam_max: 0.20, }
  let ok = fixture(1920, 1080, "30/1", "10", false)
  let samples : Array[(Json, String)] = [
    ([[0], [51], [0]], ""),
    ([[0], [50], [0]], "frame.motion"),
    ([[0], [100], [51]], ""),
    ([[0], [100], [52]], "frame.seam"),
    ([[0], [100], [0, 0]], "frame.evidence"),
    ([[0], [100]], "frame.evidence"),
  ]
  for (frames, expected) in samples {
    check_rule(ok, frames, p, expected)
  }
  check_rule(ok, motion_frames(), { ..p, max_bytes: 4500000.0, }, "")
  check_rule(ok, motion_frames(), { ..p, max_bytes: 4499999.0, }, "format.size")
  check_rule(
    fixture(1920, 1080, "30/1", "9.94", false),
    motion_frames(),
    p,
    "format.duration",
  )
  check_rule(fixture(1920, 1080, "30/1", "9.95", false), motion_frames(), p, "")
  check_rule(
    fixture(1920, 1080, "30/1", "10", true),
    motion_frames(),
    p,
    "audio.forbidden",
  )
  check_rule(
    ok,
    motion_frames(),
    { ..p, audio_policy: "require", },
    "audio.required",
  )
}

///|
test "audio metadata errors are independent" {
  let cases : Array[(String, Json, Json, String)] = [
    ("codec_name", "aac", "unknown", "audio.codec"),
    ("channels", 2, 0, "audio.channels"),
    ("sample_rate", "48000", "N/A", "audio.sample_rate"),
  ]
  for (key, good, bad, code) in cases {
    for (value, expected) in [(good, ""), (bad, code)] {
      let probe = fixture(1080, 1920, "30/1", "15", true)
      guard probe is Object(obj) else { fail("fixture") }
      guard obj.get("streams") is Some(Array(streams)) else { fail("streams") }
      guard streams[1] is Object(audio) else { fail("audio") }
      audio[key] = value
      check_rule(probe, [], @framegate.vertical_profile(), expected)
    }
  }
}
