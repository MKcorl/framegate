///|
let shell = "@CORE_HASH@|@UI_HASH@|@CSS_HASH@|@CORE@|@UI@|@CSS@"

///|
let marker = "/* bundled examples */ {}"

///|
fn[T] rejects(f : () -> T raise) -> Unit raise {
  ignore(f()) catch {
    _ => return
  }
  fail("Expected invalid input to be rejected")
}

///|
test "only one JS artifact of the requested package is accepted" {
  let row =
    #|{"$message_type":"artifact","package":"MKcorl/framegate/cmd/browser","target_backend":"js","path":"web build/预览.js"}
  let other = row.replace(old="cmd/browser", new="cmd/main")
  let native = row.replace(old="\"js\"", new="\"native\"")
  let log = [other, native, row, ""].join("\r\n")
  assert_eq(@browser.js_artifact(log), "web build/预览.js")
  assert_eq(@browser.js_artifact("\r\n" + log + "\r\n"), "web build/预览.js")
  for
    bad in [
      "",
      "invalid JSON",
      "[]\n" + row,
      other,
      native,
      log + row,
      row.replace(old="path", new="other"),
    ] {
    rejects(() => @browser.js_artifact(bad))
  }
}

///|
test "CSP hashes cover normalized UTF-8, even without samples" {
  // Calculated separately with Python hashlib and base64.
  let doc = @browser.render(
    shell + "\r\n",
    "注释\r\n",
    "const demo=" + marker + ";\r",
    "a{}",
    None,
  )
  let expected = "sha256-ocY84mOOg0N+0v5JrRXehJnxCYJ9Ek9hTASbtrn4Zlk=|" +
    "sha256-GQDzD01eVg0U1pYx1Y0uw8Io7NIs0niTzOOYGqt4R/g=|" +
    "sha256-X1RutGBrXCt9KkSaXMK7tHftWiRscFHOhxsS8tv8hBk=|" +
    "注释\n|const demo={};\n|a{}\n"
  assert_eq(@utf8.decode(doc), expected)
}

///|
/// Deliberately tiny byte fixtures test the packer's header check, not MP4 decoding.
fn clips() -> @browser.Examples {
  {
    loop_clip: b"0000ftyp",
    still_clip: b"0000ftypA",
    cut_clip: b"0000ftypBC",
    manifest: "d71b43c92fb1b18458f67928fc6d5f073a267259502cd291df4d15ad5f64ad36  loop.mp4\r\n" +
    "3e5cacf4bd91dc9f6e1d532669f333ba73cd64baef499b06ac06b721e60449d0  still.mp4\r\n" +
    "c026c6051c9a89687478fa50adfeb93ee81d8b76b5dc617eeb28d316d043cb9d  cut.mp4\r\n",
  }
}

///|
fn embed(set : @browser.Examples) -> Bytes raise {
  @browser.render(shell, "", marker, "", Some(set))
}

///|
test "three fixed keys and padded base64 in the original order" {
  let set = clips()
  let doc = embed({ ..set, manifest: set.manifest + "ignored  extra.mp4\n", })
  let expected =
    #||{"loop":"MDAwMGZ0eXA=","still":"MDAwMGZ0eXBB","cut":"MDAwMGZ0eXBCQw=="}|
  assert_true(@utf8.decode(doc).has_suffix(expected))
}

///|
test "a missing, repeated or mismatched pin cannot authorize a clip" {
  let set = clips()
  let pins = set.manifest
  for
    bad in [
      pins.replace(old="loop.mp4", new="other.mp4"),
      pins + pins,
      pins + "broken  still.mp4",
      pins.replace(old="c026c605", new="00000000"),
      pins + "非 ASCII",
    ] {
    rejects(() => embed({ ..set, manifest: bad, }))
  }
}

///|
test "size and header are checked even with matching SHA-256 pins" {
  let set = clips()
  let pin = "d71b43c92fb1b18458f67928fc6d5f073a267259502cd291df4d15ad5f64ad36"
  fn pack(data : Bytes, hash : String) -> Bytes raise {
    embed({
      ..set,
      loop_clip: data,
      manifest: set.manifest.replace(old=pin, new=hash),
    })
  }
  rejects(() => {
    pack(
      b"0000mdat", "1233f194f36023a0da6df9223dd33524b8cd203352b18f64a79db13fd7ebc588",
    )
  })
  let full = b"0000ftyp" + Bytes::make(179992, b'\x00')
  ignore(
    pack(
      full, "ec6e211b43c98c8cb903a2ad5719305280a0d5f8bed5f7e7cddac9424b5002c6",
    ),
  )
  rejects(() => {
    pack(
      full + b"\x00",
      "47971bde8d13de14724ddfb861edd52ed749f122988f26369a0b94a601871e7e",
    )
  })
}

///|
test "template and UI slots are unique and inline blocks cannot close tags" {
  for token in shell.split("|") {
    let missing = shell.replace(old=token, new="")
    rejects(() => @browser.render(missing, "", marker, "", None))
    rejects(() => {
      @browser.render(shell + token.to_owned(), "", marker, "", None)
    })
  }
  for ui in ["", marker + marker, marker + "</stYle>"] {
    rejects(() => @browser.render(shell, "", ui, "", None))
  }
  rejects(() => @browser.render(shell, "</sCript>", marker, "", None))
  rejects(() => @browser.render(shell, "", marker, "</STYLE ", None))
}

///|
test "UTF-8 byte cap is inclusive, independent of the character count" {
  let overhead = @browser.render(shell, "", marker, "", None).length()
  let limit = 1024 * 1024
  let exact = shell + "中" + "a".repeat(limit - overhead - 3)
  assert_eq(@browser.render(exact, "", marker, "", None).length(), limit)
  rejects(() => @browser.render(exact + "a", "", marker, "", None))
}
