///|
pub let module_name = "MKcorl/framegate"

///|
pub let targets : ReadOnlyArray[String] = ["native", "js", "wasm", "wasm-gc"]

///|
pub fn suite(version : String) -> (Array[String], Int32, Int32) raise {
  match version {
    "0.4.0" => ([""], 5, 1)
    "0.5.0" => (["", "review"], 7, 2)
    "0.5.1" => (["", "review", "delivery"], 8, 2)
    _ => fail("Unsupported package version")
  }
}

///|
pub fn totals(version : String) -> Json raise {
  let (_, count, examples) = suite(version)
  let result : Map[String, Json] = Map([])
  for backend in targets {
    result[backend] = {
      "consumer_passed": Json(count),
      "readme_passed": Json(examples),
      "failed": 0,
    }
  }
  Json::object(result)
}

///|
/// The trusted local receipt is required for a newly published package.
/// ZIP metadata may differ on the server. Every uncompressed file must match.
pub fn expected_hashes(receipt : String) -> Map[String, String] raise {
  guard @json.parse(receipt, reject_duplicate_keys=true) is Object(data) &&
    data.get("mode") == Some(Json("local-package")) &&
    data.get("module") == Some(Json(module_name)) &&
    data.get("version") == Some(Json("0.5.1")) &&
    data.get("release_deny_warn") == Some(totals("0.5.1")) &&
    data.get("member_sha256") is Some(table) else {
    fail("Expected a verified local 0.5.1 receipt")
  }
  let hashes : Map[String, String] = @json.from_json(table)
  for name, hash in hashes {
    guard portable(name) &&
      hash.length() == 64 &&
      hash.iter().all(c => (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) else {
      fail("Invalid member name or checksum")
    }
  }
  guard hashes.contains("review/motion.mbt") &&
    hashes.contains("delivery/moon.pkg") &&
    hashes.contains("delivery/summary.mbt") &&
    hashes.get("scripts/consumer/api_test.mbt.in") is Some(test_hash) &&
    data.get("tests_sha256") == Some(Json(test_hash)) &&
    data.get("members_verified") == Some(Json(hashes.length())) &&
    data.get("member_map_sha256") == Some(Json(map_digest(hashes))) else {
    fail("Invalid local member map")
  }
  hashes
}

///|
pub fn check_index(
  index : String,
  version : String,
  checksum : String,
) -> Unit raise {
  let mut matched = 0
  for line in index.split("\n") {
    if line.trim().is_empty() {
      continue
    }
    guard @json.parse(line, reject_duplicate_keys=true) is Object(entry) else {
      fail("Invalid registry index")
    }
    if entry.get("name") == Some(Json(module_name)) &&
      entry.get("version") == Some(Json(version)) {
      matched += 1
      guard entry.get("checksum") == Some(Json(checksum)) &&
        entry.get("yanked") == Some(Json(false)) &&
        entry.get("license") == Some(Json("Apache-2.0")) &&
        entry.get("repository") ==
        Some(Json("https://github.com/MKcorl/framegate")) else {
        fail("Registry record mismatch")
      }
    }
  }
  guard matched == 1 else { fail("Expected exactly one registry record") }
}

///|
/// Use exactly the examples shipped in this version, including old releases.
pub fn readme_tests(readme : String, version : String) -> String raise {
  let (_, _, count) = suite(version)
  let doc = readme.replace_all(old="\r\n", new="\n")
  guard doc.contains("\u0060moon add \{module_name}@\{version}\u0060") else {
    fail("Wrong README install command")
  }
  let labels = ["motion witness", "motion confirmation"]
  let calls = ["@fg.scan_gray", "@review.motion320"]
  let lines = doc.split("\n").to_array()
  let tests = []
  for k in 0..<count {
    let mut found = 0
    for i, s in lines {
      if (
          s == "\u0060\u0060\u0060moonbit" ||
          s == "\u0060\u0060\u0060moonbit nocheck"
        ) &&
        i + 2 < lines.length() &&
        lines[i + 1] == "///|" &&
        lines[i + 2] == "test \"\{labels[k]}\" {" {
        let body = []
        let mut j = i + 1
        while j < lines.length() && lines[j] != "\u0060\u0060\u0060" {
          body.push(lines[j].to_owned())
          j += 1
        }
        let content = body.join("\n")
        guard j < lines.length() &&
          content.has_suffix("\n}") &&
          content.contains(calls[k]) else {
          fail("Malformed README example")
        }
        tests.push(content)
        found += 1
      }
    }
    guard found == 1 else { fail("Missing or duplicate README example") }
  }
  tests.join("\n\n") + "\n"
}

///|
/// Confirm that every library input in the compiler plan came from the
/// extracted or registry-installed dependency, never from the checkout.
pub fn check_plan(
  plan : String,
  pkg : Package,
  prefix : String,
  backend : String,
) -> Unit raise {
  let (packages, _, _) = suite(pkg.version)
  let lines = plan
    .replace_all(old="\r\n", new="\n")
    .replace_all(old="\\", new="/")
    .split("\n")
    .to_array()
  for subdir in packages {
    let dir = if subdir == "" { "" } else { subdir + "/" }
    let name = if subdir == "" {
      module_name
    } else {
      module_name + "/" + subdir
    }
    let expected = []
    for file in pkg.hashes.keys() {
      if file.strip_prefix(dir) is Some(rest) &&
        !rest.contains("/") &&
        rest.has_suffix(".mbt") &&
        !rest.has_suffix("test.mbt") {
        expected.push(prefix + "/" + file)
      }
    }
    let steps = lines.filter(line => {
      line.contains(" -pkg \{name} ") && line.contains("build-package ")
    })
    guard !expected.is_empty() &&
      steps is [line] &&
      (line.to_owned() + " ").contains(" -target \{backend} ") else {
      fail("\{backend}: missing dependency build step for \{name}")
    }
    // Members have portable names without spaces. Match the full argument,
    // including quoted SDK output, and count unexpected source paths too.
    let actual = []
    for token in line.split(" ") {
      let arg = token.trim(chars="\"'")
      if arg.has_suffix(".mbt") {
        actual.push(arg.to_owned())
      }
    }
    actual.sort()
    expected.sort()
    guard actual == expected else {
      fail("\{backend}: unexpected package sources")
    }
  }
}

///|
pub fn check_count(log : String, count : Int32) -> Unit raise {
  let rows = log.split("\n").filter(s => s.contains("Total tests:")).to_array()
  let expected = "Total tests: \{count}, passed: \{count}, failed: 0"
  guard rows is [row] &&
    (row.trim() == expected || row.trim() == expected + ".") else {
    fail("Unexpected consumer test totals")
  }
}
