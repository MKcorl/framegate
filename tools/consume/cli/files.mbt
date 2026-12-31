///|
fn child(root : String, name : String) -> String {
  if name.is_empty() {
    return root
  }
  (@path.Path(root) / @path.Path(name)).normalize().to_string()
}

///|
async fn regular(path : String) -> Unit {
  guard @fs.kind(path, follow_symlink=false) == Regular &&
    @fs.realpath(path) == path else {
    fail("Linked or non-regular input")
  }
}

///|
async fn source_files(root : String, pkg : @consume.Package) -> Unit {
  let (dirs, _, _) = @consume.suite(pkg.version)
  for dir in dirs {
    for name in @fs.readdir(child(root, dir), include_hidden=true) {
      if name.has_suffix(".mbt") && !name.has_suffix("test.mbt") {
        let key = if dir == "" { name } else { dir + "/" + name }
        guard pkg.hashes.contains(key) else { fail("Missing library source") }
      }
    }
  }
  for name, bytes in pkg.files {
    let path = child(root, name)
    regular(path)
    guard @fs.read_binary(path) == bytes else {
      fail("Package differs from local sources")
    }
  }
}

///|
async fn extract(pkg : @consume.Package, root : String) -> Unit {
  @fs.mkdir(root, permission=0o700)
  for name, bytes in pkg.files {
    let path = child(root, name)
    let dir = @path.Path(path).dirname().to_string()
    @fs.mkdir(dir, recursive=true, allow_existing=true, permission=0o700)
    guard @fs.realpath(dir) == dir else { fail("Linked extraction parent") }
    @fs.write_binary(path, bytes, create_mode=CreateNew, permission=0o600)
  }
}

///|
/// Do not silently skip hidden or extra entries. Compare bytes before and after
/// running the consumer. No symlinks, junctions or other special files.
async fn check_tree(root : String, pkg : @consume.Package) -> Unit {
  let pending = [""]
  let mut count = 0
  while pending.pop() is Some(prefix) {
    let dir = child(root, prefix)
    guard @fs.kind(dir, follow_symlink=false) == Directory &&
      @fs.realpath(dir) == dir else {
      fail("Linked dependency directory")
    }
    for base in @fs.readdir(dir, include_hidden=true) {
      let key = if prefix == "" { base } else { prefix + "/" + base }
      let path = child(root, key)
      match @fs.kind(path, follow_symlink=false) {
        Directory => pending.push(key)
        Regular => {
          regular(path)
          guard pkg.files.get(key) is Some(bytes) &&
            @fs.read_binary(path) == bytes else {
            fail("Installed file differs from package")
          }
          count += 1
        }
        _ => fail("Linked dependency entry")
      }
    }
  }
  guard count == pkg.files.length() else { fail("Missing installed file") }
}

///|
async fn check_output(name : String) -> String {
  guard !name.is_empty() else { fail("Missing output path") }
  let path = @path.Path(name).resolve()
  let parent = @fs.realpath(path.dirname().to_string())
  let dest = child(parent, path.basename().to_owned())
  guard @fs.kind(parent) == Directory && !@fs.exists(dest) else {
    fail("Use distinct new outputs in existing directories")
  }
  dest
}
