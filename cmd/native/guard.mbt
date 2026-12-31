///|
/// Each endpoint contains an unscaled 160×90 gray plane padded to width 320,
/// then the independent 320×180 plane. The padding carries a first-frame mark.
/// Reinitializing the filter graph mid-stream must not fake the last endpoint.
fn checked_plane(data : Bytes, base : Int32, witness : Json) -> Bytes raise {
  guard witness is Array(pixels) &&
    pixels.length() == 14400 &&
    (data[base + 200] > b'\x80') == (base == 0) else {
    fail("Missing endpoint or restarted frame numbering")
  }
  let plane = Bytes::makei(14400, i => data[base + i / 160 * 320 + i % 160])
  for i in 0..<14400 {
    guard pixels[i] is Number(n, ..) && n == plane[i].to_int().to_double() else {
      fail("Endpoint differs from the original scan")
    }
  }
  plane
}

///|
/// Share the strict all-video/all-audio null pass. Send only two endpoint
/// pairs to stdout. A short pass fails the length check and excess frames
/// selected by gte() overflow the bounded pipe. No seeking or looping.
async fn strict_endpoints(
  file : String,
  index : Int32,
  count : Int32,
  frames : Json,
  ceiling : Double,
) -> @review.SeamReview {
  let filter = "select=eq(n\\,0)+gte(n\\,\{count - 1}),split=2[lo][hi];" +
    "[lo]scale=160:90:flags=area,format=gray,pad=320:90:0:0," +
    "drawbox=x=192:y=0:w=16:h=16:c=white:t=fill:enable=eq(n\\,0)[small];" +
    "[hi]scale=320:180:flags=area,format=gray[large];[small][large]vstack"
  let data = run(
    "ffmpeg",
    [
      "-v",
      "error",
      "-xerror",
      ..local_input,
      "-i",
      file,
      "-map",
      "0:v",
      "-map",
      "0:a?",
      "-f",
      "null",
      "-",
      "-map",
      "0:\{index}",
      "-vf",
      filter,
      "-fps_mode",
      "passthrough",
      "-f",
      "rawvideo",
      "-pix_fmt",
      "gray",
      "-",
    ],
    limit=172800,
  )
  check_endpoints(data, frames, ceiling)
}

///|
fn check_endpoints(
  data : Bytes,
  frames : Json,
  ceiling : Double,
) -> @review.SeamReview raise {
  guard data.length() == 172800 && frames is Array([first, _, last]) else {
    fail("Incomplete endpoint pair")
  }
  let a = checked_plane(data, 0, first)
  let b = checked_plane(data, 86400, last)
  guard @review.review_seam(
      a,
      b,
      data[28800:86400].to_owned(),
      data[115200:].to_owned(),
      ceiling,
    )
    is Some(result) else {
    fail("Invalid seam measurement")
  }
  result
}

///|
async fn guard_batch(files : Array[String], profile : @lib.Profile) -> Int32 {
  let mut code = 0
  for file in files {
    let name = @path.Path(file).basename().to_owned()
    let row : Map[String, Json] = {
      "schema": "framegate.guard.v1",
      "file": Json(name),
      "strict": true,
      "replayable": false,
    }
    let action : @review.Handoff = try {
      let c = collect(file, true, true, true, guard_limit=profile.seam_max)
      let audit = @lib.audit(c.probe, c.frames, profile)
      let base = keep(Json(audit), [
        "profile", "passed", "findings", "motion_delta", "seam_delta",
      ])
      base["file"] = Json(name)
      if c.scan != @json.null {
        base["scan"] = c.scan
      }
      row["audit"] = Json::object(base)
      if c.review is Some(r) {
        row["review"] = Json(r)
        let next = r.handoff(audit.passed, audit.seam_delta, profile.seam_max)
        if next == Unassessed {
          row["error"] = "Base decision and endpoint measurement are inconsistent"
        }
        next
      } else {
        row["error"] = Json(
          c.review_error.unwrap_or("Missing scale comparison"),
        )
        if audit.passed {
          Unassessed
        } else {
          Reject
        }
      }
    } catch {
      e => {
        row["error"] = match e {
          Failure(msg) => Json(msg)
          _ => "Cannot verify local file and endpoint measurements"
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
  code
}
