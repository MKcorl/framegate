///|
/// Enforce the byte ceiling while draining FFmpeg. Never truncate to 900 frames.
let vision_bytes : Int32 = 900 * 160 * 90

///|
/// Flag disagreements, never override the profile or mutate its findings.
/// A short pulse may supply *two* large first-relative differences, enough
/// to satisfy the historical motion test without any supported translation.
fn vision_review(
  result : @vision.Inspection,
  profile : @lib.Profile,
  audit : @lib.Report,
) -> Array[String] {
  let reasons = []
  if profile.motion_min > 0.0 && audit.motion_delta is Some(peak) {
    let below = audit.findings.any(f => {
      f.code == "frame.motion" || f.code == "frame.isolated"
    })
    let moves = result.motion.sustained_local_motion
    if below && moves {
      reasons.push("subthreshold_translation")
    } else if !below &&
      !moves &&
      peak >= profile.motion_min &&
      result.light.peak_offset >= profile.motion_min &&
      result.light.second_residual < profile.motion_min &&
      result.light.light_steps > 0 {
      reasons.push("possible_light_only")
    }
  }
  if profile.seam_max > 0.0 &&
    audit.seam_delta is Some(delta) &&
    delta <= profile.seam_max &&
    result.shape.suspect {
    reasons.push("local_seam")
  }
  reasons
}

///|
/// Use the very same gray buffer as the strict motion scan. Diagnostics never
/// replace a contract decision or grant a second chance to a rejected file.
fn vision_decision(
  capture : Capture,
  profile : @lib.Profile,
  name : String,
  row : Map[String, Json],
) -> @review.Handoff raise {
  guard capture.gray is Some(raw) &&
    raw.length() >= 3 * 14400 &&
    raw.length() <= vision_bytes &&
    raw.length() % 14400 == 0 &&
    get(capture.scan, "count") == Json(raw.length() / 14400) else {
    raise Failure("Expected 3-900 complete 160x90 gray frames")
  }
  let audit = @lib.audit(capture.probe, capture.frames, profile)
  let base = keep(Json(audit), [
    "profile", "passed", "findings", "motion_delta", "seam_delta",
  ])
  base["file"] = Json(name)
  if profile.motion_min > 0.0 || profile.seam_max > 0.0 {
    base["scan"] = capture.scan
  }
  row["audit"] = Json::object(base)
  // Truncated media can reach EOF on a packet boundary with exit code zero.
  guard !audit.findings.any(f => f.code == "video.frame_count") else {
    raise Failure("Cannot verify the decoded frame count")
  }
  guard @vision.inspect(raw) is Some(result) else {
    raise Failure("Vision inspection unavailable")
  }
  row["vision"] = Json(result)
  row["review_reasons"] = Json(vision_review(result, profile, audit))
  if audit.passed {
    Allow
  } else {
    Reject
  }
}

///|
async fn vision_batch(
  inputs : ArrayView[String],
  profile : @lib.Profile,
) -> Int32 {
  let mut code = 0
  for input in inputs {
    let expanded = expand([input]) catch { _ => [] }
    let files = if expanded.is_empty() { [input] } else { expanded }
    for file in files {
      let name = @path.Path(file).basename().to_owned()
      let row : Map[String, Json] = {
        "schema": "framegate.vision.v1",
        "file": Json(name),
        "strict": true,
        "replayable": false,
        "audit": @json.null,
        "vision": @json.null,
        "review_reasons": @json.null,
      }
      let action : @review.Handoff = try {
        guard !expanded.is_empty() else {
          raise Failure("Expected a file or a readable directory with videos")
        }
        let capture = collect(file, true, true, true, retain_gray=true)
        vision_decision(capture, profile, name, row)
      } catch {
        e => {
          row["error"] = match e {
            Failure(msg) if msg == "ffmpeg output exceeds \{vision_bytes} bytes" =>
              "Vision inspection exceeds 900 frames"
            Failure(msg) => Json(msg)
            _ => "Cannot read local video or complete strict inspection"
          }
          Unassessed
        }
      }
      if action != Allow {
        code = 2
      }
      row["action"] = Json(action)
      row["passed"] = Json(action == Allow)
      @stdio.stdout.write(@utf8.encode(Json::object(row).stringify() + "\n"))
    }
  }
  code
}
