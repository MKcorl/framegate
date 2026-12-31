///|
fn motion_fixture(
  n : Int32,
  pixel : (Int32, Int32, Int32) -> Int32,
) -> MotionEvidence {
  let raw = Bytes::makei(n * 14400, i => {
    pixel(i / 14400, i % 160, i / 160 % 90).to_byte()
  })
  analyze_motion(raw).unwrap()
}

///|
fn motion_path(xs : Array[Int32]) -> MotionEvidence {
  motion_fixture(xs.length(), (t, x, y) => {
    if x >= xs[t] && x < xs[t] + 4 && y >= 38 && y < 42 {
      255
    } else {
      0
    }
  })
}

///|
test "motion requires complete packed frames, with both endpoints inclusive" {
  for size in [0, 14400, 43200 - 1, 43200 + 1, 901 * 14400] {
    assert_true(analyze_motion(Bytes::make(size, b'\x00')) is None)
  }
  let still = analyze_motion(Bytes::make(900 * 14400, b'\xff')).unwrap()
  assert_eq(still.frames, 900)
  assert_eq(still.steps, 899)
  assert_eq(still.active_blocks, 0)
  assert_eq(still.longest_chain, 0)
  assert_false(still.sustained_local_motion)
}

///|
test "a local 4x4 square tracks all octants at both search distances" {
  for dx in -1..<2 {
    for dy in -1..<2 {
      if dx == 0 && dy == 0 {
        continue
      }
      for distance in 1..<3 {
        let ev = motion_fixture(3, (t, x, y) => {
          let sx = 53 + (t - 1) * dx * distance
          let sy = 38 + (t - 1) * dy * distance
          if x >= sx && x < sx + 4 && y >= sy && y < sy + 4 {
            255
          } else {
            0
          }
        })
        assert_eq(ev.frames, 3)
        assert_eq(ev.steps, 2)
        assert_eq(ev.active_blocks, 2)
        assert_eq(ev.matched_blocks, 2)
        assert_eq(ev.matched_steps, 2)
        assert_eq(ev.coherent_steps, 1)
        assert_eq(ev.longest_chain, 2)
        assert_eq(ev.cut_like_steps, 0)
        assert_true(ev.sustained_local_motion)
      }
    }
  }
}

///|
test "block crossings need enough changes on each side of the boundary" {
  // A known blind spot: a 4x4 square straddling two blocks can change
  // four pixels in each, below the six-pixel minimum. Do not bridge gaps.
  let small = motion_path([56, 57, 58, 59, 60, 61])
  assert_eq(small.longest_chain, 1)
  assert_false(small.sustained_local_motion)
  let crossing = motion_fixture(6, (t, x, y) => {
    if x >= 56 + t && x < 60 + t && y >= 38 && y < 44 {
      255
    } else {
      0
    }
  })
  assert_eq(crossing.longest_chain, 5)
  assert_eq(crossing.coherent_steps, 4)
}

///|
test "direction, adjacency and uninterrupted time all matter" {
  let distant = motion_fixture(3, (t, x, y) => {
    let left = if t == 0 { 51 } else { 52 }
    let right = if t == 2 { 112 } else { 111 }
    if y >= 38 &&
      y < 42 &&
      ((x >= left && x < left + 4) || (x >= right && x < right + 4)) {
      255
    } else {
      0
    }
  })
  for ev in [motion_path([51, 52, 51]), motion_path([51, 52, 52, 53]), distant] {
    assert_eq(ev.matched_steps, 2)
    assert_eq(ev.coherent_steps, 0)
    assert_eq(ev.longest_chain, 1)
    assert_false(ev.sustained_local_motion)
  }
}

///|
test "a changing point, stationary flash, ambiguous stripes and cuts are not tracks" {
  let point = motion_fixture(3, (t, x, y) => {
    if x == 52 + t && y == 40 {
      255
    } else {
      0
    }
  })
  assert_eq(point.active_blocks, 0)
  let flash = motion_fixture(3, (t, x, y) => {
    if t == 1 && x >= 51 && x < 55 && y >= 38 && y < 42 {
      255
    } else {
      0
    }
  })
  assert_eq(flash.active_blocks, 2)
  let stripes = motion_fixture(3, (t, x, _) => (x + t) % 2 * 20)
  assert_eq(stripes.active_blocks, 320)
  assert_eq(stripes.cut_like_steps, 0)
  let blink = motion_fixture(3, (t, _, _) => t % 2 * 255)
  assert_eq(blink.cut_like_steps, 2)
  for ev in [point, flash, stripes, blink] {
    assert_eq(ev.matched_blocks, 0)
    assert_eq(ev.longest_chain, 0)
    assert_false(ev.sustained_local_motion)
  }
}

///|
test "activity gate includes exactly six changes, gray difference 12 and SAD 180" {
  for
    (height, level, expected) in [
      (2, 255, 0),
      (3, 29, 0),
      (3, 30, 2),
      (9, 11, 0),
      (9, 12, 2),
    ] {
    let ev = motion_fixture(3, (t, x, y) => {
      if x == 51 + t && y >= 36 && y < 36 + height {
        level
      } else {
        0
      }
    })
    assert_eq(ev.active_blocks, expected)
    assert_eq(ev.matched_blocks, expected)
  }
}

///|
test "cut-like jump requires half a frame of differences of at least 40" {
  for (count, level, expected) in [(7199, 40, 0), (7200, 39, 0), (7200, 40, 1)] {
    let ev = motion_fixture(3, (t, x, y) => {
      if t > 0 && y * 160 + x < count {
        level
      } else {
        0
      }
    })
    assert_eq(ev.cut_like_steps, expected)
    assert_false(ev.sustained_local_motion)
  }
}

///|
test "octant wrap is allowed, grid row wrap is not" {
  let dirs = FixedArray::make(160, 7)
  let links = FixedArray::make(160, 0)
  links[47] = 5
  assert_eq(motion_chain(0, 3, 0, dirs, links), 1)
  links[33] = 2
  assert_eq(motion_chain(0, 3, 0, dirs, links), 3)
  assert_eq(motion_chain(0, 3, 1, dirs, links), 1)
  assert_eq(motion_chain(15, 3, 6, dirs, links), 6)
}

///|
test "a cut discards even a coincident local match and breaks both links" {
  let ev = motion_fixture(4, (t, x, y) => {
    if (x >= 80 && t >= 2) || (x >= 51 + t && x < 55 + t && y >= 38 && y < 42) {
      255
    } else {
      0
    }
  })
  assert_eq(ev.active_blocks, 83)
  assert_eq(ev.cut_like_steps, 1)
  assert_eq(ev.matched_blocks, 2)
  assert_eq(ev.matched_steps, 2)
  assert_eq(ev.coherent_steps, 0)
  assert_eq(ev.longest_chain, 1)
  assert_false(ev.sustained_local_motion)
}

///|
test "a broad jump with exactly one quarter matching blocks is retained" {
  // Four columns of moving bars, ten rows. All other blocks jump from
  // black to white. Remove a single bar to fall below the cutoff.
  for count in [39, 40] {
    let ev = motion_fixture(3, (t, x, y) => {
      let bx = x / 10
      let phase = if t == 0 { 0 } else { 1 }
      if bx > 0 && bx <= 4 && (bx - 1) * 10 + y / 9 < count {
        if x % 10 >= 3 + phase && x % 10 < 7 + phase {
          255
        } else {
          0
        }
      } else {
        255 * phase
      }
    })
    assert_eq(ev.active_blocks, 160)
    assert_eq(ev.cut_like_steps, if count == 39 { 1 } else { 0 })
    assert_eq(ev.matched_blocks, if count == 39 { 0 } else { 40 })
  }
}

///|
// One bright pixel in the current patch, flanked by two in the prior
// patch. A top-row block rules out vertical motion. The best right shift
// costs |center - left| + right and the opposite |center - right| + left.
fn motion_pulses(left : Int32, right : Int32, center : Int32) -> Int32 {
  let raw = Bytes::makei(28800, i => {
    match i {
      54 => left.to_byte()
      56 => right.to_byte()
      14455 => center.to_byte()
      _ => b'\x00'
    }
  })
  motion_direction(raw, 14450, 5, 0, left + right + center)
}

///|
test "residual and opposite-direction comparisons preserve inclusive boundaries" {
  // 100/200 accepted, 101/201 rejected.
  assert_eq(motion_pulses(150, 0, 50), 0)
  assert_eq(motion_pulses(151, 0, 50), -1)
  // The opposite costs 60 more. This meets 240/4, but falls below 241/4.
  assert_eq(motion_pulses(90, 60, 90), 0)
  assert_eq(motion_pulses(90, 60, 91), -1)
}
