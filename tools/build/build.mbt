///|
/// The CLI executable uses a release build. The Node launcher looks for its
/// compiled JS in the debug layout, regardless of the builder's own target.
#derive(Eq)
pub(all) enum Product {
  Native
  Portable
}

///|
pub fn Product::package_path(self : Product) -> String {
  match self {
    Native => "cmd/native"
    Portable => "cmd/main"
  }
}

///|
pub fn Product::backend(self : Product) -> String {
  match self {
    Native => "native"
    Portable => "js"
  }
}

///|
/// Native compiler/linker messages can appear between JSONL rows. Accept only
/// one matching artifact. Its canonical path is checked by the filesystem host.
pub fn Product::artifact(self : Product, log : String) -> String raise {
  let mut found = None
  for line in log.split("\n") {
    let message = @json.parse(line, reject_duplicate_keys=true) catch {
      _ => continue
    }
    if message
      is {
        "$message_type": String("artifact"),
        "package": String(pkg),
        "target_backend": String(target),
        ..
      } &&
      pkg == "MKcorl/framegate/" + self.package_path() &&
      target == self.backend() {
      guard found is None &&
        message is { "path": String(path), .. } &&
        !path.is_empty() &&
        !path.contains_char('\u0000') else {
        raise Failure("Invalid or ambiguous artifact for " + pkg)
      }
      found = Some(path)
    }
  }
  guard found is Some(path) else {
    raise Failure("Missing artifact for " + self.package_path())
  }
  path
}

///|
/// Keep host compiler output, but unpack Moon's JSONL failures for terminal use.
pub fn diagnostics(log : String) -> String {
  let text = StringBuilder()
  for line in log.split("\n") {
    if line.is_empty() {
      continue
    }
    let row = @json.parse(line) catch { _ => @json.null }
    if row
      is {
        "$message_type": String("diagnostic"),
        "path": String(path),
        "loc": String(loc),
        "message": String(message),
        ..
      } {
      if path != "" {
        text.write_string(path + ":" + loc + " ")
      }
      text.write_string(message)
    } else {
      text.write_view(line)
    }
    text.write_char('\n')
  }
  text.to_string()
}

///|
/// Exact set copied from the checkout. Never enumerate a user's working tree.
pub fn launcher_files() -> Array[String] {
  [
    "framegate.mjs", "FrameGate.cmd", "CREATORS.md", "LICENSE", "scripts/preflight.mjs",
    "scripts/replay.mjs", "examples/profile.json", "examples/cc-loop.json",
  ]
}

///|
pub fn digest(data : BytesView) -> String {
  @hex.encode(@sha256.sum256(data))
}

///|
/// Bind all launcher files, both core notices and the freshly built JS to a
/// sorted manifest. Reopen the ZIP to verify CRCs, names and uncompressed bytes.
pub fn portable_zip(
  sources : Map[String, Bytes],
  main_js~ : Bytes,
  core_notice~ : Bytes,
  core_license~ : Bytes,
) -> Bytes raise {
  let names = launcher_files()
  guard sources.length() == names.length() else {
    raise Failure("Unexpected portable file set")
  }
  let files : Map[String, Bytes] = {
    "_build/js/debug/build/cmd/main/main.js": main_js,
    "moonbit-core/NOTICE": core_notice,
    "moonbit-core/LICENSE": core_license,
  }
  for name in names {
    guard sources.get(name) is Some(data) else {
      raise Failure("Missing " + name)
    }
    files[name] = if name == "FrameGate.cmd" {
      let script = @utf8.decode(data).replace_all(old="\r\n", new="\n")
      @utf8.encode(script.replace_all(old="\n", new="\r\n"))
    } else {
      data
    }
  }
  let paths = files.keys().to_array()
  // Filenames are ASCII. Use lexical order, not MoonBit's length-first Ord.
  paths.sort_by(String::lexical_compare)
  let manifest = StringBuilder()
  for name in paths {
    let data = files[name]
    guard !data.is_empty() else { raise Failure("Empty " + name) }
    manifest.write_string(digest(data) + "  " + name + "\n")
  }
  files["SHA256SUMS"] = @utf8.encode(manifest.to_string())
  paths.push("SHA256SUMS")
  paths.sort_by(String::lexical_compare)
  let archive = @zip.Archive()
  for name in paths {
    archive.insert("FrameGate/" + name, files[name], compression=Deflate)
  }
  let encoded = @zip.write(archive)
  let decoded = @zip.read_all(encoded)
  guard decoded.entries().length() == paths.length() else {
    raise Failure("Incomplete portable archive")
  }
  for i, name in paths {
    let entry = decoded.entries()[i]
    guard entry.name() == "FrameGate/" + name && entry.data() == files[name][:] else {
      raise Failure("Cannot verify portable entry " + name)
    }
  }
  encoded
}
