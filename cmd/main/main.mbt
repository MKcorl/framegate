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
  if mode() == "--scan-gray" {
    match @lib.scan_gray(read_bytes(), 160 * 90) {
      Some(witness) => println(Json(witness).stringify())
      None => println("null")
    }
  } else {
    println(@lib.audit_json(read_stdin()))
  }
}
