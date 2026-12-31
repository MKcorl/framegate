///|
fn[T] rejects(f : () -> T raise) -> Unit raise {
  ignore(f()) catch {
    _ => return
  }
  fail("Expected invalid input to be rejected")
}

///|
let native_row =
  #|{"$message_type":"artifact","package":"MKcorl/framegate/cmd/native","target_backend":"native","path":"dist/build 空格/native.exe"}

///|
test "diagnostics retain compiler text and expose source locations" {
  let row =
    #|{"$message_type":"diagnostic","path":"cmd/预览.mbt","loc":"2:1","message":"oops"}
  let text = @build.diagnostics("compiler output\n" + row + "\r\n")
  assert_eq(text, "compiler output\ncmd/预览.mbt:2:1 oops\n")
}

///|
test "select a single product among native compiler text and unrelated Moon outputs" {
  let js =
    #|{"$message_type":"artifact","package":"MKcorl/framegate/cmd/main","target_backend":"js","path":"stage/main.js"}
  let log = ["compiling runtime.c", "[]", js, native_row, ""].join("\r\n")
  assert_eq(@build.Native.artifact(log), "dist/build 空格/native.exe")
  assert_eq(@build.Portable.artifact(log), "stage/main.js")
  rejects(() => @build.Portable.artifact(js + "\n" + js))
}

///|
test "an artifact must match the requested package, backend and message type" {
  for
    bad in [
      "",
      native_row + "\n" + native_row,
      native_row.replace(old="cmd/native", new="cmd/main"),
      native_row.replace(old="\"native\"", new="\"js\""),
      native_row.replace(old="artifact", new="diagnostic"),
      native_row.replace(old="path", new="other"),
      native_row.replace(old="dist/build 空格/native.exe", new=""),
      native_row.replace(old="dist", new="\\u0000"),
    ] {
    rejects(() => @build.Native.artifact(bad))
  }
}

///|
fn fixtures() -> Map[String, Bytes] {
  let files : Map[String, Bytes] = Map([])
  for name in @build.launcher_files() {
    files[name] = b"abc"
  }
  files["FrameGate.cmd"] = b"a\nb\r\n"
  files
}

///|
fn pack(files : Map[String, Bytes]) -> Bytes raise {
  @build.portable_zip(
    files,
    main_js=b"abc",
    core_notice=b"abc",
    core_license=b"abc",
  )
}

///|
test "portable ZIP includes only launcher files, built JS, notices and ordered hashes" {
  let files = fixtures()
  let bytes = pack(files)
  let archive = @zip.read_all(bytes)
  let ordered = [
    "CREATORS.md", "FrameGate.cmd", "LICENSE", "SHA256SUMS", "_build/js/debug/build/cmd/main/main.js",
    "examples/cc-loop.json", "examples/profile.json", "framegate.mjs", "moonbit-core/LICENSE",
    "moonbit-core/NOTICE", "scripts/preflight.mjs", "scripts/replay.mjs",
  ]
  assert_eq(archive.entries().length(), ordered.length())
  let manifest = StringBuilder()
  for i, name in ordered {
    let entry = archive.entries()[i]
    assert_eq(entry.name(), "FrameGate/" + name)
    if name == "SHA256SUMS" {
      continue
    }
    let hash = if name == "FrameGate.cmd" {
      assert_true(entry.data() == b"a\r\nb\r\n")
      "58055bdcc73787eb88c78d36f0b4939e9c5dc1c3ad17e25cc85a6833cf1a0cab"
    } else {
      assert_true(entry.data() == b"abc")
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    }
    manifest.write_string(hash + "  " + name + "\n")
  }
  assert_eq(@utf8.decode(archive.entries()[3].data()), manifest.to_string())
  assert_eq(files["FrameGate.cmd"], b"a\nb\r\n")
  assert_true(pack(files) == bytes)
}

///|
test "no extra or substituted files, empty JS, or missing license text" {
  let files = fixtures()
  let bad = files.copy()
  bad["../other"] = b"abc"
  rejects(() => pack(bad))
  bad.remove("LICENSE")
  rejects(() => pack(bad))
  for name in @build.launcher_files() {
    let empty = files.copy()
    empty[name] = b""
    rejects(() => pack(empty))
  }
  for
    (main_js, core_notice, core_license) in [
      (b"", b"abc", b"abc"),
      (b"abc", b"", b"abc"),
      (b"abc", b"abc", b""),
    ] {
    rejects(() => {
      @build.portable_zip(files, main_js~, core_notice~, core_license~)
    })
  }
}
