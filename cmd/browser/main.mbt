///|
/// The adapter supplies only decoded 160×90 gray planes. No invented metadata.
fn scan(raw : Bytes) -> String {
  guard @lib.analyze_gray(raw, 160, 90) is Some((witness, stats)) else {
    return "null"
  }
  let p = @lib.loop_profile()
  let report = @lib.audit_motion(Json(witness.frames), stats.second_delta, p)
  let result : Json = {
    "report": Json(report),
    "stats": Json(stats),
    "motion_min": Json(p.motion_min),
    "seam_max": Json(p.seam_max),
    "count": Json(witness.count),
    "interior_index": Json(witness.interior_index),
    "longest_hold": Json(witness.longest_hold),
    "hold_start": Json(witness.hold_start),
  }
  result.stringify()
}

///|
extern "js" fn install(f : (Bytes) -> String) -> Unit =
  #| f => { globalThis.framegateScan = f; }

///|
fn main {
  install(scan)
}
