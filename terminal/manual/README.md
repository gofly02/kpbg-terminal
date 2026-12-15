# Hand-Made Part Overrides (`terminal/manual/`)

This folder holds hand-edited Blender parts that override individual procedurally generated terminal objects when `terminal/terminal.py` rebuilds the model. Anything saved here survives full script rebuilds without being overwritten.

---

## Quick Workflow for Blender Contributors

1. **Open the generated scene:** open `terminal/out/terminal.blend` in Blender 5.1 (or compatible).
2. **Pick an object to customize:** expand the `Terminal_LOD0` collection in the Outliner and select one of the generated objects (see the object table below).
3. **Edit the part in place:**
   - Keep the **exact object name** (for example, `KPBG_Monument_Sign`).
   - Keep the part in the terminal's world coordinate frame (`+X` West→East, `+Y` North/Landside, `+Z` up, metres). If you move or scale in Object Mode, applying transforms (`Ctrl+A → All Transforms`) is good practice, though the glTF exporter also applies transforms and modifiers automatically.
   - Use **only** the 7 existing terminal material names (see *Materials* below) and map UVs into the existing 4K texture atlas regions.
4. **Save the part alone with relative paths:**
   - Delete all other objects, cameras, lights, and unused collections so the `.blend` contains **only** the object(s) you are overriding (for example, `KPBG_Monument_Sign`, and optionally `KPBG_Monument_Sign_LOD1` / `KPBG_Monument_Sign_LOD2`).
   - Run **File → Clean Up → Recursive Unused Data-Blocks** to strip unused meshes/materials.
   - Run **File → External Data → Make Paths Relative** so every image path starts with `//` (never an absolute drive letter like `an absolute path` or `an absolute path` or `/home/`).
   - Save as `terminal/manual/<ObjectName>.blend` (one `.blend` per part is the convention).
5. **Rebuild and verify:**
   ```powershell
   & "an absolute path Files\Blender Foundation\Blender 5.1\blender.exe" `
     --background --factory-startup --python terminal\terminal.py -- out --export-bridges --export-only
   ```
   Check the console for the `=== Manual Parts Override Summary ===` block confirming your object was replaced cleanly, then inspect `terminal/out/terminal.blend` or render with `--monument-proof` / `--4k-pass`.

> **Important:** Once an object is overridden in `terminal/manual/`, it **no longer follows script changes**. If the column grid, wall elevations, or surrounding roofline change in `terminal.py`, the manual part must be re-fitted by hand in Blender.

---

## Generated Object Names & Candidate Guide

At build time, `terminal/terminal.py` splits the terminal into 14 named objects across three collections:
- `Terminal_LOD0`: un-suffixed names (`<Name>`)
- `Terminal_LOD1`: `<Name>_LOD1`
- `Terminal_LOD2`: `<Name>_LOD2`

### Best Candidates for Hand-Made Edits (Self-Contained)

| Object Name (LOD0) | LOD1 / LOD2 Objects | Generated Tris (LOD0 / 1 / 2) | Contents & Why It Is a Good Candidate |
| :--- | :--- | :---: | :--- |
| `KPBG_Monument_Sign` | `_LOD1`, `_LOD2` | 214 / 68 / 68 | Freestanding bilingual entrance monument sign, stone plinth, concrete pad, uplight housings. Zero coupling to building shell. |
| `KPBG_Entrance_Canopy` | `_LOD1`, `_LOD2` | 11,432 / 1,764 / 96 | North curbside curved tubular canopy, V-struts, cedar soffit, `DEPARTURES` / `ARRIVALS` sign cabinets. |
| `KPBG_Porte_Cochere` | `_LOD1`, `_LOD2` | 6,104 / 690 / 124 | Stone-pier porte-cochere, 3 pyramid skylights, and 2016 curved bowstring-truss entry atrium. |
| `KPBG_Chimneys` | `_LOD1`, `_LOD2` | 420 / 180 / 52 | Twin red-brick rooftop chimney cupolas and galvanized step/apron flashing along the 2007 ridge. |
| `KPBG_Rooftop_Units` | `_LOD1` *(none on LOD2)* | 5,950 / 596 / — | RTUs, ductwork, exhaust fans, roof hatches, gas pipes, walkway pads, access ladders, lightning rods. |
| `KPBG_Concourse_Furniture` | `_LOD1` *(none on LOD2)* | 30,086 / 626 / — | Holdroom tandem seating, gate podiums, FIDS screens, Rendezvous Café counter/tables, stanchions, pendants, wayfinding signs, bins. |
| `KPBG_Concourse_People` | *(LOD0 only)* | 6,848 / — / — | 26 static low-poly passengers and gate/café staff inside the Level 2 concourse. |
| `KPBG_Site_Fixtures` | `_LOD1`, `_LOD2` | 2,316 / 20 / 20 | Curbside sidewalk plinths, safety bollards, exterior wall-pack housings, curb globe lamp posts, twin flagpoles. |

### Structural / Grid-Coupled Objects (Editable, Must Be Re-Fitted If Grid Moves)

| Object Name (LOD0) | LOD1 / LOD2 Objects | Generated Tris (LOD0 / 1 / 2) | Contents & Coupling Notes |
| :--- | :--- | :---: | :--- |
| `KPBG_Core_2007` | `_LOD1`, `_LOD2` | 2,502 / 1,220 / 66 | 2007 brick/stone core walls, cross-hipped shingle roofs, arched fanlight, snow guards, gutters. |
| `KPBG_Wings_2018` | `_LOD1`, `_LOD2` | 8,332 / 2,052 / 232 | West & East 2018 curved-parapet metal-panel wings, clerestories, and Level 1 service faces. |
| `KPBG_Lower_Connector` | `_LOD1`, `_LOD2` | 5,448 / 1,236 / 404 | Central FIS/baggage connector, lower flat-roof infill wings, and airside/landside transitions. |
| `KPBG_Concourse_Shell` | `_LOD1`, `_LOD2` | 18,096 / 4,304 / 268 | South Level 2 curtain-wall concourse, curved sunshade canopy & V-struts, `GATE 1–4` cabinets, Level 1 CMU/doors. |
| `KPBG_Concourse_Interior` | `_LOD1` *(none on LOD2)* | 4,776 / 802 / — | Level 2 concourse structural frame (plan grid columns, girders, ceiling ribs), floor, back wall, cedar bulkhead, LED slots. |
| `KPBG_Gate_Stubs` | `_LOD1`, `_LOD2` | 348 / 228 / 78 | Fixed boarding-bridge mating portals (Gates 1 & 2) and Gate 4 elevated enclosed east walkway. Coupled to `GATES.md` coordinates. |

---

## How LOD1 and LOD2 Overrides Work

- **LOD0-only override (default):** If your `.blend` contains only `<ObjectName>` (for example, `KPBG_Monument_Sign`), `terminal.py` replaces the LOD0 object in `Terminal_LOD0` and **automatically keeps the generated `<ObjectName>_LOD1` and `<ObjectName>_LOD2`** in `Terminal_LOD1` and `Terminal_LOD2`.
- **Custom lower LODs (optional):** If your `.blend` also includes `<ObjectName>_LOD1` and/or `<ObjectName>_LOD2`, `terminal.py` replaces those generated lower-LOD objects too, preserving their collection membership and hidden viewport/render state.
- **glTF export:** Before exporting `kpbg_terminal_LOD{0,1,2}.gltf`, `terminal.py` joins evaluated temporary copies of all objects in each LOD collection into a single triangulated mesh so manual parts are seamlessly baked into the simulator glTF with zero extra draw calls.

---

## Materials Rule (Strict Validation)

Manual parts **must** use only the 7 canonical generated material names so they pick up the regenerated 4K (LOD0/LOD1) and 1K (LOD2) PBR texture sets and MSFS 2024 SDK material extensions:

1. `KPBG_Terminal_Masonry` — fieldstone, red brick, split-face CMU, cedar soffit, corrugated tug doors
2. `KPBG_Terminal_Walls` — evergreen/sage Kingspan metal panels, white ACM/aluminum trim, louvers, unlit diffusers
3. `KPBG_Terminal_Roof_Equip` — shingles, TPO, dark EPDM, standing seam, galvanized steel, coils, copper, concrete, safety yellow, dark steel
4. `KPBG_Terminal_Glass` — dark reflective punched/office glazing & door vision glass (night-only emissive in sim)
5. `KPBG_Terminal_Concourse_Glass` — Level 2 concourse 1" IGU curtain-wall glass (`ASOBO_material_glass_v2`)
6. `KPBG_Terminal_Interior_Lit` — 24/7 always-on concourse interior lighting & backlit screens
7. `KPBG_Terminal_Sign_Lit` — 24/7 always-on internally illuminated sign faces (`GATE 1–4`, `DEPARTURES`/`ARRIVALS`, monument sign)

When Blender appends a manual object, trailing library suffixes such as `.001` are stripped and rebound to the canonical material datablock automatically. **If a manual object has no material, an empty material slot, or any unknown material name, `terminal.py` rejects that object with a `[MANUAL REJECTED]` message and keeps the generated object intact.**

---

## Included Working Example: `KPBG_Monument_Sign.blend`

`KPBG_Monument_Sign.blend` demonstrates the complete workflow end to end:
- Derived directly from the generated `KPBG_Monument_Sign` (`214 tris`), isolated as a single object with strictly relative texture paths (`//../out/gltf/textures/...`).
- Adds a hand-crafted stepped pitched Adirondack fieldstone cap stone, dark charcoal metal drip-edge collar, metal crest ridge bar, and flanking stone end-pier caps (`310 tris`, `+96 tris` on LOD0 only; generated `KPBG_Monument_Sign_LOD1` and `KPBG_Monument_Sign_LOD2` are kept automatically).
- Uses only canonical materials (`KPBG_Terminal_Masonry`, `KPBG_Terminal_Walls`, `KPBG_Terminal_Roof_Equip`, `KPBG_Terminal_Sign_Lit`).
- Verified visually in `` and ``, and baked into `../out/gltf/kpbg_terminal_LOD0.gltf` (`102,968 tris`).
