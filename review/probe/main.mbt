///|
/// A bounded binary stdin adapter for independent differential tests.
#cfg(target="js")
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
#cfg(target="js")
extern "js" fn ceiling() -> Double =
  #| () => {
  #|   if (process.argv.length !== 3) return NaN;
  #|   try {
  #|     const value = JSON.parse(process.argv[2]);
  #|     return typeof value === "number" ? value : NaN;
  #|   } catch { return NaN; }
  #| }

///|
#cfg(target="js")
extern "js" fn invalid() -> Unit =
  #| () => { process.exitCode = 2; }

///|
#cfg(target="js")
fn main {
  if result_json(read_planes(), ceiling()) is Some(s) {
    println(s)
  } else {
    invalid()
    println("null")
  }
}

///|
#cfg(target="native")
async fn main {
  let result = try {
    guard @env.args() is [_, arg] && @json.parse(arg) is Number(limit, ..) else {
      fail("limit")
    }
    let raw = @stdio.stdin.read_exactly(144000)
    guard @stdio.stdin.peek() is None else { fail("extra bytes") }
    result_json(raw, limit)
  } catch {
    _ => None
  }
  if result is Some(s) {
    println(s)
  } else {
    println("null")
    @env.exit(2)
  }
}

///|
fn result_json(raw : Bytes, limit : Double) -> String? {
  guard raw.length() == 144000 &&
    @review.review_seam(
      raw[:14400].to_owned(),
      raw[14400:28800].to_owned(),
      raw[28800:86400].to_owned(),
      raw[86400:].to_owned(),
      limit,
    )
    is Some(result) else {
    return None
  }
  Some(Json(result).stringify())
}
