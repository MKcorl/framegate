///|
/// Write the 120 RGB frames in chronological order, without container headers.
async fn main {
  let scene = @samples.Scene::new()
  for i in 0..<120 {
    @stdio.stdout.write(scene.frame(i).unwrap())
  }
}
