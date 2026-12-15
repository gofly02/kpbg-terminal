# Notes for coding agents

This repository holds a generated model of the KPBG passenger terminal for Microsoft Flight Simulator 2024.

## Source of truth

- `terminal/terminal.py` builds the geometry, materials, cameras and exports; `terminal/texgen.py` generates
  the textures; `terminal/daycycle.py` renders the looping day cycle; `tools/make_msfs_project.py` writes the
  simulator project from the exported glTF.
- Everything under `terminal/out/` and `msfs/` is output. Do not edit outputs by hand; change the script and
  rebuild.

## Build

- `python tools/build.py` (Blender 5.1 headless through the `BLENDER` environment variable; versions in
  `requirements.txt`). It ends with `tools/check.py`, which must pass.
- After a rebuild, commit the changed `build-manifest.json` and `docs/previews/` with the script change; they
  are the record of what the change did. Generated files themselves (`terminal/out/`, `msfs/`) are ignored.
- The simulator step is manual: build `msfs/reproscenes-pbg-terminal.xml` in the Project Editor.

## Before reporting a change as done

1. The script runs to the end and the glTF files parse; buffer lengths match.
2. Renders of the affected views exist and you have looked at them against the evidence for the change.
3. Triangle counts per level of detail and texture memory are stated if they changed.
4. Anything not backed by a photograph, drawing or measurement is marked ASSUMED in the notes.
5. If the change affects the simulator (materials, lights, levels of detail), say whether it was checked in
   the simulator and at which version; a clean build is not that check.

## Never commit

- Reference photographs, drawings or imagery from third parties, or textures made from their pixels.
- Names, contact details, local paths, machine names or session links. Strip image metadata.
- Build output of the simulator (`msfs/Packages`, `_PackageInt`).

## Conventions

- One change per pull request, Conventional Commits, technical-record wording.
- Bump `VERSION` and add a `CHANGELOG.md` entry with every published change (semantic versioning).
- Licence: CC BY-NC-SA 4.0.
- Methods for this kind of work: https://github.com/thereprocase/msfs-agent-skills
