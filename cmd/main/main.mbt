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
extern "js" fn digest(text : String) -> String =
  #| text => process.getBuiltinModule("node:crypto").createHash("sha256").update(text).digest("hex")

///|
/// JSON.stringify on an ordinary JS object would reorder integer-like keys.
/// Parse in source order, preserving native writers' checksums.
fn replay_report(line : String) -> String {
  let value = @json.parse(line[:], reject_duplicate_keys=true) catch {
    _ => return "null"
  }
  guard value is Object(fields) &&
    fields.length() == 6 &&
    fields.remove_and_get("digest") is Some(String(saved)) &&
    fields.get("version") is Some(version) &&
    fields.get("strictDecode") is Some(True | False) &&
    fields.get("data") is Some(data) else {
    return "null"
  }
  if digest(Json::object(fields).stringify()) != saved {
    return "\"checksum mismatch\""
  }
  match @lib.replay_report(version, data) {
    Some(result) => {
      let verified : Json = { "verified": true, "report": result }
      verified.stringify()
    }
    None => "null"
  }
}

///|
fn main {
  if mode() == "--versioned-audit" {
    let envelope : Json = {
      "version": Json(@lib.evidence_version()),
      "result": Json(@lib.audit_json(read_stdin())),
    }
    println(envelope.stringify())
  } else if mode() == "--verify-report" {
    println(replay_report(read_stdin()))
  } else if mode() == "--summary" {
    match @lib.summarize_jsonl(read_stdin()) {
      Some(summary) => println(Json(summary).stringify())
      None => println("null")
    }
  } else if mode() == "--scan-gray" {
    let raw = read_bytes()
    match @lib.analyze_gray(raw, 160, 90) {
      Some((witness, stats)) => {
        let result : Json = { "witness": Json(witness), "stats": Json(stats) }
        println(result.stringify())
      }
      _ => println("null")
    }
  } else {
    println(@lib.audit_json(read_stdin()))
  }
}
