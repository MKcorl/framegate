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
  cyclic_exposure_pulses : Int32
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
/// Values outside [-255, 255] mark steps with insufficient spatial support.
/// They cannot establish either a jump or a quiet baseline.
let light_unresolved = 256

///|
fn light_supported(bins : FixedArray[Int32], median : Int32) -> Bool {
  let center = median + 255
  let lo = (center - 3).max(0)
  let hi = (center + 4).min(511)
  let mut count = 0
  for i in lo..<hi {
    count += bins[i]
  }
  count * 4 >= light_pixels * 3
}

///|
/// A plateau of width w must be shorter than the stable run on either
/// side. This rejects equal-duty square waves and prevents any edge from
/// serving as both an exit and an entry in two overlapping detections.
fn light_pulse_at(steps : FixedArray[Int32], start : Int32) -> Bool {
  let n = steps.length()
  let enter = steps[start]
  guard enter.abs() is (8..<=255) else { return false }
  let mut drift = 0
  let mut travel = 0
  for width in 1..<=3 {
    guard n > 2 * width else { return false }
    let end = (start + width) % n
    let leave = steps[end]
    if leave.abs() <= 3 {
      travel += leave.abs()
      guard travel <= 3 else { return false }
      drift += leave
      continue
    }
    guard leave.abs() is (8..<=255) && enter * leave < 0 else { return false }
    let tolerance = (enter.abs().min(leave.abs()) / 8).max(2)
    let balance = enter + leave
    guard balance.abs() <= tolerance && (balance + drift).abs() <= tolerance else {
      return false
    }
    for distance in 1..<=width {
      guard steps[(start + n - distance) % n].abs() <= 3 &&
        steps[(end + distance) % n].abs() <= 3 else {
        return false
      }
    }
    return true
  }
  false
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
/// Only cyclic_exposure_pulses includes the last-to-first step. Count bright
/// and dark plateaus of 1..3 frames between opposite light steps. The sum of
/// interior absolute offsets is at most 3. Both the edge sum and total signed
/// displacement must close within max(2, floor(smaller amplitude / 8)) levels.
/// Require w quiet steps (|offset| <= 3) on each side of a w-frame plateau.
/// Interior and quiet steps require the same spatial support as the edges.
/// A one-way switch close to a boundary can repeat as a pulse when looped.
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
  // Indexed by the destination frame. Skipped identical pairs have offset 0.
  let ring = FixedArray::make(frames, 0)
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
  let mut held = false
  for t in 1..<frames {
    let base = t * light_pixels
    let prev = base - light_pixels
    // Count the first duplicate normally, including its possible second peak.
    // Once two consecutive planes match, further copies add no new peak or
    // reversal. Avoid a second pixel pass on continuously changing video.
    if held && raw[prev:base] == raw[base:base + light_pixels] {
      continue
    }
    // Share the current plane read. Both histograms are reused for every frame.
    for i in 0..<light_pixels {
      let current = raw[base + i].to_int() + 255
      let a = current - raw[i].to_int()
      let b = current - raw[prev + i].to_int()
      first[a] += 1
      step[b] += 1
    }
    held = step[255] == light_pixels
    let offset = light_median(first)
    let change = light_median(step)
    let supported = light_supported(step, change)
    ring[t] = if supported { change } else { light_unresolved }
    // Reverse the most recent first-relative measurement. Negating every
    // difference negates the closest-to-zero median and preserves support.
    // Exact trailing holds do not change that endpoint.
    ring[0] = if light_supported(first, offset) {
      -offset
    } else {
      light_unresolved
    }
    let mut residual = 0
    for bin in 0..<511 {
      let d = bin - 255
      // Even the loose bound (510 * 14400) fits Int32. Round only on output.
      residual += (d - offset).abs() * first[bin]
      first[bin] = 0
      step[bin] = 0
    }
    peak_offset = peak_offset.max(offset.abs())
    second = second.max(peak.min(residual))
    peak = peak.max(residual)
    seam_offset = offset
    seam = residual
    peak_step = peak_step.max(change.abs())
    if change.abs() >= 8 && supported {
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
  let mut pulses = 0
  if light_steps > 0 {
    for i in 0..<frames {
      if light_pulse_at(ring, i) {
        pulses += 1
      }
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
    cyclic_exposure_pulses: pulses,
  })
}
