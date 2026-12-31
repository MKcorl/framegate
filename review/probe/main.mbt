///|
/// A bounded binary stdin adapter for independent differential tests.
extern "js" fn read_planes() -> Bytes =
  #| () => {
  #|   const fs = process.getBuiltinModule("node:fs");
  #|   const raw = new Uint8Array(144001);
  #|   let used = 0;
  #|   while (used < raw.length) {
  #|     const got = fs.readSync(0, raw, used, raw.length - used, null);
  #|     if (got === 0) break;
  #|     used += got;
  #|   }
  #|   return raw.subarray(0, used);
  #| }

///|
extern "js" fn ceiling() -> Double =
  #| () => {
  #|   if (process.argv.length !== 3) return NaN;
  #|   try {
  #|     const value = JSON.parse(process.argv[2]);
  #|     return typeof value === "number" ? value : NaN;
  #|   } catch { return NaN; }
  #| }

///|
extern "js" fn invalid() -> Unit =
  #| () => { process.exitCode = 2; }

///|
fn main {
  let raw = read_planes()
  guard raw.length() == 144000 &&
    @review.review_seam(
      raw[:14400].to_owned(),
      raw[14400:28800].to_owned(),
      raw[28800:86400].to_owned(),
      raw[86400:].to_owned(),
      ceiling(),
    )
    is Some(result) else {
    invalid()
    println("null")
    return
  }
  println(Json(result).stringify())
}
