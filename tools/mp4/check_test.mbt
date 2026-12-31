///|
let valid = b"\x00\x00\x00\x10ftypisom0000"

///|
test "short headers, wrong type and invalid box sizes" {
  for n in 0..<16 {
    assert_true(@mp4.check_header(valid[:n], 16L) is Err(Short))
  }
  assert_true(@mp4.check_header(valid, 15L) is Err(Ftyp))
  assert_true(@mp4.check_header(valid, 16L) is Ok(_))
  for
    data in [
      b"\x00\x00\x00\x10moovisom0000", b"\x00\x00\x00\x00ftypisom0000", b"\x00\x00\x00\x01ftypisom0000",
      b"\x00\x00\x00\x0fftypisom0000", b"\x00\x00\x00\x11ftypisom0000",
    ] {
    assert_true(@mp4.check_header(data, 16L) is Err(Ftyp))
  }
}

///|
test "unsigned size is independent of target word size" {
  let large = b"\xff\xff\xff\xffftypavc10000"
  assert_true(@mp4.check_header(large, 4294967294L) is Err(Ftyp))
  assert_true(@mp4.check_header(large, 4294967295L) is Ok(_))
  assert_true(@mp4.check_header(large, 10000000000L) is Ok(_))
}

///|
test "only an exact major brand counts, never a compatible brand" {
  for
    brand in [
      "isom", "iso2", "iso3", "iso4", "iso5", "iso6", "iso7", "iso8", "iso9", "avc1",
      "mp41", "mp42",
    ] {
    let bytes = @utf8.encode("\u0000\u0000\u0000\u0010ftyp" + brand + "0000")
    assert_eq(@mp4.check_header(bytes, 16L).unwrap().brand, brand)
  }
  for
    bytes in [
      b"\x00\x00\x00\x14ftypqt  0000isom", b"\x00\x00\x00\x10ftypiso10000", b"\x00\x00\x00\x10ftypISOM0000",
      b"\x00\x00\x00\x10ftypmp430000", b"\x00\x00\x00\x10ftyp\xffsom0000",
    ] {
    assert_true(@mp4.check_header(bytes, 20L) is Err(Brand))
  }
}

///|
test "probe requires a full token and matching tag" {
  let header = @mp4.check_header(valid, 16L).unwrap()
  let tags : Json = { "major_brand": "isom" }
  for name in ["mp4", "mov,mp4,m4a,3gp,3g2,mj2"] {
    assert_true(
      header.check_probe({
        "format": { "format_name": Json(name), "tags": tags },
      })
      is Ok(_),
    )
  }
  for name in ["mpeg", "mov", "mp42", "mov,notmp4", "mov, mp4", ""] {
    assert_true(
      header.check_probe({
        "format": { "format_name": Json(name), "tags": tags },
      })
      is Err(Family),
    )
  }
  let probes : Array[Json] = [
    { "format": { "format_name": "mp4" } },
    { "format": { "format_name": "mp4", "tags": { "major_brand": "mp41" } } },
    { "format": { "format_name": "mp4", "tags": { "major_brand": 0 } } },
  ]
  for probe in probes {
    assert_true(header.check_probe(probe) is Err(Metadata))
  }
}

///|
test "an unreadable format is a measurement failure" {
  let header = @mp4.check_header(valid, 16L).unwrap()
  let probes : Array[Json] = [
    Json::null(),
    { "format": Json::null() },
    { "format": { "format_name": 0 } },
  ]
  for probe in probes {
    assert_true(header.check_probe(probe) is Err(MeasurementFailed))
  }
}
