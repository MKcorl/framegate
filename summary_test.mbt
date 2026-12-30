///|
test "batch distinguishes rejected from unavailable and escapes file names" {
  let rows =
    #|{"file":"a\n.mp4","passed":true,"findings":[],"motion_delta":0.1,"seam_delta":0.005}
    #|{"file":"b","passed":false,"findings":[{"level":"error","code":"frame.motion","detail":"weak"}]}
    #|{"file":"c","passed":false,"findings":[{"level":"error","code":"collector.error","detail":"missing"}]}
  let summary = @framegate.summarize_jsonl(rows).unwrap()
  assert_eq(summary.total, 3)
  assert_eq(summary.passed, 1)
  assert_eq(summary.rejected, 1)
  assert_eq(summary.unavailable, 1)
  assert_true(summary.text.contains("10.00%"))
  assert_true(summary.text.contains("0.50%"))
  assert_false(summary.text.contains("a\n.mp4"))
}

///|
test "invalid and contradictory results cannot be counted as success" {
  for
    row in [
      "", "{}", "{", "{\"file\":\"x\",\"passed\":false,\"findings\":[]}", "{\"file\":\"x\",\"passed\":true,\"findings\":[{\"level\":\"error\"}]}",
    ] {
    assert_true(@framegate.summarize_jsonl(row) is None)
  }
}

///|
test "diagnostic hints preserve a strict contract rejection" {
  let row =
    #|{"file":"x","passed":false,"motion_delta":0.02,"seam_delta":0.01,"findings":[{"level":"error","code":"frame.motion"}],"scan":{"count":30,"steps":29,"active_steps":2,"step_p90":0.02,"peak_tile":0.9,"longest_hold":20,"hold_start":4}}
  let s = @framegate.summarize_jsonl(row).unwrap()
  assert_eq(s.rejected, 1)
  assert_true(s.text.contains("闪烁"))
  assert_true(s.text.contains("局部变化"))
  assert_true(s.text.contains("第 90 百分位"))
}
