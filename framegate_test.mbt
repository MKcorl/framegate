///|
fn fixture(
  width : Int32,
  height : Int32,
  fps : String,
  duration : String,
  audio : Bool,
) -> Json {
  let streams : Array[Json] = [
    {
      "codec_type": "video",
      "codec_name": "h264",
      "pix_fmt": "yuv420p",
      "width": Json(width),
      "height": Json(height),
      "avg_frame_rate": Json(fps),
      "r_frame_rate": Json(fps),
    },
  ]
  if audio {
    streams.push({
      "codec_type": "audio",
      "codec_name": "aac",
      "channels": 2,
      "sample_rate": "48000",
    })
  }
  {
    "streams": Json::array(streams),
    "format": { "duration": Json(duration), "size": "4500000" },
  }
}

///|
fn motion_frames() -> Json {
  [[20, 30, 40, 50], [90, 100, 110, 120], [20, 30, 40, 50]]
}

///|
fn has(r : @framegate.Report, code : String) -> Bool {
  for f in r.findings {
    if f.code == code {
      return true
    }
  }
  false
}

///|
test "valid loop" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10.000", false),
    motion_frames(),
    @framegate.loop_profile(),
  )
  assert_true(r.passed)
  assert_true(r.motion_delta.unwrap_or(0.0) > 0.25)
  assert_eq(r.seam_delta, Some(0.0))
}

///|
test "still image mistaken for video" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [[10, 20], [10, 20], [10, 20]],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.motion"))
}

///|
test "broken seam" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [[10, 20], [100, 150], [100, 150]],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.seam"))
}

///|
test "wrong dimensions fps duration audio" {
  let r = @framegate.audit(
    fixture(1280, 720, "30000/1001", "8", true),
    motion_frames(),
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  for
    code in [
      "video.width", "video.height", "video.fps", "format.duration", "audio.forbidden",
    ] {
    assert_true(has(r, code))
  }
}

///|
test "unknown measurements fail closed" {
  let r = @framegate.audit(
    fixture(1920, 1080, "0/0", "N/A", false),
    motion_frames(),
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "video.fps"))
  assert_true(has(r, "format.duration"))
}

///|
test "missing frames" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.evidence"))
}

///|
test "malformed frame" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [[1, 2], [50, 100], [1, 2, 3]],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.evidence"))
}

///|
test "vertical ad" {
  let r = @framegate.audit(
    fixture(1080, 1920, "30/1", "20", true),
    [],
    @framegate.vertical_profile(),
  )
  assert_true(r.passed)
  assert_false(
    @framegate.audit(
      fixture(1080, 1920, "30/1", "20", false),
      [],
      @framegate.vertical_profile(),
    ).passed,
  )
}

///|
test "duplicate profile admitted by no parser" {
  assert_true(
    @framegate.audit_json(
      "{\"profile\":\"kv-loop-1080p\",\"profile\":\"vertical-ad-1080p\"}",
    ).contains("input.invalid"),
  )
}

///|
test "unknown profile" {
  assert_true(
    @framegate.audit_json("{\"profile\":\"x\"}").contains("profile.unknown"),
  )
}

///|
test "4k stock preset" {
  let r = @framegate.audit(
    fixture(3840, 2160, "30/1", "10", false),
    motion_frames(),
    @framegate.stock_profile(),
  )
  assert_true(r.passed)
}

///|
test "invalid pixel sample range" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [[0, 1], [20, 300], [0, 1]],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.evidence"))
}

///|
test "too subtle" {
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    [[20, 30], [26, 37], [20, 30]],
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "frame.motion"))
}

///|
test "missing format blocks delivery" {
  let r = @framegate.audit(
    { "streams": [] },
    motion_frames(),
    @framegate.loop_profile(),
  )
  assert_false(r.passed)
  assert_true(has(r, "format.duration"))
  assert_true(has(r, "format.size"))
  assert_true(has(r, "video.count"))
}

///|
test "too large and wrong codec" {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "hevc",
        "pix_fmt": "yuv444p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "r_frame_rate": "30/1",
      },
    ],
    "format": { "duration": "10", "size": "100000001" },
  }
  let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
  assert_false(r.passed)
  assert_true(has(r, "format.size"))
  assert_true(has(r, "video.codec"))
  assert_true(has(r, "video.pix_fmt"))
}

///|
test "rotation requires explicit normalization" {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "r_frame_rate": "30/1",
        "side_data_list": [{ "rotation": 90 }],
      },
    ],
    "format": { "duration": "10", "size": "1000" },
  }
  let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
  assert_false(r.passed)
  assert_true(has(r, "video.rotation"))
}

///|
test "invalid profile policy" {
  let p = { ..@framegate.loop_profile(), audio_policy: "maybe", }
  let r = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    motion_frames(),
    p,
  )
  assert_false(r.passed)
  assert_true(has(r, "profile.invalid"))
}

///|
test "nominal and average disagree" {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "r_frame_rate": "60/1",
      },
    ],
    "format": { "duration": "10", "size": "1000" },
  }
  let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
  assert_true(r.passed)
  assert_true(has(r, "video.vfr"))
}

///|
test "required audio track must have known technical metadata" {
  let p = @framegate.vertical_profile()
  let video : Json = {
    "codec_type": "video",
    "codec_name": "h264",
    "pix_fmt": "yuv420p",
    "width": 1080,
    "height": 1920,
    "avg_frame_rate": "30/1",
  }
  let probe : Json = {
    "streams": [
      video,
      {
        "codec_type": "audio",
        "codec_name": "unknown",
        "channels": 0,
        "sample_rate": "N/A",
      },
    ],
    "format": { "duration": "20.0", "size": "1000" },
  }
  let r = @framegate.audit(probe, [], p)
  assert_false(r.passed)
  assert_true(has(r, "audio.codec"))
  assert_true(has(r, "audio.channels"))
  assert_true(has(r, "audio.sample_rate"))
}

///|
test "fractional audio channels and sample rate are invalid" {
  let p = @framegate.vertical_profile()
  let video : Json = {
    "codec_type": "video",
    "codec_name": "h264",
    "pix_fmt": "yuv420p",
    "width": 1080,
    "height": 1920,
    "avg_frame_rate": "30/1",
  }
  let probe : Json = {
    "streams": [
      video,
      {
        "codec_type": "audio",
        "codec_name": "aac",
        "channels": 1.5,
        "sample_rate": 44100.5,
      },
    ],
    "format": { "duration": "20.0", "size": "1000" },
  }
  let r = @framegate.audit(probe, [], p)
  assert_false(r.passed)
  assert_true(has(r, "audio.channels"))
  assert_true(has(r, "audio.sample_rate"))
}

///|
test "anamorphic pixels change displayed dimensions" {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "sample_aspect_ratio": "4:3",
      },
    ],
    "format": { "duration": "10", "size": "1000" },
  }
  let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
  assert_false(r.passed)
  assert_true(has(r, "video.sar"))
}

///|
test "empty or unknown video contract fields are not valid profiles" {
  let probe = fixture(1920, 1080, "30/1", "10", false)
  for
    p in [
      { ..@framegate.loop_profile(), name: " ", },
      { ..@framegate.loop_profile(), video_codec: "", },
      { ..@framegate.loop_profile(), pixel_format: "unknown", },
    ] {
    let r = @framegate.audit(probe, motion_frames(), p)
    assert_false(r.passed)
    assert_true(has(r, "profile.invalid"))
  }
}

///|
test "attached artwork is not a playable video stream" {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "disposition": { "attached_pic": 1 },
      },
    ],
    "format": { "duration": "10", "size": "1000" },
  }
  let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
  assert_false(r.passed)
  assert_true(has(r, "video.count"))
  assert_true(has(r, "video.cover_art"))
}

///|
fn check_picture_duration(duration : Json) -> @framegate.Report {
  let probe : Json = {
    "streams": [
      {
        "codec_type": "video",
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "width": 1920,
        "height": 1080,
        "avg_frame_rate": "30/1",
        "sample_aspect_ratio": "1:1",
        "duration": duration,
      },
    ],
    "format": { "duration": "10", "size": "1000" },
  }
  @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
}

///|
test "picture duration uses both inclusive contract limits" {
  for value in ([9.95, "10.050000"] : Array[Json]) {
    assert_true(check_picture_duration(value).passed)
  }
  for value in (["9.949", 10.051] : Array[Json]) {
    let r = check_picture_duration(value)
    assert_false(r.passed)
    assert_true(has(r, "video.duration"))
    assert_false(has(r, "format.duration"))
  }
}

///|
test "unmeasurable picture duration fails but legacy data still replays" {
  for value in ([Json::null(), "N/A", 0, "-1"] : Array[Json]) {
    let r = check_picture_duration(value)
    assert_false(r.passed)
    assert_true(has(r, "video.duration"))
  }
  let legacy = @framegate.audit(
    fixture(1920, 1080, "30/1", "10", false),
    motion_frames(),
    @framegate.loop_profile(),
  )
  assert_true(legacy.passed)
  assert_false(has(legacy, "video.duration"))
}

///|
test "frame-rate tolerance includes exactly one millihertz either side" {
  for
    (rate, ok) in [
      ("30001/1000", true),
      ("29999/1000", true),
      ("30002/1000", false),
      ("29998/1000", false),
    ] {
    let r = @framegate.audit(
      fixture(1920, 1080, rate, "10", false),
      motion_frames(),
      @framegate.loop_profile(),
    )
    assert_eq(r.passed, ok)
    assert_eq(has(r, "video.fps"), !ok)
  }
}

///|
test "declared and decoded counts must be equal positive integers when collected" {
  let cases : Array[(Json, Bool)] = [
    ({ "declared": 45, "decoded": 30, "packets": 45, "discarded": 15 }, true),
    ({ "declared": 45, "decoded": 30, "packets": 44, "discarded": 15 }, false),
    ({ "declared": 45, "decoded": 30, "packets": 45, "discarded": 14 }, false),
    ({ "declared": "300", "decoded": 300 }, true),
    ({ "declared": 300, "decoded": "299" }, false),
    ({ "declared": 300, "decoded": 301 }, false),
    ({ "declared": 300 }, false),
    ({ "declared": 0, "decoded": 0 }, false),
    ({ "declared": 1.5, "decoded": 1.5 }, false),
  ]
  for (counts, ok) in cases {
    let probe : Json = {
      "streams": [
        {
          "codec_type": "video",
          "width": 1920,
          "height": 1080,
          "codec_name": "h264",
          "pix_fmt": "yuv420p",
          "avg_frame_rate": "30/1",
          "frame_count": counts,
        },
      ],
      "format": { "duration": "10", "size": 1000 },
    }
    let r = @framegate.audit(probe, motion_frames(), @framegate.loop_profile())
    assert_eq(r.passed, ok)
    assert_eq(has(r, "video.frame_count"), !ok)
  }
}
