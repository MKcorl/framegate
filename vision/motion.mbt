///|
/// Local translation evidence, independent of delivery and replay decisions.
/// Block counts are summed across adjacent frame pairs. A coherent step
/// extends a previous match. A chain length counts transitions, not frames.
#derive(ToJson)
pub struct MotionEvidence {
  frames : Int32
  steps : Int32
  active_blocks : Int32
  matched_blocks : Int32
  matched_steps : Int32
  coherent_steps : Int32
  longest_chain : Int32
  cut_like_steps : Int32
  sustained_local_motion : Bool
}

///|
// Clockwise octants. Equal residuals prefer shorter displacements, then
// cardinal directions. A straight edge often has several exact matches.
let motion_dx : ReadOnlyArray[Int32] = [1, 1, 0, -1, -1, -1, 0, 1]

///|
let motion_dy : ReadOnlyArray[Int32] = [0, 1, 1, 1, 0, -1, -1, -1]

///|
let motion_order : ReadOnlyArray[Int32] = [0, 2, 4, 6, 1, 3, 5, 7]

///|
// Reject a candidate as soon as it cannot improve the incumbent. A result
// below stop is exact. Block SAD never exceeds 10 * 9 * 255 = 22,950.
fn motion_cost(raw : Bytes, cur : Int32, prev : Int32, stop : Int32) -> Int32 {
  let mut cost = 0
  for y in 0..<9 {
    let row = y * 160
    for i in row..<(row + 10) {
      cost = cost + (raw[cur + i].to_int() - raw[prev + i].to_int()).abs()
    }
    if cost >= stop {
      return cost
    }
  }
  cost
}

///|
// Match this block in the preceding frame. Both shifted patches must
// be wholly in-frame, including the opposite-direction control patch.
fn motion_direction(
  raw : Bytes,
  cur : Int32,
  bx : Int32,
  by : Int32,
  base : Int32,
) -> Int32 {
  let prev = cur - 14400
  let mut best = base / 2 + 1
  let mut direction = -1
  let mut shift = 0
  for distance in 1..<3 {
    for octant in motion_order {
      let dx = motion_dx[octant]
      let dy = motion_dy[octant]
      if (dx != 0 && (bx == 0 || bx == 15)) || (dy != 0 && (by == 0 || by == 9)) {
        continue
      }
      let offset = (dx + 160 * dy) * distance
      let cost = motion_cost(raw, cur, prev - offset, best)
      if cost < best {
        best = cost
        direction = octant
        shift = offset
        if best == 0 {
          break
        }
      }
    }
    if best == 0 {
      break
    }
  }
  if direction < 0 {
    return -1
  }
  // The opposite translation must cost at least 1/4 of the original
  // residual more than the best. Integer ceiling preserves equality.
  let minimum = best + (base + 3) / 4
  if motion_cost(raw, cur, prev + shift, minimum) < minimum {
    return -1
  }
  direction
}

///|
// Link only consecutive pairs. Include the same tile and its neighbours
// without allowing a linear index to wrap across a row boundary.
fn motion_chain(
  bx : Int32,
  by : Int32,
  direction : Int32,
  old_dir : FixedArray[Int32],
  old_length : FixedArray[Int32],
) -> Int32 {
  let mut longest = 0
  for y in (by - 1)..<(by + 2) {
    if y < 0 || y >= 10 {
      continue
    }
    for x in (bx - 1)..<(bx + 2) {
      if x < 0 || x >= 16 {
        continue
      }
      let index = y * 16 + x
      if old_length[index] > longest {
        let difference = (old_dir[index] - direction).abs()
        if difference <= 1 || difference == 7 {
          longest = old_length[index]
        }
      }
    }
  }
  longest + 1
}

///|
/// Inspect 3..900 packed 160x90 gray8 frames in presentation order.
/// For each 10x9 block, require six changes of at least 12 and a SAD of
/// at least 180. Test eight directions at distances 1 and 2 per moving
/// axis. A match must halve the residual and beat its opposite direction.
/// Two consecutive matches in nearby blocks within 45 degrees constitute
/// sustained local motion. A broad unexplained jump breaks all chains.
///
/// These are fixed experimental thresholds. Panning or some lighting
/// changes can resemble translation. Textureless, fast, subpixel and
/// border motion may be missed, as can small changes split over multiple
/// blocks. No timing or semantic judgment is made.
pub fn analyze_motion(raw : Bytes) -> MotionEvidence? {
  let frames = raw.length() / 14400
  guard frames >= 3 && frames <= 900 && raw.length() % 14400 == 0 else {
    return None
  }
  // Double-buffer one 16x10 grid. No searches or allocations per pixel
  // beyond the initial difference scan for static or low-activity blocks.
  let mut old_dir = FixedArray::make(160, 0)
  let mut old_length = FixedArray::make(160, 0)
  let mut new_dir = FixedArray::make(160, 0)
  let mut new_length = FixedArray::make(160, 0)
  let mut active_blocks = 0
  let mut matched_blocks = 0
  let mut matched_steps = 0
  let mut coherent_steps = 0
  let mut longest_chain = 0
  let mut cut_like_steps = 0
  for frame in 1..<frames {
    let mut active = 0
    let mut matches = 0
    let mut strong = 0
    let mut longest = 0
    for by in 0..<10 {
      for bx in 0..<16 {
        let index = by * 16 + bx
        let cur = frame * 14400 + by * 1440 + bx * 10
        let mut changed = 0
        let mut base = 0
        for y in 0..<9 {
          let start = cur + y * 160
          for i in start..<(start + 10) {
            let d = (raw[i].to_int() - raw[i - 14400].to_int()).abs()
            base = base + d
            if d >= 12 {
              changed += 1
              if d >= 40 {
                strong += 1
              }
            }
          }
        }
        new_length[index] = 0
        if changed < 6 || base < 180 {
          continue
        }
        active += 1
        let direction = motion_direction(raw, cur, bx, by, base)
        if direction < 0 {
          continue
        }
        matches += 1
        let length = motion_chain(bx, by, direction, old_dir, old_length)
        new_dir[index] = direction
        new_length[index] = length
        if length > longest {
          longest = length
        }
      }
    }
    active_blocks += active
    // Includes full-field flashes. A global pan with sufficient block
    // support remains measurable instead of being discarded as a cut.
    if strong >= 7200 && matches * 4 < active {
      cut_like_steps += 1
      for i in 0..<160 {
        new_length[i] = 0
      }
    } else if matches > 0 {
      matched_blocks += matches
      matched_steps += 1
      if longest >= 2 {
        coherent_steps += 1
      }
      if longest > longest_chain {
        longest_chain = longest
      }
    }
    let spare_dir = old_dir
    old_dir = new_dir
    new_dir = spare_dir
    let spare_length = old_length
    old_length = new_length
    new_length = spare_length
  }
  Some({
    frames,
    steps: frames - 1,
    active_blocks,
    matched_blocks,
    matched_steps,
    coherent_steps,
    longest_chain,
    cut_like_steps,
    sustained_local_motion: longest_chain >= 2,
  })
}
