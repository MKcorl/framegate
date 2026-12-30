///|
/// An offline human summary of collector JSONL, including failed probes.
#derive(ToJson)
pub(all) struct BatchSummary {
  total : Int32
  passed : Int32
  rejected : Int32
  unavailable : Int32
  text : String
}

///|
fn percent(n : Double) -> String {
  let units = (n * 10000.0 + 0.5).to_int()
  let decimal = units % 100
  let pad = if decimal < 10 { "0" } else { "" }
  "\{units / 100}.\{pad}\{decimal}%"
}

///|
fn guidance(code : String) -> String {
  match code {
    "frame.isolated" =>
      "仅一帧达到运动下限。请检查单帧闪烁或放宽阈值。"
    "frame.motion" =>
      "全画面变化不足。检查实际运动范围及阈值。"
    "frame.seam" => "首尾差超限。请连续播放两遍，核对接缝。"
    "video.duration" => "检查画面实际时长，音轨可能比画面长。"
    "format.duration" => "检查容器总时长及片尾空白。"
    "video.frame_count" =>
      "声明与解码帧数不符，检查导出是否完整。"
    "audio.forbidden" => "按无声规格重新导出并移除音轨。"
    "audio.required" => "此规格需要音轨。"
    "video.width" | "video.height" => "核对导出尺寸和横竖方向。"
    "video.fps" => "核对导出帧率。"
    "collector.error" =>
      "无法检查，请先确认源文件和解码环境。"
    "frame.limit" => "亮度差只描述画面变化，交付前仍需回看。"
    "video.sar_unknown" => "未声明像素宽高比，请确认显示比例。"
    _ => "请按错误代码和测量值复核。"
  }
}

///|
fn describe_scan(row : Json, lines : Array[String]) -> Unit {
  let scan = field(row, "scan")
  guard scan is Object(_) else { return }
  guard field(scan, "steps") is Number(_) else { return }
  let count = field(scan, "count").stringify()
  let steps = field(scan, "steps").stringify()
  let active = field(scan, "active_steps").stringify()
  let run = field(scan, "longest_hold").stringify()
  let start = field(scan, "hold_start").stringify()
  lines.push(
    "  扫描 \{count} 帧    有效变化 \{active}/\{steps}    最长连续相同 \{run} 帧，从第 \{start} 帧起（从 0 计）",
  )
  match (field(scan, "active_steps"), field(scan, "steps")) {
    (Number(a, ..), Number(n, ..)) if a * 10.0 <= n =>
      lines.push(
        "  复核    变化集中在极少数帧，可能仅有闪烁或长时间停帧。",
      )
    _ => ()
  }
  match (field(row, "motion_delta"), field(scan, "peak_tile")) {
    (Number(m, ..), Number(t, ..)) if t >= 0.10 && t >= 4.0 * m =>
      lines.push(
        "  复核    局部变化达 \{percent(t)}，全画面均值可能低估小范围运动。",
      )
    _ => ()
  }
  match (field(row, "seam_delta"), field(scan, "step_p90")) {
    (Number(s, ..), Number(p, ..)) if s > 0.0 && s <= p && p > 0.0 =>
      lines.push(
        "  接缝    首尾差未超过普通邻帧差的第 90 百分位（\{percent(p)}）。",
      )
    _ => ()
  }
}

///|
/// Accept one object per line. A malformed or contradictory row invalidates
/// the batch so a broken pipe cannot be reported as a successful inspection.
pub fn summarize_jsonl(text : String) -> BatchSummary? {
  if text.length() > 16000000 {
    return None
  }
  let lines : Array[String] = []
  let mut total = 0
  let mut passed = 0
  let mut unavailable = 0
  for line in text.split("\n") {
    if line.trim().is_empty() {
      continue
    }
    let row = @json.parse(line, reject_duplicate_keys=true) catch {
      _ => return None
    }
    guard field(row, "passed") is True || field(row, "passed") is False else {
      return None
    }
    guard field(row, "file") is String(file) else { return None }
    guard field(row, "findings") is Array(findings) else { return None }
    let ok = field(row, "passed") is True
    let mut failed = false
    let mut missing = false
    for f in findings {
      let level = str(field(f, "level"))
      if level == "error" {
        failed = true
      } else if level != "warning" {
        return None
      }
      if str(field(f, "code")) == "collector.error" {
        missing = true
      }
    }
    if ok == failed || (ok && missing) {
      return None
    }
    total = total + 1
    if ok {
      passed = passed + 1
    }
    if missing {
      unavailable = unavailable + 1
    }
    let label = if ok {
      "通过"
    } else if missing {
      "未完成"
    } else {
      "拒绝"
    }
    let profile = str(field(row, "profile"))
    lines.push("")
    lines.push("\{total}  \{label}    \{file.escape()}    \{profile.escape()}")
    match (field(row, "motion_delta"), field(row, "seam_delta")) {
      (Number(m, ..), Number(s, ..)) =>
        lines.push(
          "  峰值亮度差 \{percent(m)}    首尾亮度差 \{percent(s)}",
        )
      _ => ()
    }
    describe_scan(row, lines)
    for f in findings {
      let code = str(field(f, "code"))
      let kind = if str(field(f, "level")) == "warning" {
        "提示"
      } else {
        "错误"
      }
      lines.push("  \{kind}    \{code.escape()}    \{guidance(code)}")
      if kind == "错误" {
        lines.push("          \{str(field(f,"detail")).escape()}")
      }
    }
  }
  if total == 0 {
    return None
  }
  let rejected = total - passed - unavailable
  let heading = "FrameGate  /  交付质检\n共 \{total} 个文件    通过 \{passed}    拒绝 \{rejected}    未完成 \{unavailable}\n"
  Some({
    total,
    passed,
    rejected,
    unavailable,
    text: heading + lines.join("\n"),
  })
}
