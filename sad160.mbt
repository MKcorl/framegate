///|
#cfg(target="native")
const USE_LANES = true

///|
#cfg(not(target="native"))
const USE_LANES = false

///|
// Compile-time disabled. Keeping a declaration here allows the generic
// reduction to type-check without importing SIMD on the other backends.
#cfg(not(target="native"))
fn delivery_sums(_raw : Bytes, _frame : Int32) -> (Int32, Int32, Int32) {
  abort("native vector path unavailable")
}

///|
#cfg(target="native")
fn delivery_sums(raw : Bytes, frame : Int32) -> (Int32, Int32, Int32) {
  let { total, from_start, largest, } = sad160(raw, frame)
  (total, from_start, largest)
}

///|
#cfg(target="native")
#valtype
priv struct FrameSums {
  total : Int32
  from_start : Int32
  largest : Int32
}

///|
// Measure one valid 160 x 90 frame after the first. Returns adjacent SAD,
// SAD versus the first frame, and the largest 20 x 18 tile SAD for this frame.
// The scalar caller keeps the maximum across frames and all temporal state.
#cfg(target="native")
#warnings("-alert_experimental")
fn sad160(raw : Bytes, frame : Int32) -> FrameSums {
  guard frame > 0 && frame < raw.length() / 14400 else {
    abort("invalid frame index")
  }
  let base = frame * 14400
  let mut by_lane = @simd.i32x4_splat(0U)
  let mut from_start = 0
  let mut largest = 0
  for band in 0..<5 {
    // Each 80 x 18 half contains four full tiles and five 16-byte chunks.
    for half in 0..<2 {
      let mut step = @simd.i32x4_splat(0U)
      let mut carry = 0
      for chunk in 0..<5 {
        let mut first = @simd.i32x4_splat(0U)
        let start = band * 2880 + half * 80 + chunk * 16
        for y in 0..<18 {
          // x in 0..=14384, so x+15 <= 14399. Each loaded frame is complete.
          let x = start + y * 160
          let cur = raw.unsafe_extract_v128_aligned(base + x)
          let prev = raw.unsafe_extract_v128_aligned(base + x - 14400)
          let ref0 = raw.unsafe_extract_v128_aligned(x)
          let d = @simd.i8x16_sub(
            @simd.i8x16_max_u(cur, prev),
            @simd.i8x16_min_u(cur, prev),
          )
          let f = @simd.i8x16_sub(
            @simd.i8x16_max_u(cur, ref0),
            @simd.i8x16_min_u(cur, ref0),
          )
          // Unsigned pair sums: at most 5*18*2*255 = 45900 and 18*2*255 = 9180.
          step = @simd.i16x8_add(step, @simd.i16x8_extadd_pairwise_i8x16_u(d))
          first = @simd.i16x8_add(first, @simd.i16x8_extadd_pairwise_i8x16_u(f))
        }
        let groups = @simd.i32x4_extadd_pairwise_i16x8_u(first)
        let a = @simd.i32x4_extract_lane(groups, 0).reinterpret_as_int()
        let b = @simd.i32x4_extract_lane(groups, 1).reinterpret_as_int()
        let c = @simd.i32x4_extract_lane(groups, 2).reinterpret_as_int()
        let d = @simd.i32x4_extract_lane(groups, 3).reinterpret_as_int()
        let all = a + b + c + d
        if chunk == 0 {
          carry = all
        } else {
          // One lane is four columns. Each tile needs five lanes, hence
          // chunks 1..4 finish the preceding tile with 1, 2, 3, 4 lanes.
          let left = match chunk {
            1 => a
            2 => a + b
            3 => a + b + c
            _ => all
          }
          let tile = carry + left
          carry = all - left
          from_start = from_start + tile
          if tile > largest {
            largest = tile
          }
        }
      }
      by_lane = @simd.i32x4_add(
        by_lane,
        @simd.i32x4_extadd_pairwise_i16x8_u(step),
      )
    }
  }
  let total = @simd.i32x4_extract_lane(by_lane, 0).reinterpret_as_int() +
    @simd.i32x4_extract_lane(by_lane, 1).reinterpret_as_int() +
    @simd.i32x4_extract_lane(by_lane, 2).reinterpret_as_int() +
    @simd.i32x4_extract_lane(by_lane, 3).reinterpret_as_int()
  { total, from_start, largest, }
}
