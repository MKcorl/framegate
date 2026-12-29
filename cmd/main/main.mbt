///|
extern "js" fn read_stdin() -> String =
  #| () => process.getBuiltinModule("node:fs").readFileSync(0, "utf8")

///|
fn main {
  println(@lib.audit_json(read_stdin()))
}
