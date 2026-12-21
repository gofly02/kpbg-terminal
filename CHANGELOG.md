# Changelog

Versions follow [Semantic Versioning](https://semver.org/): MAJOR.MINOR.PATCH. Before 1.0.0 the model is work
in progress and any release may change how it looks. The version is in `VERSION`, in the package's
`manifest.json` (`package_version`) and in the name of each release download.

- PATCH: fixes that do not add features (a texture or material fix, a documentation correction).
- MINOR: new or visibly changed content (new detail, lighting, interior, levels of detail).
- MAJOR: a change that needs action from the user (package renamed, placement or dependencies changed).

## 0.2.9 - 2026-12-21

- Curved the boarding bridge hood around the A320neo V2 fuselage after a
  Gate 1 fit check in MSFS 2024 1.9.37.0. Profile dimensions ASSUMED.
  The sill target, actuator travel and stowed transforms are unchanged.

## 0.2.8 - 2026-12-21

- Windowless corrugated fixed links, recessed ends and matching native IK jetway.
  Rest angles follow the annotated overhead view. Dimensions and travel limits ASSUMED.

## 0.2.7 - 2026-12-21

- Fitted glazed fixed links at Gates 1, 2 and 4 to the stock ASO_Jetway rotundas.
  The native object supplies the pivot column. Interface dimensions and bay spacing
  are ASSUMED for the simulator. Gate 3 remains unbridged.

## 0.2.6 - 2026-12-21

- Removed raised concrete sills at personnel and roll-up doors and continued masonry
  below grade. Rebuilt fixed gate and walkway supports with smooth round steel shafts
  extending through grade, without square pedestals (ASSUMED below-grade details).

## 0.2.5 - 2026-12-21

- Added static sliding glass entrances at the atrium and both vestibules. Removed
  curbside slabs and brought glazing to grade so airport markings remain visible.
- Replaced paired rectangular guards and pointed posts with round safety-yellow
  bollards. Extended foundations 35 cm below grade for terrain variation.
  Door and bollard dimensions and details are ASSUMED.

## 0.2.4 - 2026-12-21

- Preserved outward normals on the terminal walls, columns and curved wing fascias.
  Removed artificial vertical stripes from the block and brick textures. Aligned the brick,
  metal siding, canopy fascia and sidewalk mapping (ASSUMED module spacing).

## 0.2.3 - 2026-12-21

- Aligned exterior block courses across walls and pilasters using the atlas's 16 by 8 inch
  module (ASSUMED real-world dimensions). Matched fieldstone scale on entry walls and columns.
  Removed the raised airside base strip and pilaster pads to carry masonry down to the apron.

## 0.2.2 - 2026-12-21

- Resized eight exterior personnel doors to single leaves measuring 0.95 m by 2.13 m
  (ASSUMED dimensions). Adjusted the frames, thresholds, glazing and pulls to fit.
  Cleared the airside base trim and shifted one east service door 0.55 m north (ASSUMED)
  to clear the adjacent roll-up frame and bollard. Retained the other door centers.

## 0.2.1 - 2026-12-14

- Night lighting: the concourse is brightly and evenly lit at night (it read as closed in 0.2.0); the
  02:00 to 04:00 rule now switches off alternate ceiling rows, visibly dimming the hall. Checked in the
  simulator at 12:00, 22:00 and 03:00.
- Hand-made parts: `terminal/manual/` holds Blender files that replace generated objects of the same name at
  build time, with a README for Blender users; the monument sign is the first example (a cap stone added).
- The terminal is split into named parts so that individual parts can be replaced.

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
- Known issues: interior too dim at night (fixed in 0.2.1); rain rule not yet confirmed on the terminal; no
  collision mesh; jetways not placed.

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
