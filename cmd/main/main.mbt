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
fn main {
  if mode() == "--summary" {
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
