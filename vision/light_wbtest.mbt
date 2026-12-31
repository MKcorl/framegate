///|
fn light_uniform(level : Int32) -> Bytes {
  Bytes::make(14400, level.to_byte())
}

///|
fn light_sequence(levels : Array[Int32]) -> Bytes {
  Bytes::makei(14400 * levels.length(), i => levels[i / 14400].to_byte())
}

///|
test "light requires a whole number of 160 by 90 planes from three to nine hundred" {
  for n in [0, 1, 14400, 28800, 43199, 43201, 900 * 14400 + 1, 901 * 14400] {
    assert_true(analyze_light(Bytes::make(n, b'\x00')) is None)
  }
  let e = analyze_light(light_sequence([44, 44, 44])).unwrap()
  assert_eq(e.frames, 3)
  assert_eq(e.peak_offset, 0.0)
  assert_eq(e.peak_residual, 0.0)
  assert_eq(e.second_residual, 0.0)
  assert_eq(e.seam_offset, 0.0)
  assert_eq(e.seam_residual, 0.0)
  assert_eq(e.peak_step, 0.0)
  assert_eq(e.light_steps, 0)
  assert_eq(e.flicker_reversals, 0)
  assert_eq(e.flicker_peak, 0.0)
  assert_eq(e.cyclic_exposure_pulses, 0)
}

///|
test "light max length and alternating full-scale levels" {
  let raw = Bytes::makei(900 * 14400, i => {
    if i / 14400 % 2 == 0 {
      b'\x00'
    } else {
      b'\xff'
    }
  })
  let e = analyze_light(raw).unwrap()
  assert_eq(e.frames, 900)
  assert_eq(e.peak_offset, 1.0)
  assert_eq(e.seam_offset, 1.0)
  assert_eq(e.peak_step, 1.0)
  assert_eq(e.peak_residual, 0.0)
  assert_eq(e.light_steps, 899)
  assert_eq(e.flicker_reversals, 898)
  assert_eq(e.flicker_peak, 1.0)
  assert_eq(e.cyclic_exposure_pulses, 0)
}

///|
test "light changes retain signed seam and use the weaker side of each reversal" {
  let e = analyze_light(light_sequence([90, 108, 82, 95, 95, 108, 99])).unwrap()
  assert_eq(e.peak_offset, 18.0 / 255.0)
  assert_eq(e.peak_step, 26.0 / 255.0)
  assert_eq(e.seam_offset, 9.0 / 255.0)
  assert_eq(e.peak_residual, 0.0)
  assert_eq(e.light_steps, 5)
  assert_eq(e.flicker_reversals, 3)
  assert_eq(e.flicker_peak, 18.0 / 255.0)
  let fade = analyze_light(light_sequence([255, 220, 150])).unwrap()
  assert_eq(fade.seam_offset, -105.0 / 255.0)
  assert_eq(fade.light_steps, 2)
  assert_eq(fade.flicker_reversals, 0)
  let pause = analyze_light(light_sequence([0, 8, 8, 0])).unwrap()
  assert_eq(pause.light_steps, 2)
  assert_eq(pause.flicker_reversals, 0)
  let small = analyze_light(light_sequence([0, 7, 0])).unwrap()
  assert_eq(small.light_steps, 0)
  assert_eq(small.flicker_reversals, 0)
}

///|
test "light step includes 8 levels with three quarters within plus or minus 3" {
  let base = light_uniform(100)
  for count in [10799, 10800, 10801] {
    let flash = Bytes::makei(14400, i => {
      if i < 7201 {
        b'\x6c'
      } else if i < count {
        b'\x6f'
      } else {
        b'\x70'
      }
    })
    let e = analyze_light(base + flash + base).unwrap()
    assert_eq(e.peak_step, 8.0 / 255.0)
    assert_eq(e.light_steps, if count >= 10800 { 2 } else { 0 })
    assert_eq(e.flicker_reversals, if count >= 10800 { 1 } else { 0 })
    assert_eq(e.cyclic_exposure_pulses, if count >= 10800 { 1 } else { 0 })
    let residual = (count - 7201) * 3 + (14400 - count) * 4
    assert_eq(e.peak_residual, residual.to_double() / 3672000.0)
    assert_eq(e.second_residual, 0.0)
  }
}

///|
test "light exact median gaps choose the value nearest zero, even between bins" {
  for sign in [-1, 1] {
    let frame = Bytes::makei(14400, i => {
      let d = if i < 7200 { 8 } else { 12 }
      (100 + sign * d).to_byte()
    })
    let e = analyze_light(light_uniform(100) + frame + frame).unwrap()
    assert_eq(e.seam_offset, (sign * 8).to_double() / 255.0)
    assert_eq(e.seam_residual, 2.0 / 255.0)
  }
  let black = Bytes::make(7200, b'\x00')
  let white = Bytes::make(7200, b'\xff')
  let invert = white + black
  let e = analyze_light(black + white + invert + invert).unwrap()
  assert_eq(e.peak_offset, 0.0)
  assert_eq(e.seam_offset, 0.0)
  assert_eq(e.light_steps, 0)
  assert_eq(e.peak_residual, 1.0)
  assert_eq(e.second_residual, 1.0)
  assert_eq(e.seam_residual, 1.0)
}

///|
fn light_box(x : Int32, offset : Int32) -> Bytes {
  Bytes::makei(14400, i => {
    let inside = i % 160 >= x &&
      i % 160 < x + 16 &&
      i / 160 >= 20 &&
      i / 160 < 50
    ((if inside { 180 } else { 60 }) + offset).to_byte()
  })
}

///|
test "light displacement remains after subtracting global flicker" {
  let start = light_box(10, 0)
  let motion = analyze_light(
    start + light_box(30, 0) + light_box(50, 0) + start,
  ).unwrap()
  let mixed = analyze_light(
    start + light_box(30, 32) + light_box(50, -24) + start,
  ).unwrap()
  let two_boxes = (2 * 16 * 30 * 120).to_double() / 3672000.0
  assert_eq(motion.peak_offset, 0.0)
  assert_eq(motion.light_steps, 0)
  assert_eq(motion.peak_residual, two_boxes)
  assert_eq(mixed.peak_residual, two_boxes)
  assert_eq(mixed.second_residual, two_boxes)
  assert_eq(mixed.seam_residual, 0.0)
  assert_eq(mixed.light_steps, 3)
  assert_eq(mixed.flicker_reversals, 2)
  assert_eq(mixed.flicker_peak, 32.0 / 255.0)
}

///|
test "light clipping can leave residual change even without displacement" {
  let base = Bytes::make(9600, b'\x64') + Bytes::make(4800, b'\xf5')
  let bright = Bytes::make(9600, b'\x82') + Bytes::make(4800, b'\xff')
  let e = analyze_light(base + base + bright).unwrap()
  assert_eq(e.seam_offset, 30.0 / 255.0)
  assert_eq(e.seam_residual, 96000.0 / 3672000.0)
  assert_eq(e.peak_residual, e.seam_residual)
  assert_eq(e.second_residual, 0.0)
  assert_eq(e.light_steps, 0)
}

///|
test "light histogram agrees with sorted pixel differences on noisy and clipped frames" {
  // Independent reference: sort signed pixel differences, project zero
  // onto the interval between the two middle ranks, then rescan all pixels.
  let base = Bytes::makei(14400, i => ((131 * i + i / 41) % 256).to_byte())
  for drift in [-100, -9, -8, 0, 7, 8, 9, 100] {
    let shifted = Bytes::makei(14400, i => {
      if i % 11 == 0 {
        ((i * 37 + 41) % 256).to_byte()
      } else {
        (base[i].to_int() + drift + i % 7 - 3).max(0).min(255).to_byte()
      }
    })
    let deltas = Array::makei(14400, i => shifted[i].to_int() - base[i].to_int())
    deltas.sort()
    let median = deltas[7199].max(0).min(deltas[7200])
    let mut sad = 0
    let mut count = 0
    for d in deltas {
      sad += (d - median).abs()
      if d >= median - 3 && d <= median + 3 {
        count += 1
      }
    }
    let expected = if median.abs() >= 8 && count >= 10800 { 1 } else { 0 }
    let e = analyze_light(base + base + shifted).unwrap()
    assert_eq(e.seam_offset, median.to_double() / 255.0)
    assert_eq(e.seam_residual, sad.to_double() / 3672000.0)
    assert_eq(e.peak_step, e.seam_offset.abs())
    assert_eq(e.light_steps, expected)
    let flash = analyze_light(base + shifted + base).unwrap()
    assert_eq(flash.flicker_reversals, expected)
    assert_eq(flash.peak_residual, e.seam_residual)
  }
}

///|
test "light held frames count toward residual peaks and interrupt reversals" {
  let frame = light_box(30, 32)
  let held = Bytes::makei(118 * 14400, i => frame[i % 14400])
  let start = light_box(10, 0)
  let e = analyze_light(start + held + start).unwrap()
  assert_eq(e.frames, 120)
  assert_eq(e.light_steps, 2)
  assert_eq(e.flicker_reversals, 0)
  assert_eq(e.peak_residual, (960 * 120).to_double() / 3672000.0)
  assert_eq(e.second_residual, e.peak_residual)
  assert_eq(e.seam_offset, 0.0)
  assert_eq(e.seam_residual, 0.0)
}

///|
fn light_pulses(levels : Array[Int32]) -> Int32 {
  analyze_light(light_sequence(levels)).unwrap().cyclic_exposure_pulses
}

///|
test "light bright and dark pulses are invariant under every cyclic rotation" {
  for background in [0, 255] {
    for width in 1..<=3 {
      for start in 0..<9 {
        let levels = Array::makei(9, i => {
          if (i + 9 - start) % 9 < width {
            255 - background
          } else {
            background
          }
        })
        assert_eq(light_pulses(levels), 1)
      }
    }
  }
  assert_eq(
    light_pulses([100, 100, 120, 100, 100, 100, 80, 80, 100, 100, 100]),
    2,
  )
}

///|
test "light long switches and symmetric square waves lack a distinct short plateau" {
  assert_eq(light_pulses([0, 0, 0, 0, 255, 255, 255, 255, 255]), 0)
  assert_eq(light_pulses([0, 0, 0, 255, 255, 255]), 0)
  assert_eq(light_pulses([0, 0, 255, 255, 0, 0, 255, 255]), 0)
  assert_eq(light_pulses([100, 103, 106, 109, 112, 115]), 0)
}

///|
test "light closure checks the smaller jump, net drift and total plateau variation" {
  // Relative tolerance is 4 at 32 levels, falling back to 2 at 8 levels.
  assert_eq(light_pulses([100, 100, 136, 104, 104, 104]), 1)
  assert_eq(light_pulses([100, 100, 137, 105, 105, 105]), 0)
  assert_eq(light_pulses([100, 100, 110, 102, 102, 102]), 1)
  assert_eq(light_pulses([100, 100, 111, 103, 103, 103]), 0)
  assert_eq(light_pulses([100, 100, 100, 124, 127, 100, 100, 100]), 1)
  // Balanced edges, but net drift of 3 exceeds the 2-level tolerance.
  assert_eq(light_pulses([100, 100, 100, 116, 119, 103, 103, 103]), 0)
  // No net drift, but 2 + 2 exceeds the allowed movement inside the plateau.
  assert_eq(
    light_pulses([100, 100, 100, 100, 124, 126, 124, 100, 100, 100, 100]),
    0,
  )
}

///|
test "light spatial disagreement interrupts the quiet interior or seam" {
  let base = light_uniform(100)
  let a = Bytes::makei(14400, i => if i < 10800 { b'\x78' } else { b'\x64' })
  let b = Bytes::makei(14400, i => if i < 3600 { b'\x64' } else { b'\x78' })
  // Each jump covers 75%, but only half the pixels agree across a and b.
  let interior = analyze_light(base + base + base + a + b + base + base).unwrap()
  assert_eq(interior.light_steps, 2)
  assert_eq(interior.cyclic_exposure_pulses, 0)
  let crossing = analyze_light(b + base + base + base + base + base + a).unwrap()
  assert_eq(crossing.seam_offset, 0.0)
  assert_eq(crossing.cyclic_exposure_pulses, 0)
}

///|
test "light limitations include boundary switches and uniform shot cuts" {
  // This is one observed switch, indistinguishable on repeat from a flash.
  let last = analyze_light(light_sequence([20, 20, 20, 20, 220])).unwrap()
  assert_eq(last.light_steps, 1)
  assert_eq(last.flicker_reversals, 0)
  assert_eq(last.flicker_peak, 0.0)
  assert_eq(last.cyclic_exposure_pulses, 1)
  // Two cuts to and from a featureless light shot are equally ambiguous.
  assert_eq(light_pulses([20, 20, 220, 20, 20]), 1)
}

///|
test "light pulse count matches circular run lengths on all 2040 binary sequences of length 3 to 10" {
  for n in 3..<=10 {
    for mask in 0..<(1 << n) {
      let value = FixedArray::makei(n, i => (mask >> i) & 1)
      let steps = FixedArray::makei(n, i => {
        255 * (value[i] - value[(i + n - 1) % n])
      })
      // Independent oracle: every short constant run strictly shorter
      // than both neighboring runs is a distinct pulse.
      let runs : Array[Int32] = []
      let mut measured = 0
      for i in 0..<n {
        if light_pulse_at(steps, i) {
          measured += 1
        }
        if value[i] != value[(i + n - 1) % n] {
          let mut width = 1
          while width < n && value[(i + width) % n] == value[i] {
            width += 1
          }
          runs.push(width)
        }
      }
      let mut expected = 0
      let size = runs.length()
      for i, width in runs {
        if width <= 3 &&
          runs[(i + size - 1) % size] > width &&
          runs[(i + 1) % size] > width {
          expected += 1
        }
      }
      assert_eq(measured, expected)
    }
  }
}
