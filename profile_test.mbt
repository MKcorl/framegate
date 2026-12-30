///|
test "native and JSON clients share preset and custom profile decoding" {
  for
    contract in [
      @framegate.loop_profile(),
      @framegate.stock_profile(),
      @framegate.vertical_profile(),
    ] {
    let from_name = @framegate.parse_profile(Json(contract.name)).unwrap()
    let custom = @framegate.parse_profile(Json(contract)).unwrap()
    assert_eq(Json(from_name), Json(contract))
    assert_eq(Json(custom), Json(contract))
  }
  assert_true(@framegate.parse_profile(Json("missing")) is None)
  assert_true(@framegate.parse_profile({ "name": "partial" }) is None)
  assert_true(@framegate.parse_profile([]) is None)
}
