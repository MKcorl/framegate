///|
/// Preserve the original 3672000 seed and draw sequence for the sky,
/// ripples and trees. MT19937 is only used for the artwork.
priv struct SkyRandom {
  state : FixedArray[UInt32]
  mut cursor : Int32
}

///|
fn SkyRandom::new() -> SkyRandom {
  let a = FixedArray::make(624, 0U)
  a[0] = 19650218U
  for i in 1..<624 {
    let v = a[i - 1]
    a[i] = 1812433253U * (v ^ (v >> 30)) + i.reinterpret_as_uint()
  }
  let mut i = 1
  // One seed word, followed by the second mixing pass.
  for step in 0..<1247 {
    let v = a[i - 1]
    let y = v ^ (v >> 30)
    a[i] = if step < 624 {
      (a[i] ^ (1664525U * y)) + 3672000U
    } else {
      (a[i] ^ (1566083941U * y)) - i.reinterpret_as_uint()
    }
    i += 1
    if i == 624 {
      a[0] = a[623]
      i = 1
    }
  }
  a[0] = 0x80000000U
  { state: a, cursor: 624, }
}

///|
fn SkyRandom::draw(self : SkyRandom) -> UInt32 {
  let a = self.state
  if self.cursor == 624 {
    for i in 0..<624 {
      let x = (a[i] & 0x80000000U) | (a[(i + 1) % 624] & 0x7fffffffU)
      let odd = if (x & 1U) == 0U { 0U } else { 0x9908b0dfU }
      a[i] = a[(i + 397) % 624] ^ (x >> 1) ^ odd
    }
    self.cursor = 0
  }
  let mut x = a[self.cursor]
  self.cursor += 1
  x = x ^ (x >> 11)
  x = x ^ ((x << 7) & 0x9d2c5680U)
  x = x ^ ((x << 15) & 0xefc60000U)
  x ^ (x >> 18)
}

///|
/// Rejection sampling takes the high bit_length(n) bits, even for powers of two.
fn SkyRandom::below(self : SkyRandom, n : Int32) -> Int32 {
  let mut k = (self.draw() >> n.clz()).reinterpret_as_int()
  while k >= n {
    k = (self.draw() >> n.clz()).reinterpret_as_int()
  }
  k
}

///|
fn SkyRandom::uniform(self : SkyRandom, low : Double, high : Double) -> Double {
  let a = (self.draw() >> 5).to_double()
  let b = (self.draw() >> 6).to_double()
  let unit = (a * 67108864.0 + b) / 9007199254740992.0
  low + (high - low) * unit
}
