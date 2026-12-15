"""Write build-manifest.json: one entry per generated file, so that a change to the outputs shows as a
readable text diff although the outputs themselves are not in version control.

  python tools/make_manifest.py            write the manifest from terminal/out/
  python tools/make_manifest.py --check    compare terminal/out/ with the manifest; exit 1 on any difference

Listed: the exported glTF models, their buffers and textures, and the light SimObject. Per file: size and
SHA-256; per model: triangles; per texture: pixel size. Renders and the Blender scene are not listed (a
Blender file is not byte-stable between saves).
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "terminal" / "out"
MANIFEST = ROOT / "build-manifest.json"
FOLDERS = ("gltf", "gltf-bridges", "simobject")


def png_size(path):
    head = path.read_bytes()[:24]
    return list(struct.unpack(">II", head[16:24])) if head[:8] == b"\x89PNG\r\n\x1a\n" else None


def describe(path):
    data = path.read_bytes()
    entry = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    if path.suffix == ".png":
        entry["pixels"] = png_size(path)
    if path.suffix == ".gltf":
        model = json.loads(data)
        entry["triangles"] = sum(model["accessors"][p["indices"]]["count"] // 3 for m in model.get("meshes", []) for p in m["primitives"])
        entry["materials"] = len(model.get("materials", []))
        entry["lights"] = sum(1 for n in model.get("nodes", []) if any("light" in k for k in n.get("extensions", {})))
    return entry


def build():
    files = {}
    for folder in FOLDERS:
        for path in sorted((OUT / folder).rglob("*")):
            if path.is_file():
                files[path.relative_to(OUT).as_posix()] = describe(path)
    return {"version": (ROOT / "VERSION").read_text(encoding="utf-8").strip(), "files": files}


current = build()
if "--check" in sys.argv:
    stored = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    names = sorted(set(stored) | set(current["files"]))
    differences = [n for n in names if stored.get(n, {}).get("sha256") != current["files"].get(n, {}).get("sha256")]
    for name in differences:
        print("differs" if name in stored and name in current["files"] else ("missing" if name in stored else "extra"), name)
    print(f"{len(names) - len(differences)} of {len(names)} files match the manifest")
    sys.exit(1 if differences else 0)
MANIFEST.write_text(json.dumps(current, indent=1) + "\n", encoding="utf-8", newline="\n")
total = sum(f["bytes"] for f in current["files"].values())
print(f"{len(current['files'])} files, {total / 1e6:.1f} MB listed in {MANIFEST.name}")
