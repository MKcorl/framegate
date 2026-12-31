///|
/// Audited package files. Extraction is separate and only follows verification.
pub struct Package {
  version : String
  files : Map[String, Bytes]
  hashes : Map[String, String]
  checksum : String
  map_sha : String
}

///|
pub fn digest(raw : BytesView) -> String {
  @hex.encode(@sha256.sum256(raw))
}

///|
/// Module paths for these releases are portable ASCII. This also makes ASCII
/// sorting and quoting identical to the historical sorted JSON receipt.
fn portable(name : String) -> Bool {
  guard !name.is_empty() &&
    name
    .iter()
    .all(c => {
      (c >= 'a' && c <= 'z') ||
      (c >= 'A' && c <= 'Z') ||
      (c >= '0' && c <= '9') ||
      "_./@+-".contains_char(c)
    }) else {
    return false
  }
  for part in name.split("/") {
    if part.is_empty() || part.has_suffix(".") {
      return false
    }
    let stem = part
      .split_once(".")
      .map(p => p.0)
      .unwrap_or(part)
      .to_owned()
      .to_lower()
    if stem
      is ("con"
      | "prn"
      | "aux"
      | "nul"
      | "com1"
      | "com2"
      | "com3"
      | "com4"
      | "com5"
      | "com6"
      | "com7"
      | "com8"
      | "com9"
      | "lpt1"
      | "lpt2"
      | "lpt3"
      | "lpt4"
      | "lpt5"
      | "lpt6"
      | "lpt7"
      | "lpt8"
      | "lpt9") {
      return false
    }
  }
  true
}

///|
fn map_digest(hashes : Map[String, String]) -> String {
  let keys = hashes.keys().to_array()
  keys.sort_by(String::lexical_compare)
  let entries = keys.map(k => "\"\{k}\": \"\{hashes[k]}\"")
  digest(@utf8.encode("{" + entries.join(", ") + "}"))
}

///|
fn pinned(version : String) -> (Int32, String, String) raise {
  match version {
    "0.4.0" =>
      (
        152, "8ed8577e292153f908a869a4d64e1c09687102bd746904c3310f16ceb035cb9f",
        "6cb72d94fc5b872129f1ba926dc8d99be21331ec572014c2192e1ac2db017358",
      )
    "0.5.0" =>
      (
        269, "eeff5fa20687751b7cff806e48195370a1fca7353518ce3ca2fe202c624097ba",
        "32d83e930c8eeea799204faa4783429f1cae0be5e9014682bb8d62d34eb5b324",
      )
    _ => fail("Unknown pinned release")
  }
}

///|
pub fn text(files : Map[String, Bytes], key : String) -> String raise {
  guard files.get(key) is Some(bytes) else { fail("Missing required member") }
  @utf8.decode(bytes)
}

///|
/// CRC and size checks run inside the standard ZIP reader. Refuse links,
/// collisions and unsafe components before the CLI writes any archive member.
pub fn inspect_zip(raw : Bytes, version : String) -> Package raise {
  let checksum = digest(raw)
  if version != "0.5.1" {
    guard checksum == pinned(version).1 else {
      fail("Wrong release ZIP checksum")
    }
  }
  let limits = @zip.ReadLimits(
    max_package_bytes=33554432,
    max_entries=2048,
    max_entry_uncompressed_bytes=16777216,
    max_total_uncompressed_bytes=67108864,
  )
  let archive = @zip.read_all(raw, limits~)
  let files : Map[String, Bytes] = Map([])
  let hashes : Map[String, String] = Map([])
  let seen : Map[String, Bool] = Map([])
  for entry in archive.entries() {
    let name = entry.name()
    let lower = name.to_lower()
    let mode = entry.external_attributes() >> 28
    guard portable(name) &&
      (mode == 0U || mode == 8U) &&
      (entry.external_attributes() & 0x400U) == 0U &&
      !seen.contains(lower) else {
      fail("Unsafe or repeated package member")
    }
    if version == "0.5.1" &&
      (
        lower.has_prefix("bench/") ||
        lower.has_suffix(".py") ||
        lower.has_suffix(".pyc") ||
        lower.has_suffix(".pyo") ||
        lower.has_suffix(".pyw") ||
        lower.has_suffix(".pyi") ||
        lower.has_suffix(".pyz") ||
        lower.has_suffix(".ipynb")
      ) {
      fail("Historical tests or Python in product ZIP")
    }
    seen[lower] = true
    files[name] = entry.data().to_owned()
    hashes[name] = digest(entry.data())
  }
  for
    key in [
      "moon.mod", "moon.pkg", "LICENSE", "README.md", "README.mbt.md", "scripts/consumer/moon.pkg.in",
      "scripts/consumer/api_test.mbt.in",
    ] {
    guard hashes.contains(key) else { fail("Incomplete library package") }
  }
  if version == "0.5.1" {
    for
      key in [
        "review/moon.pkg", "review/confirm.mbt", "review/motion.mbt", "delivery/moon.pkg",
        "delivery/summary.mbt",
      ] {
      guard hashes.contains(key) else { fail("Missing public subpackage") }
    }
  }
  let manifest = text(files, "moon.mod")
    .split("\n")
    .map(s => s.trim().to_owned())
    .to_array()
  guard manifest.contains("name = \"MKcorl/framegate\"") &&
    manifest.contains("version = \"\{version}\"") &&
    hashes["README.md"] == hashes["README.mbt.md"] else {
    fail("Wrong module, version or README")
  }
  let map_sha = map_digest(hashes)
  if version != "0.5.1" {
    let (n, _, expected) = pinned(version)
    guard hashes.length() == n && map_sha == expected else {
      fail("Release member hashes differ")
    }
  }
  { version, files, hashes, checksum, map_sha, }
}
