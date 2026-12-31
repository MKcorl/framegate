///|
/// A v1 or v2 digest covers the compact record in insertion order, excluding
/// "digest". It detects corruption, not deliberate re-signing or lost lines.
fn checksum(record : Json) -> String {
  @hex.encode(@sha256.sum256(@utf8.encode(record.stringify())))
}

///|
async fn save(
  fd : @fs.File,
  index : Int32,
  data : Json,
  report : Json,
  strict : Bool,
) -> Unit {
  let fields : Map[String, Json] = {
    "version": Json(@lib.evidence_version()),
    "index": Json(index),
    "data": data,
    "report": report,
    "strictDecode": Json(strict),
  }
  fields["digest"] = Json(checksum(Json::object(fields)))
  fd.write(@utf8.encode(Json::object(fields).stringify() + "\n"))
}

///|
async fn verify(raw : Bytes, previous : Double) -> Double {
  let line = @utf8.decode(raw)
  guard line.length() <= 4000000 &&
    @json.parse(line, reject_duplicate_keys=true) is Object(fields) &&
    fields.length() == 6 &&
    fields.get("version") is Some(version) &&
    fields.get("index") is Some(Number(index, ..)) &&
    safe_integer(index) &&
    index > previous &&
    fields.remove_and_get("digest") is Some(String(digest)) &&
    fields.get("data") is Some(data) &&
    fields.get("report") is Some(report) &&
    fields.get("strictDecode") is Some(True | False) else {
    fail("Invalid evidence or ordering")
  }
  guard checksum(Json::object(fields)) == digest else {
    fail("Evidence checksum mismatch")
  }
  guard @lib.replay_report(version, data) is Some(result) && report == result else {
    fail("Invalid version, evidence or recorded decision")
  }
  let out : Json = {
    "index": Json(index),
    "verified": true,
    "passed": get(report, "passed"),
  }
  @stdio.stdout.write(@utf8.encode(out.stringify() + "\n"))
  index
}

///|
/// Bound memory before decoding a line. A multi-file export may be much
/// larger than the per-record limit. A final LF is optional.
async fn read_records(path : String, accept : async (Bytes) -> Unit) -> Unit {
  guard @fs.kind(path) == Regular else { fail("Expected an evidence file") }
  let fd = @fs.open(path, mode=ReadOnly)
  defer fd.close()
  let line = Buffer()
  while fd.read() is Some(chunk) {
    let mut start = 0
    while start < chunk.length() {
      let rest = chunk[start:]
      let n = rest.find(b"\n").unwrap_or(rest.length())
      guard n <= 12000000 - line.length() else {
        fail("Evidence record too large")
      }
      line.write_bytesview(rest[:n])
      if n < rest.length() {
        accept(line.to_bytes())
        line.reset()
      }
      start += n + 1
    }
  }
  if !line.is_empty() {
    accept(line.to_bytes())
  }
}

///|
async fn replay(path : String) -> Unit {
  let mut previous = 0.0
  read_records(path, async fn(bytes) { previous = verify(bytes, previous) })
  guard previous > 0 else { fail("No replayable evidence records") }
}
