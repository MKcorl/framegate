///|
extern "js" fn read_stdin() -> String =
  #| () => process.getBuiltinModule("node:fs").readFileSync(0, "utf8")

///|
extern "js" fn mode() -> String =
  #| () => process.argv[2] ?? ""

///|
extern "js" fn read_bytes() -> Bytes =
  #| () => new Uint8Array(process.getBuiltinModule("node:fs").readFileSync(0))

///|
/// Parse the original line before JSON.parse can collapse duplicate keys.
/// The Node reader checks the v1 digest, ordering and recorded decision.
fn replay_report(line : String) -> String {
  let value = @json.parse(line[:], reject_duplicate_keys=true) catch {
    _ => return "null"
  }
  guard value is Object(fields) &&
    fields.get("strictDecode") is Some(True | False) &&
    fields.get("data") is Some(data) else {
    return "null"
  }
  @lib.audit_json(data.stringify())
}

///|
fn main {
  if mode() == "--replay-report" {
    println(replay_report(read_stdin()))
  } else if mode() == "--summary" {
    match @lib.summarize_jsonl(read_stdin()) {
      Some(summary) => println(Json(summary).stringify())
      None => println("null")
    }
  } else if mode() == "--scan-gray" {
    let raw = read_bytes()
    match (@lib.scan_gray(raw, 160 * 90), @lib.temporal_stats(raw, 160, 90)) {
      (Some(witness), Some(stats)) => {
        let result : Json = { "witness": Json(witness), "stats": Json(stats) }
        println(result.stringify())
      }
      _ => println("null")
    }
  } else {
    println(@lib.audit_json(read_stdin()))
  }
}
