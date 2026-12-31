///|
/// This adapter deliberately uses the same streams, frame indices, filters
/// and resource limits as preflight.mjs. Only projected fields enter evidence.
let local_input : ReadOnlyArray[String] = [
  "-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,avi,mpegts,mpeg,flv",
]

///|
fn get(j : Json, key : String) -> Json {
  match j {
    Object(m) => m.get(key).unwrap_or(@json.null)
    _ => @json.null
  }
}

///|
fn keep(j : Json, keys : Array[String]) -> Map[String, Json] {
  let out : Map[String, Json] = Map([])
  if j is Object(m) {
    for key in keys {
      if m.get(key) is Some(v) {
        out[key] = v
      }
    }
  }
  out
}

///|
fn number(j : Json) -> Double? {
  match j {
    Number(n, ..) => Some(n)
    String(s) => Some(@string.parse_double(s[:])) catch { _ => None }
    _ => None
  }
}

///|
fn safe_integer(n : Double) -> Bool {
  n.abs() <= 9007199254740991.0 && n == n.trunc()
}

///|
fn known(v : Json) -> Bool {
  v != @json.null && v != Json::string("N/A")
}

///|
async fn probe_json(args : Array[String]) -> Json {
  let raw = run("ffprobe", ["-v", "error", ..local_input, ..args])
  @json.parse(@utf8.decode(raw))
}

///|
async fn packets(file : String, track : Json, fields : String) -> Array[Json] {
  let probe = probe_json([
    "-select_streams",
    get(track, "index").stringify(),
    "-show_entries",
    "packet=\{fields}",
    "-of",
    "json",
    file,
  ])
  match get(probe, "packets") {
    Array(rows) => rows
    _ => []
  }
}

///|
/// Presentation span in track ticks. B-frame packet order is immaterial.
/// Missing timestamps, bad time bases and unsafe arithmetic fail closed.
async fn span(file : String, track : Json) -> Json {
  guard get(track, "time_base") is String(base) &&
    base.split_once("/") is Some((a, b)) else {
    return @json.null
  }
  let num = @string.parse_double(a) catch { _ => return @json.null }
  let den = @string.parse_double(b) catch { _ => return @json.null }
  guard safe_integer(num) && safe_integer(den) && num > 0 && den > 0 else {
    return @json.null
  }
  let rows = packets(file, track, "pts,duration")
  if rows.is_empty() {
    return @json.null
  }
  let mut start = 9007199254740991.0
  let mut end = -9007199254740991.0
  for row in rows {
    guard get(row, "pts") is Number(t, ..) &&
      get(row, "duration") is Number(d, ..) &&
      safe_integer(t) &&
      safe_integer(d) &&
      d > 0 &&
      safe_integer(t + d) else {
      return @json.null
    }
    if t < start {
      start = t
    }
    if t + d > end {
      end = t + d
    }
  }
  let ticks = (end - start) * num
  if safe_integer(ticks) {
    Json(ticks / den)
  } else {
    @json.null
  }
}

///|
async fn project(
  file : String,
  track : Json,
  picture : Bool,
  count : Bool,
  verify_span : Bool,
  scanned : Json,
) -> Json {
  let out = keep(track, [
    "codec_type", "codec_name", "width", "height", "pix_fmt", "sample_aspect_ratio",
    "avg_frame_rate", "r_frame_rate", "channels", "sample_rate",
  ])
  if picture {
    let duration = get(track, "duration")
    let declared = get(track, "nb_frames")
    out["duration"] = if known(duration) { duration } else { span(file, track) }
    if verify_span && !known(declared) && known(duration) {
      out["packet_duration"] = span(file, track)
    }
    if count && known(declared) {
      let decoded = if scanned == @json.null {
        get(track, "nb_read_frames")
      } else {
        scanned
      }
      let counts : Map[String, Json] = {
        "declared": declared,
        "decoded": decoded,
      }
      if number(declared).unwrap_or(0.0) > number(decoded).unwrap_or(0.0) {
        let flags = packets(file, track, "flags")
        let mut discarded = 0
        for entry in flags {
          if get(entry, "flags") is String(s) && s.contains("D") {
            discarded += 1
          }
        }
        counts["packets"] = Json(flags.length())
        counts["discarded"] = Json(discarded)
      }
      out["frame_count"] = Json::object(counts)
    }
  }
  out["disposition"] = Json::object(
    keep(get(track, "disposition"), ["attached_pic"]),
  )
  if get(get(track, "tags"), "rotate") is String(angle) && angle != "" {
    out["tags"] = { "rotate": Json(angle) }
  }
  if get(track, "side_data_list") is Array(sides) {
    out["side_data_list"] = Json(sides.map(s => keep(s, ["rotation"])))
  }
  Json::object(out)
}

///|
/// Keep every video and audio stream in the strict decode, including audio
/// after the last picture. The null muxer writes no bytes to the raw pipe.
let all_tracks_null : ReadOnlyArray[String] = [
  "-map", "0:v", "-map", "0:a?", "-f", "null", "-",
]

///|
async fn sample(
  file : String,
  track : Json,
  full : Bool,
  share_strict~ : Bool,
  retain_gray~ : Bool,
) -> (Json, Json, Bytes?) {
  let stream = "0:" + get(track, "index").stringify()
  let indices : Array[Int32] = []
  let filter = if full {
    "scale=160:90:flags=area,format=gray"
  } else {
    guard number(get(track, "nb_read_frames")) is Some(n) &&
      safe_integer(n) &&
      n >= 3 &&
      n < 100000000 else {
      return ([], @json.null, None)
    }
    for k in 0..<5 {
      let i = k * (n.to_int() - 1) / 4
      if !indices.contains(i) {
        indices.push(i)
      }
    }
    "select=" +
    indices.map(i => "eq(n\\,\{i})").join("+") +
    ",scale=32:18,format=gray"
  }
  let extra = if full { ["-xerror"] } else { [] }
  let strict_output : ReadOnlyArray[String] = if share_strict {
    all_tracks_null
  } else {
    []
  }
  // run() also waits for the child: a complete gray pipe is not proof that
  // the other streams decoded to EOF. Never retry a failed combined decode.
  let raw = run(
    "ffmpeg",
    [
      "-v", "error", ..extra, ..local_input, "-i", file, ..strict_output, "-map",
      stream, "-vf", filter, "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt",
      "gray", "-",
    ],
    limit=if retain_gray {
      vision_bytes
    } else if full {
      33554432
    } else {
      16777216
    },
  )
  if full {
    guard @lib.analyze_gray(raw, 160, 90) is Some((w, stats)) else {
      return ([], @json.null, None)
    }
    let scan : Json = {
      "count": Json(w.count),
      "interior_index": Json(w.interior_index),
      "longest_hold": Json(w.longest_hold),
      "hold_start": Json(w.hold_start),
      "width": 160,
      "height": 90,
      "steps": Json(stats.steps),
      "active_steps": Json(stats.active_steps),
      "step_p90": Json(stats.step_p90),
      "peak_tile": Json(stats.peak_tile),
      "second_delta": Json(stats.second_delta),
    }
    return (Json(w.frames), scan, if retain_gray { Some(raw) } else { None })
  }
  if raw.length() != 576 * indices.length() {
    return ([], @json.null, None)
  }
  let frames = Array::makei(indices.length(), i => {
    Array::makei(576, j => raw[i * 576 + j].to_int())
  })
  (Json(frames), @json.null, None)
}

///|
struct Capture {
  probe : Json
  frames : Json
  scan : Json
  gray : Bytes?
  review : VerifiedEndpoints?
  review_error : String?
}

///|
async fn strict_decode(file : String) -> Unit {
  ignore(
    run(
      "ffmpeg",
      ["-v", "error", "-xerror", ..local_input, "-i", file, ..all_tracks_null],
    ),
  )
}

///|
async fn collect(
  file : String,
  motion : Bool,
  full : Bool,
  strict : Bool,
  guard_limit~ : Double = 0.0,
  retain_gray~ : Bool = false,
) -> Capture {
  guard @fs.kind(file) == Regular else { fail("Expected a regular file") }
  let count = (motion || strict) && !(motion && full)
  let flags = if count { ["-count_frames"] } else { [] }
  let raw = probe_json(
    [..flags, "-show_streams", "-show_format", "-print_format", "json", file],
  )
  guard get(raw, "streams") is Array(tracks) else {
    fail("Missing stream list")
  }
  let video : Array[Int32] = []
  for i, t in tracks {
    if get(t, "codec_type") == Json::string("video") &&
      get(get(t, "disposition"), "attached_pic") != Json(1) {
      video.push(i)
    }
  }
  let index = if video.length() == 1 { video[0] } else { -1 }
  let ordinary_strict = strict && guard_limit == 0.0
  let share_strict = ordinary_strict &&
    motion &&
    full &&
    index >= 0 &&
    get(tracks[index], "index") == Json(index)
  if retain_gray && !share_strict {
    raise Failure("Expected a unique video track for strict inspection")
  }
  if ordinary_strict && !share_strict {
    strict_decode(file)
  }
  let (frames, scan, gray) : (Json, Json, Bytes?) = if motion && index >= 0 {
    sample(file, tracks[index], full, share_strict~, retain_gray~)
  } else {
    ([], @json.null, None)
  }
  let scanned = get(scan, "count")
  let mut review = None
  let mut review_error = None
  if guard_limit > 0.0 {
    guard strict && motion && full else { fail("Expected a full strict scan") }
    if index >= 0 &&
      get(tracks[index], "index") == Json(index) &&
      scanned is Number(n, ..) &&
      safe_integer(n) &&
      n >= 3 &&
      n <= 2330 {
      try {
        review = Some(
          strict_endpoints(file, index, n.to_int(), frames, guard_limit),
        )
      } catch {
        Failure(msg) => review_error = Some(msg)
        e => raise e
      }
    } else {
      review_error = Some("Expected a unique video track and a complete scan")
    }
    // An unavailable second view must not erase a reproducible base refusal.
    // Recover only the original strict audit. A missing review can never pass.
    if review is None {
      strict_decode(file)
    }
  }
  let streams = []
  for i, t in tracks {
    streams.push(
      project(
        file,
        t,
        i == index,
        count || scan != @json.null,
        strict || scan != @json.null,
        scanned,
      ),
    )
  }
  let probe : Map[String, Json] = {
    "format": Json::object(keep(get(raw, "format"), ["duration", "size"])),
    "streams": Json(streams),
  }
  if number(scanned).unwrap_or(0.0) >= 4 {
    probe["second_delta"] = get(scan, "second_delta")
  }
  { probe: Json::object(probe), frames, scan, gray, review, review_error, }
}
