"""One entry point for the whole build.

  python tools/build.py                 generate, then manifest, previews, simulator project and checks
  python tools/build.py --skip-blender  everything after generation (when terminal/out/ is already there,
                                        for example from the "generated sources" download of a release)

Stages:
  1. Blender, headless: terminal/terminal.py writes the scene, textures, glTF levels of detail and renders;
     terminal/make_lights_simobject.py writes the light SimObject. Blender is found through the BLENDER
     environment variable, else on PATH. Versions are pinned in requirements.txt and its header.
  2. tools/make_manifest.py, tools/make_previews.py
  3. tools/make_msfs_project.py writes msfs/, to be built in the simulator's Project Editor or with
     fspackagetool.exe (that step needs the simulator and is not run here).
  4. tools/check.py
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command):
    print(">", " ".join(str(c) for c in command), flush=True)
    subprocess.run([str(c) for c in command], check=True, cwd=ROOT)


if "--skip-blender" not in sys.argv:
    blender = os.environ.get("BLENDER") or shutil.which("blender")
    if not blender:
        sys.exit("Blender not found: set the BLENDER environment variable to blender.exe (version in requirements.txt)")
    run(blender, "--background", "--factory-startup", "--python", ROOT / "terminal" / "terminal.py")
    lights = ROOT / "terminal" / "make_lights_simobject.py"
    if lights.exists():
        run(sys.executable, lights)
run(sys.executable, ROOT / "tools" / "make_manifest.py")
run(sys.executable, ROOT / "tools" / "make_previews.py")
run(sys.executable, ROOT / "tools" / "make_msfs_project.py")
run(sys.executable, ROOT / "tools" / "check.py")
print("build finished; open msfs/reproscenes-pbg-terminal.xml in the simulator's Project Editor and choose Build All")
