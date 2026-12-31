///|
test "Sundial Bay RGB24 endpoints and cut frames" {
  let scene = @samples.Scene::new()
  assert_true(scene.frame(-1) is None)
  assert_true(scene.frame(120) is None)
  let first = scene.frame(0).unwrap()
  assert_eq(first.length(), 640 * 360 * 3)
  assert_true(scene.frame(119) == Some(first))
  for
    (i, digest) in [
      (0, "b57ac270a476ce83dec3dd09c7ccd4526e0db1712a19ab4b3a6add324294069f"),
      (84, "e2a2dddd3bdd5c4e4faccf6eae3bba7f83ded8ea7fc4fb029291c26cbaacd0d1"),
      (24, "aeaa45d6976f68ca61bfc9320bdd265cacc345e969eebde5d51d104d9ba3781e"),
      (59, "0c0a838e812d5f60c1467ebbe95d6bec13002cfe01c681addf5e0841f76189cd"),
    ] {
    assert_eq(@hex.encode(@sha256.sum256(scene.frame(i).unwrap())), digest)
  }
  assert_true(scene.frame(0) == Some(first))
}

///|
test "every RGB byte in presentation order matches the original 120-frame stream" {
  let scene = @samples.Scene::new()
  let hash = @sha256.Sha256()
  for i in 0..<120 {
    hash.update(scene.frame(i).unwrap())
  }
  assert_eq(
    @hex.encode(hash.finish()),
    "963b434153aae54f6281a4b07b59bc5698c53f1834a4d17ec3f2b7401dea320b",
  )
}
