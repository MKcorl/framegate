///|
/// File names are fixed, so a manifest cannot add paths to the bundle.
/// A checkout without any clips can still build the offline viewer.
pub(all) struct Examples {
  manifest : String
  loop_clip : Bytes
  still_clip : Bytes
  cut_clip : Bytes
}

///|
/// Select the exact browser artifact among Moon's JSONL diagnostics.
/// The caller checks its resolved path against the fresh build directory.
pub fn js_artifact(messages : String) -> String raise {
  let mut found = None
  for line in lf(messages).split("\n") {
    if line.is_empty() {
      continue
    }
    let message = @json.parse(line, reject_duplicate_keys=true)
    guard message is Object(_) else { fail("Expected MoonBit JSONL objects") }
    if message
      is {
        "$message_type": String("artifact"),
        "target_backend": String("js"),
        "package": String("MKcorl/framegate/cmd/browser"),
        ..
      } {
      guard found is None &&
        message is { "path": String(path), .. } &&
        !path.is_empty() &&
        !path.contains_char('\u0000') else {
        fail("Missing or ambiguous MoonBit JS artifact")
      }
      found = Some(path)
    }
  }
  guard found is Some(path) else {
    fail("Missing or ambiguous MoonBit JS artifact")
  }
  path
}

///|
/// Match universal-newline text input before hashing or embedding any block.
/// In particular, a Windows checkout must not introduce CRs in CSP hashes.
fn lf(text : String) -> String {
  if text.contains_char('\r') {
    text.replace_all(old="\r\n", new="\n").replace_all(old="\r", new="\n")
  } else {
    text
  }
}

///|
fn encode_examples(examples : Examples?) -> String raise {
  guard examples is Some(clips) else { return "{}" }
  guard !clips.manifest.iter().any(c => c.to_int() > 127) else {
    fail("Expected an ASCII SHA256SUMS")
  }
  let pins = lf(clips.manifest)
  let result : Map[String, Json] = Map([])
  for
    (name, data) in [
      ("loop", clips.loop_clip),
      ("still", clips.still_clip),
      ("cut", clips.cut_clip),
    ] {
    let suffix = "  \{name}.mp4"
    guard data.length() >= 8 && data.length() <= 180000 && data[4:8] == b"ftyp" else {
      fail("Invalid example video: \{name}.mp4")
    }
    let expected = @hex.encode(@sha256.sum256(data)) + suffix
    let mut seen = false
    for pin in pins.split("\n") {
      if pin.has_suffix(suffix) {
        guard !seen && pin == expected else {
          fail("Invalid example checksum: \{name}.mp4")
        }
        seen = true
      }
    }
    guard seen else { fail("Missing example checksum: \{name}.mp4") }
    result[name] = Json(@base64.encode(data))
  }
  Json::object(result).stringify()
}

///|
fn substitute(text : String, token : String, value : String) -> String raise {
  guard text.split_once(token) is Some((before, after)) &&
    !after.contains(token) else {
    fail("Expected one " + token)
  }
  before.to_owned() + value + after.to_owned()
}

///|
/// Build a UTF-8 document, hashing precisely the inline code seen by the browser.
/// No path lookup or host-specific encoding is involved in this function.
pub fn render(
  template : String,
  core : String,
  ui : String,
  css : String,
  examples : Examples?,
) -> Bytes raise {
  let preview = substitute(
    lf(ui),
    "/* bundled examples */ {}",
    encode_examples(examples),
  )
  let mut html = lf(template)
  for (key, block) in [("CORE", lf(core)), ("UI", preview), ("CSS", lf(css))] {
    let lower = block.to_lower()
    guard !lower.contains("</script") && !lower.contains("</style") else {
      fail("Unexpected closing tag in " + key)
    }
    let hash = "sha256-" + @base64.encode(@sha256.sum256(@utf8.encode(block)))
    html = substitute(html, "@\{key}_HASH@", hash)
    html = substitute(html, "@\{key}@", block)
  }
  let bytes = @utf8.encode(html)
  guard bytes.length() <= 1024 * 1024 else {
    fail("Browser demo exceeds 1 MiB")
  }
  bytes
}
