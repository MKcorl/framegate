///|
fn[T] rejects(f : () -> T raise) -> Unit raise {
  ignore(f()) catch {
    _ => return
  }
  fail("Invalid input was accepted")
}

///|
fn fixture() -> @zip.Archive {
  let a = @zip.Archive()
  a.insert(
    "moon.mod",
    b"name = \"MKcorl/framegate\"\nversion = \"0.5.1\"\n",
    compression=Store,
  )
  for
    path in [
      "moon.pkg", "LICENSE", "README.md", "README.mbt.md", "scripts/consumer/moon.pkg.in",
      "scripts/consumer/api_test.mbt.in", "review/moon.pkg", "review/motion.mbt",
      "review/confirm.mbt", "delivery/moon.pkg", "delivery/summary.mbt", "root.mbt",
      "root_test.mbt",
    ] {
    a.insert(path, b"contents")
  }
  a
}

///|
test "verify archive bytes, historical signatures and lexical map ordering" {
  // SHA-256 of {"abc": "123", "z": "5"} computed independently with Node.
  assert_eq(
    map_digest({ "z": "5", "abc": "123" }),
    "96e97b6ba20f0a8f6ced557d93d2ee7357c431f1e86a97667f655f2ac6c49b9a",
  )
  let zip = @zip.write(fixture())
  assert_eq(inspect_zip(zip, "0.5.1").files.length(), 14)
  for version in ["0.4.0", "0.5.0", "0.5.2"] {
    rejects(() => inspect_zip(zip, version))
  }
  let damaged = zip.to_array()
  // First stored member follows its 30-byte header and 8-byte name.
  damaged[38] = b'?'
  rejects(() => @zip.read_all(Bytes::from_array(damaged)))
  rejects(() => inspect_zip(Bytes::from_array(damaged), "0.5.1"))
}

///|
test "unsafe paths, archived material, missing subpackages and divergent docs" {
  for
    name in [
      "../bad", "/bad", "a//b", "a/./b", "a\\bad", "NUL.txt", "a:stream", "a.", "ReadMe.MD",
      "bench/raw", "tool.Py", "scripts/lib.pyc", "helper.pyw", "types.pyi", "test.pyz",
      "demo.IPYNB",
    ] {
    let a = fixture()
    a.insert(name, b"bad")
    let zip = @zip.write(a)
    rejects(() => inspect_zip(zip, "0.5.1"))
  }
  let a = fixture()
  assert_true(a.remove("delivery/moon.pkg"))
  rejects(() => inspect_zip(@zip.write(a), "0.5.1"))
  let b = fixture()
  assert_true(b.replace("README.md", b"mismatch"))
  rejects(() => inspect_zip(@zip.write(b), "0.5.1"))
}

///|
test "local receipt binds full member map and exact successful suites" {
  let pkg = inspect_zip(@zip.write(fixture()), "0.5.1")
  let data : Map[String, Json] = {
    "module": "MKcorl/framegate",
    "mode": "local-package",
    "version": "0.5.1",
    "member_sha256": Json(pkg.hashes),
    "members_verified": 14,
    "tests_sha256": Json(pkg.hashes["scripts/consumer/api_test.mbt.in"]),
    "member_map_sha256": Json(pkg.map_sha),
    "release_deny_warn": totals("0.5.1"),
  }
  assert_true(expected_hashes(Json::object(data).stringify()) == pkg.hashes)
  for
    key in [
      "mode", "module", "version", "member_sha256", "members_verified", "tests_sha256",
      "member_map_sha256", "release_deny_warn",
    ] {
    let invalid = data.copy()
    invalid[key] = if key == "release_deny_warn" {
      totals("0.5.0")
    } else {
      Json("invalid")
    }
    rejects(() => expected_hashes(Json::object(invalid).stringify()))
  }
}

///|
test "index identifies exactly one non-yanked record and the matching ZIP" {
  let row =
    #|{"name":"MKcorl/framegate","version":"0.5.0","checksum":"digest","license":"Apache-2.0","repository":"https://github.com/MKcorl/framegate","yanked":false}
  check_index("{}\r\n" + row + "\r\n", "0.5.0", "digest")
  for
    bad in [
      "",
      "[]\n" + row,
      row + "\n" + row,
      row.replace(old="false", new="true"),
      row.replace(old="digest", new="other"),
      row.replace(old="0.5.0", new="0.4.0"),
      row.replace(old="Apache-2.0", new="unknown"),
      row.replace(old="github", new="untrusted"),
    ] {
    rejects(() => check_index(bad, "0.5.0", "digest"))
  }
}

///|
test "plans cover only installed library files, one step per requested target" {
  let pkg = inspect_zip(@zip.write(fixture()), "0.5.1")
  let plan =
    #|moonc build-package ./local/root.mbt -pkg MKcorl/framegate -target native
    #|moonc build-package ./local/review/confirm.mbt ./local/review/motion.mbt -pkg MKcorl/framegate/review -target native
    #|moonc build-package ./local/delivery/summary.mbt -pkg MKcorl/framegate/delivery -target native
  check_plan(plan, pkg, "./local", "native")
  let windows = plan
    .replace_all(old="./local/", new=".\\local\\")
    .replace_all(old="\n", new="\r\n") +
    "\r\n"
  check_plan(windows, pkg, "./local", "native")
  check_plan(
    windows.replace(old=".\\local\\root.mbt", new="\".\\local\\root.mbt\""),
    pkg,
    "./local",
    "native",
  )
  for
    bad in [
      "",
      plan + "\n" + plan,
      plan.replace(old="native", new="js"),
      plan.replace(old="./local/root", new="./checkout/root"),
      plan.replace(old="./local/review/confirm.mbt", new=""),
      plan.replace(
        old="./local/root.mbt",
        new="./local/root.mbt \"./other/injected.mbt\"",
      ),
      plan.replace(
        old="./local/root.mbt",
        new="./local/root.mbt ./local/root_test.mbt",
      ),
    ] {
    rejects(() => check_plan(bad, pkg, "./local", "native"))
  }
}

///|
test "README version, unique named example, exact API and documentation counts" {
  let tick = "\u0060"
  let fence = tick + tick + tick
  let label = tick + "moon add MKcorl/framegate@0.4.0" + tick
  let example = "\n" +
    fence +
    "moonbit nocheck\n///|\ntest \"motion witness\" {\n  @fg.scan_gray()\n}\n" +
    fence
  let doc = label + example
  assert_true(readme_tests(doc, "0.4.0").contains("@fg.scan_gray"))
  assert_eq(
    readme_tests(doc.replace_all(old="\n", new="\r\n"), "0.4.0"),
    readme_tests(doc, "0.4.0"),
  )
  for
    bad in [
      doc + example,
      doc.replace(old="@fg.scan_gray", new="other"),
      doc.replace(old="0.4.0", new="0.4.01"),
    ] {
    rejects(() => readme_tests(bad, "0.4.0"))
  }
  assert_eq(suite("0.4.0"), ([""], 5, 1))
  assert_eq(suite("0.5.0"), (["", "review"], 7, 2))
  assert_eq(suite("0.5.1"), (["", "review", "delivery"], 8, 2))
  let ok = "Total tests: 8, passed: 8, failed: 0\n"
  check_count(ok, 8)
  for
    bad in [
      "",
      ok + ok,
      ok.replace(old="8", new="7"),
      ok.replace(old="failed: 0", new="failed: 1"),
    ] {
    rejects(() => check_count(bad, 8))
  }
}
