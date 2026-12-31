///|
/// A static background, a column mask for the ridges, the bounds of open
/// water on each scanline, and the disc's precomputed color and coverage.
struct Scene {
  plate : FixedArray[Byte]
  ridge : FixedArray[Int32]
  water : Array[(Int32, Int32)]
  light : Array[(Int32, Int32, RGB, Double)]
}

///|
fn solar_disc() -> Array[(Int32, Int32, RGB, Double)] {
  let table = []
  for y in -103..<104 {
    let t = (72 + y).to_double() / 144.0
    let color = mix(rgb(255, 250, 189), rgb(255, 157, 76), t * t)
    for x in -103..<104 {
      let distance = (x * x + y * y).to_double().sqrt()
      if distance < 72.5 {
        table.push((x, y, color, (72.5 - distance).min(1.0)))
      } else if distance < 103.0 {
        let falloff = 1.0 - (distance - 72.5) / 30.5
        table.push((x, y, rgb(255, 154, 83), 0.33 * (falloff * falloff)))
      }
    }
  }
  table
}

///|
/// Construct the reusable Sundial Bay artwork.
pub fn Scene::new() -> Scene {
  let rng = SkyRandom::new()
  let plate = FixedArray::make(WIDTH * HEIGHT * 3, b'\x00')
  let ridge = FixedArray::make(WIDTH, WATER)
  horizon(plate, rng)
  mountains(
    plate,
    ridge,
    [
      (0, 142),
      (55, 165),
      (108, 127),
      (145, 156),
      (163, 146),
      (210, 184),
      (232, 176),
      (282, 204),
      (328, 191),
      (365, 206),
      (435, 182),
      (451, 185),
      (535, 132),
      (600, 166),
      (640, 154),
    ],
    rgb(89, 61, 119),
    rgb(213, 111, 130),
  )
  mountains(
    plate,
    ridge,
    [
      (0, 156),
      (33, 133),
      (96, 178),
      (125, 172),
      (208, 211),
      (258, 202),
      (340, 229),
      (413, 215),
      (476, 190),
      (514, 200),
      (570, 156),
      (640, 176),
    ],
    rgb(42, 46, 95),
    rgb(128, 76, 134),
  )
  mountains(
    plate,
    ridge,
    [
      (0, 176),
      (47, 194),
      (98, 180),
      (192, 220),
      (227, 213),
      (288, 236),
      (355, 246),
      (436, 228),
      (517, 215),
      (560, 194),
      (606, 188),
      (640, 164),
    ],
    rgb(20, 37, 78),
    rgb(57, 56, 112),
  )
  { plate, ridge, water: coast(plate, ridge, rng), light: solar_disc(), }
}

///|
/// Return one tightly packed 640 by 360 RGB24 frame, or None outside
/// 0..=119. Requesting frames in a different order does not change them.
pub fn Scene::frame(self : Scene, index : Int32) -> Bytes? {
  guard index >= 0 && index < 120 else { return None }
  let phase = 2.0 * @math.PI * (index % 119).to_double() / 119.0
  let cx = nearest(320.0 + 95.0 * @math.cos(phase))
  let cy = nearest(121.0 + 24.0 * @math.sin(phase))
  let canvas = self.plate.copy()
  for (dx, dy, color, opacity) in self.light {
    let x = cx + dx
    let y = cy + dy
    if y >= 0 && y < self.ridge[x] {
      let fill = if opacity < 1.0 {
        mix(pixel(canvas, x, y), color, opacity)
      } else {
        color
      }
      span(canvas, x, y, 1, fill)
    }
  }
  for i in 0..<48 {
    let s = i.to_double()
    let y = WATER + 1 + (s * 2.38).to_int()
    let offset = nearest(
      8.0 * @math.sin(s * 1.85 + phase * 2.0) +
      15.0 * @math.cos(s * 5.8 + phase),
    )
    let width = nearest(
      (126 - i * 2).to_double() *
      (0.68 + 0.28 * @math.sin(s * 3.2 + phase * 2.0)),
    )
    let left = cx + offset - width / 2
    let tone = mix(rgb(255, 231, 149), rgb(249, 121, 102), s / 48.0)
    let strips = if i < 16 { 2 } else { 1 }
    for j in 0..<strips {
      let (a, b) = self.water[y + j - WATER]
      let start = (left + j * 3).max(a)
      let stop = (left + width - j * 3).min(b)
      span(
        canvas,
        start,
        y + j,
        stop - start,
        if j == 0 {
          tone
        } else {
          rgb(255, 165, 92)
        },
      )
    }
  }
  Some(Bytes::from_array(canvas[:]))
}
