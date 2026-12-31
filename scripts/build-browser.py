"""Build the offline browser preview from its MoonBit source and local assets."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def digest(text):
    value = hashlib.sha256(text.encode("utf8")).digest()
    return "sha256-" + base64.b64encode(value).decode("ascii")


def bundled_examples(folder):
    """Embed only the three named, checksum-pinned samples. All can be absent."""
    paths = [folder / f"{name}.mp4" for name in ("loop", "still", "cut")]
    if not any(p.exists() for p in paths):
        return {}
    manifest = folder / "SHA256SUMS"
    if not manifest.is_file() or any(not p.is_file() for p in paths):
        raise RuntimeError("Incomplete example videos or missing SHA256SUMS")
    checks = manifest.read_text("ascii").splitlines()
    result = {}
    for path in paths:
        if path.is_symlink() or path.resolve().parent != folder.resolve() or not 0 < path.stat().st_size <= 180000:
            raise RuntimeError("Invalid example video: " + path.name)
        pins = [row for row in checks if row.endswith("  " + path.name)]
        source = path.read_bytes()
        expected = hashlib.sha256(source).hexdigest() + "  " + path.name
        if pins != [expected] or source[4:8] != b"ftyp":
            raise RuntimeError("Invalid example checksum or header: " + path.name)
        result[path.stem] = base64.b64encode(source).decode("ascii")
    return result


def build():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / "framegate-demo.html"
    with tempfile.TemporaryDirectory(dir=dist, prefix="web-") as tmp:
        stage = Path(tmp).resolve()
        cmd = ["moon", "build", "cmd/browser", "--target", "js", "--release",
               "--deny-warn", "--output-json", "--target-dir", str(stage)]
        result = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE)
        if result.returncode:
            sys.stderr.buffer.write(result.stdout)
            raise SystemExit(result.returncode)
        found = []
        for line in result.stdout.splitlines():
            obj = json.loads(line)
            if obj.get("$message_type") == "artifact" and obj.get("target_backend") == "js" and (
                obj.get("package") == "MKcorl/framegate/cmd/browser"
            ):
                found.append(Path(obj["path"]).resolve(strict=True))
        if len(found) != 1 or not found[0].is_relative_to(stage):
            raise RuntimeError("Missing or ambiguous MoonBit JS artifact")
        web = ROOT / "web"
        preview = (web / "preview.js").read_text("utf8")
        marker = "/* bundled examples */ {}"
        if preview.count(marker) != 1:
            raise RuntimeError("Expected one bundled examples marker")
        examples = bundled_examples(ROOT / "examples" / "browser")
        code = {
            "CORE": found[0].read_text("utf8"),
            "UI": preview.replace(marker, json.dumps(examples, separators=(",", ":"))),
            "CSS": (web / "preview.css").read_text("utf8"),
        }
        html = (web / "index.html.in").read_text("utf8")
        for key, text in code.items():
            if "</script" in text.lower() or "</style" in text.lower():
                raise RuntimeError("Unexpected closing tag in " + key)
            for token, value in [("@" + key + "_HASH@", digest(text)), ("@" + key + "@", text)]:
                if html.count(token) != 1:
                    raise RuntimeError("Expected one " + token)
                html = html.replace(token, value)
        if len(html.encode("utf8")) > 1024 * 1024:
            raise RuntimeError("Browser demo exceeds 1 MiB")
        bundle = stage / "preview.html"
        bundle.write_bytes(html.encode("utf8"))
        bundle.replace(out)
    print(out)


if __name__ == "__main__":
    build()
