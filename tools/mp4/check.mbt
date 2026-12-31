///|
/// Conservative HD30 MP4 exclusions. MeasurementFailed means no verdict.
#derive(Eq)
pub(all) enum Rejection {
  Suffix
  Short
  Ftyp
  Brand
  Family
  Metadata
  MeasurementFailed
}

///|
pub fn Rejection::code(self : Rejection) -> String {
  match self {
    Suffix => "suffix"
    Short => "short"
    Ftyp => "ftyp"
    Brand => "brand"
    Family => "family"
    Metadata => "metadata"
    MeasurementFailed => "measurement_failed"
  }
}

///|
/// A validated first box. This subset excludes extended and implicit sizes.
pub struct Header {
  brand : String
}

///|
/// Inspect the first 16 bytes against the full file size. Decode the unsigned
/// big-endian box size in 64 bits even on a 32-bit target.
pub fn check_header(
  data : BytesView,
  size : Int64,
) -> Result[Header, Rejection] {
  guard data.length() >= 16 else { return Err(Short) }
  let mut length = 0L
  for i in 0..<4 {
    length = length * 256L + data[i].to_int64()
  }
  guard data[4:8] == b"ftyp" && length >= 16L && length <= size else {
    return Err(Ftyp)
  }
  let brand = @utf8.decode_lossy(data[8:12])
  match brand {
    "isom"
    | "avc1"
    | "mp41"
    | "mp42"
    | "iso2"
    | "iso3"
    | "iso4"
    | "iso5"
    | "iso6"
    | "iso7"
    | "iso8"
    | "iso9" => Ok({ brand, })
    _ => Err(Brand)
  }
}

///|
/// Cross-check FFprobe's exact comma-separated format token and major brand.
/// The file name and successful FFprobe exit are checked by the caller.
pub fn Header::check_probe(
  self : Header,
  probe : Json,
) -> Result[Unit, Rejection] {
  guard probe is { "format": { "format_name": String(names), .. }, .. } else {
    return Err(MeasurementFailed)
  }
  guard names.split(",").contains("mp4") else { return Err(Family) }
  guard probe
    is { "format": { "tags": { "major_brand": String(brand), .. }, .. }, .. } &&
    self.brand == brand else {
    return Err(Metadata)
  }
  Ok(())
}
