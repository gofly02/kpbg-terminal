# Changelog

Versions follow [Semantic Versioning](https://semver.org/): MAJOR.MINOR.PATCH. Before 1.0.0 the model is work
in progress and any release may change how it looks. The version is in `VERSION`, in the package's
`manifest.json` (`package_version`) and in the name of each release download.

- PATCH: fixes that do not add features (a texture or material fix, a documentation correction).
- MINOR: new or visibly changed content (new detail, lighting, interior, levels of detail).
- MAJOR: a change that needs action from the user (package renamed, placement or dependencies changed).

## 0.2.0 - 2026-12-14

- Lighting: the terminal model carries the always-on lights (lit interior, signs); a companion scenery
  SimObject `kpbg_terminal_lights` at the same origin and heading carries 34 lights in five fixture groups
  switched by rule (apron floods, wall lights and canopy downlights when not day or in rain or snow; parking
  poles when not day; half of the interior off 02:00 to 04:00).
- Glass: concourse glass shows the interior by day; panels and lenses glow only at night.
- Repository: generated files are no longer in version control. `build-manifest.json` lists every generated
  file with size, checksum and triangle or pixel counts; `docs/previews/` holds small copies of the renders;
  `tools/build.py` runs the whole build; `tools/check.py` runs the checks. Releases carry the built package,
  the generated sources and the full-size renders. History was rewritten once to drop the large files;
  earlier tags and downloads were removed.
- Known issues: half-interior schedule and rain rule not yet confirmed on the terminal; no collision mesh;
  jetways not placed.

## 0.1.4 - 2026-12-14

- Collaboration guide for people and agents at the top of the README; `AGENTS.md` added.

## 0.1.3 - 2026-12-14

- Added `CONTRIBUTING.md`: how to contribute to a generated model, and what helps most.

## 0.1.2 - 2026-12-14

- Added a looping 24-hour render of the terminal (`terminal/out/kpbg-terminal-daycycle.gif` and `.mp4`) with
  a computed sun path, and the script that makes it. No change to the model or the package; the 0.1.0
  download is still current.

## 0.1.1 - 2026-12-14

- Added the Blender scene (`terminal/out/terminal.blend`) so the model can be edited in Blender. No change
  to the model or the package; the 0.1.0 download is still current.

## 0.1.0 - 2026-12-14

First packaged release.

- Terminal model with three levels of detail, three 4096 px material sets, modelled concourse interior with
  furniture and figures.
- Simulator project generator (`tools/make_msfs_project.py`): placement at KPBG and exclusion of the stock
  buildings on the same ground.
- Known issues: concourse glass reflects fully and hides the interior by day; no interior light at night;
  signs and fixtures barely lit at night; light panels glow by day; no collision mesh; jetways not placed.
