# Contributing

The model is generated. `terminal/terminal.py` and `terminal/texgen.py` rebuild the Blender scene, the
textures and every glTF export from scratch, so a hand-edited `.blend` or `.gltf` is overwritten by the next
build. Two ways of contributing survive a rebuild:

1. **A pull request against the scripts.** Keep it to one change, say what it changes on the building, and
   attach a render or a simulator capture from before and after.
2. **An issue with evidence.** Say what is wrong or missing, where on the building, and what it should be,
   with the photograph, drawing or measurement that shows it. The change is then made in the scripts.

If you prefer to work in Blender, open `terminal/out/terminal.blend`, make the change, and describe it in an
issue or pull request precisely enough to be reproduced in the script: which object, what moved or changed,
by how much. Attach the edited file as a reference; it will not be merged as it is.

## What helps most

Things that cannot be read from public sources:

**Photographs.** Uncropped JPEG or PNG, your own, with where you stood, which way you faced and the time of
day. Most wanted:

- the east service side of the terminal: doors, louvres, wall lights, the Gate 4 stairs;
- straight-on, eye-level views of the north entrance and the brick walls either side;
- the airside at dusk and at night, showing how much the glass reflects and how bright the interior is;
- close-ups of signs and of the rooftop equipment.

**Measurements.** Exact figures in feet or metres, from drawings you are entitled to share or measured on
site, with how each was taken: canopy soffit heights, sign cabinet sizes, the width of the glazing module,
clearances at the Gate 4 walkway.

**Testing in the simulator.** Captures from fixed positions at noon, dusk, 03:00 and in daytime rain, with
any warnings from the DevMode console and plain notes such as "apron floods too bright" or "Gate 3 sign
readable from 50 m". Give the package version from `manifest.json` and the simulator version.

## Ground rules

- Only contribute material you made or have the right to share. No photographs or drawings taken from
  other people's sites, and nothing that identifies a private person.
- Contributions are accepted under the repository's licence, CC BY-NC-SA 4.0.
- Versions follow semantic versioning; see `CHANGELOG.md`.
