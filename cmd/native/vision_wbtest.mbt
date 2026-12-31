///|
async fn vision_fixture(dir : String, count : Int32) -> String {
  let file = child_path(dir, "\{count}.mp4")
  ignore(
    run("ffmpeg", [
      "-n",
      "-v",
      "error",
      "-f",
      "lavfi",
      "-i",
      "color=black:s=160x90:r=30",
      "-frames:v",
      count.to_string(),
      "-c:v",
      "mpeg4",
      "-pix_fmt",
      "yuv420p",
      file,
    ]),
  )
  file
}

///|
async test "vision requires complete planes and never truncates a long stream" {
  let dir = @fs.tmpdir(prefix="fg-vision")
  defer @fs.remove(dir, recursive=true)
  let short = collect(
    vision_fixture(dir, 2),
    true,
    true,
    true,
    retain_gray=true,
  )
  assert_true(short.gray is None)
  let long = vision_fixture(dir, 901)
  let error = try {
    ignore(collect(long, true, true, true, retain_gray=true))
    "unexpected success"
  } catch {
    Failure(msg) => msg
    e => raise e
  }
  assert_eq(error, "ffmpeg output exceeds 12960000 bytes")
  let bound = collect(
    vision_fixture(dir, 900),
    true,
    true,
    true,
    retain_gray=true,
  )
  assert_eq(bound.gray.unwrap().length(), 12960000)
  let original = collect(long, true, true, true)
  assert_true(original.gray is None && get(original.scan, "count") == Json(901))
}

///|
async test "diagnostics follow the profile, invalid counts cannot pass" {
  let dir = @fs.tmpdir(prefix="fg-vision")
  defer @fs.remove(dir, recursive=true)
  let c = collect(vision_fixture(dir, 3), true, true, true, retain_gray=true)
  let profile = {
    ..@lib.loop_profile(),
    width: 160,
    height: 90,
    duration_min: 0.09,
    duration_max: 0.11,
    video_codec: "mpeg4",
    motion_min: 0.0,
    seam_max: 0.0,
  }
  let pass = Map([])
  assert_true(vision_decision(c, profile, "3.mp4", pass) == Allow)
  assert_true(get(pass["audit"], "scan") == @json.null)
  let reject = Map([])
  assert_true(
    vision_decision(c, { ..profile, motion_min: 0.05, }, "3.mp4", reject) ==
    Reject,
  )
  assert_true(get(reject["audit"], "scan") == c.scan)
  assert_true(
    pass["vision"] != @json.null && pass["vision"] == reject["vision"],
  )
  guard get(c.probe, "streams") is Array([track]) &&
    get(track, "frame_count") is Object(counts) else {
    fail("Missing decoded count")
  }
  for invalid in [Json("three"), Json(false), Json("NaN"), Json(3.5), Json(4)] {
    counts["declared"] = invalid
    let row = Map([])
    let unavailable = try {
      ignore(vision_decision(c, profile, "3.mp4", row))
      false
    } catch {
      Failure(_) => true
      e => raise e
    }
    assert_true(
      unavailable &&
      get(row["audit"], "passed") == Json(false) &&
      !row.contains("vision"),
    )
  }
}
