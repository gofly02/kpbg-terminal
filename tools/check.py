"""Checks that need neither Blender nor the simulator. Exit 1 on any failure.

  python tools/check.py

1. Every tracked text file is free of contact details, local paths, machine and tool-session names.
2. JSON and XML files parse; every glTF buffer and image reference resolves and buffer lengths match.
3. If terminal/out/ is present, it matches build-manifest.json.
4. VERSION matches the newest CHANGELOG.md entry.
"""
import json
import re
import subprocess
import sys
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAD = re.compile(r"(?i)[\w.+-]+@[\w-]+\.[a-z]{2,}|\(?\d{3}\)?[ .-]\d{3}[.-]\d{4}|users[\\/]|\b[A-Z]:[\\/](?!\\?Program Files|\\?Windows|\\?MSFS 2024 SDK)"
                 r"|session_[0-9A-Za-z]{6,}|anthropic|\bclaude\b|\bgemini\b")
failures = []
tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
for name in filter(None, tracked):
    path = ROOT / name
    if path.suffix.lower() in (".md", ".py", ".json", ".xml", ".txt", ".cfg", "") and path.name != "LICENSE" and path.is_file():
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").split("\n"), 1):
            if name == "tools/check.py" and "BAD = " in line or line.strip().startswith('r"|session_'):
                continue
            match = BAD.search(line)
            if match and not ("sha256" in line):
                failures.append(f"hygiene {name}:{number}: {match.group(0)!r}")
for path in list(ROOT.rglob("*.gltf")) + list(ROOT.rglob("*.json")):
    if {".git", "_PackageInt", "Packages", "PackagesMetadata"} & set(path.parts):
        continue
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        failures.append(f"json {path.relative_to(ROOT)}: {error}")
        continue
    if path.suffix == ".gltf":
        for buffer in data.get("buffers", []):
            target = path.parent / buffer["uri"]
            if not target.is_file() or target.stat().st_size != buffer["byteLength"]:
                failures.append(f"gltf {path.relative_to(ROOT)}: buffer {buffer['uri']} missing or wrong length")
        for image in data.get("images", []):
            folders = (path.parent, path.parent / "textures", path.parent.parent / "texture")
            if not any((folder / Path(image["uri"]).name).is_file() or (path.parent / image["uri"]).is_file() for folder in folders):
                failures.append(f"gltf {path.relative_to(ROOT)}: image {image['uri']} not found")
for path in ROOT.rglob("*.xml"):
    if ".git" in path.parts or "_PackageInt" in path.parts or "Packages" in path.parts:
        continue
    try:
        xml.dom.minidom.parse(str(path))
    except Exception as error:                              # any parser error is a failure of this check
        failures.append(f"xml {path.relative_to(ROOT)}: {error}")
if (ROOT / "terminal" / "out" / "gltf").is_dir():
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "make_manifest.py"), "--check"], capture_output=True, text=True)
    print(result.stdout.strip().split("\n")[-1])
    if result.returncode:
        failures.append("manifest: terminal/out/ differs from build-manifest.json (run tools/make_manifest.py after a rebuild)")
version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
newest = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
if not newest or newest.group(1) != version:
    failures.append(f"version: VERSION is {version}, newest changelog entry is {newest.group(1) if newest else 'missing'}")
print("\n".join(failures) if failures else "all checks passed")
sys.exit(1 if failures else 0)
