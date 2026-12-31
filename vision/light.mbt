///|
/// Offset amplitudes and per-pixel residuals are fractions of 255. Only
/// seam_offset is signed (last minus first). The two highest residuals include
/// every frame after the first, including the last, and may tie.
#derive(ToJson)
pub struct LightEvidence {
  frames : Int32
  peak_offset : Double
  peak_residual : Double
  second_residual : Double
  seam_offset : Double
  seam_residual : Double
  peak_step : Double
  light_steps : Int32
  flicker_reversals : Int32
  flicker_peak : Double
}

///|
let light_pixels : Int32 = 160 * 90

///|
/// Each bin counts signed differences d in [-255, 255] at equal coordinates.
/// Every median minimizes sum(abs(d - m)). If the middle two differ, prefer
/// the minimizer closest to zero so an exact half-frame split cannot impose a
/// nonzero offset on the unchanged half.
fn light_median(bins : FixedArray[Int32]) -> Int32 {
  let mut bin = 0
  let mut count = bins[0]
  let half = light_pixels / 2
  while count < half || (count == half && bin < 255) {
    bin += 1
    count += bins[bin]
  }
  bin - 255
}

///|
/// Measure additive lighting changes on 3..900 tightly packed 160x90 gray
/// frames in presentation order. Each first-relative residual is the mean
/// absolute difference left after subtracting a single signed median offset.
/// No pixels are shifted, clipped, masked or discarded.
///
/// peak_step covers all adjacent pairs. A light step requires |median| >= 8
/// levels and at least 75% of pixels within 3 levels of it. Consecutive light
/// steps of opposite sign count as one reversal. flicker_peak reports the
/// largest weaker side of such a reversal, or zero when none was found.
///
/// Frame order alone gives no physical frequency. Saturation or multiplicative
/// exposure can leave residuals. A change of scene or a moving brightness ramp
/// can resemble illumination. Use these measurements alongside motion evidence.
pub fn analyze_light(raw : Bytes) -> LightEvidence? {
  let frames = raw.length() / light_pixels
  guard frames >= 3 && frames <= 900 && raw.length() % light_pixels == 0 else {
    return None
  }
  let first = FixedArray::make(511, 0)
  let step = FixedArray::make(511, 0)
  let mut peak_offset = 0
  let mut peak = 0
  let mut second = 0
  let mut seam_offset = 0
  let mut seam = 0
  let mut peak_step = 0
  let mut previous = 0
  let mut light_steps = 0
  let mut reversals = 0
  let mut flicker = 0
  for t in 1..<frames {
    let base = t * light_pixels
    // Share the current plane read. Both histograms are reused for every frame.
    for i in 0..<light_pixels {
      let current = raw[base + i].to_int() + 255
      let a = current - raw[i].to_int()
      let b = current - raw[base - light_pixels + i].to_int()
      first[a] += 1
      step[b] += 1
    }
    let offset = light_median(first)
    let change = light_median(step)
    let mut residual = 0
    let mut support = 0
    for bin in 0..<511 {
      let d = bin - 255
      // Even the loose bound (510 * 14400) fits Int32. Round only on output.
      residual += (d - offset).abs() * first[bin]
      if (d - change).abs() <= 3 {
        support += step[bin]
      }
      first[bin] = 0
      step[bin] = 0
    }
    peak_offset = peak_offset.max(offset.abs())
    second = second.max(peak.min(residual))
    peak = peak.max(residual)
    seam_offset = offset
    seam = residual
    peak_step = peak_step.max(change.abs())
    if change.abs() >= 8 && support * 4 >= light_pixels * 3 {
      light_steps += 1
      if previous * change < 0 {
        reversals += 1
        flicker = flicker.max(previous.abs().min(change.abs()))
      }
      previous = change
    } else {
      previous = 0
    }
  }
  let denominator = (light_pixels * 255).to_double()
  Some({
    frames,
    peak_offset: peak_offset.to_double() / 255.0,
    peak_residual: peak.to_double() / denominator,
    second_residual: second.to_double() / denominator,
    seam_offset: seam_offset.to_double() / 255.0,
    seam_residual: seam.to_double() / denominator,
    peak_step: peak_step.to_double() / 255.0,
    light_steps,
    flicker_reversals: reversals,
    flicker_peak: flicker.to_double() / 255.0,
  })
}
