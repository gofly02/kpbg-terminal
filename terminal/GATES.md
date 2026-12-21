# KPBG Passenger Terminal — Native Simulator Jetway Attachment Data

## Arrowhead KPBG integration, model 0.2.8

Use these positions for the native KPBG_Steel_Jetway objects with this fork. Coordinates below
supersede the original survey targets further down. Headings are scenery object headings
in degrees true. Placement assumes the terminal at 44.6690124, -73.4720557, heading 157.472.
The airport XML supplies one GATE parking and one Jetway per row. Gate 3 remains clear.

| Gate | Local pivot (m) | Latitude | Longitude | Heading |
| --- | --- | --- | --- | --- |
| 1 | (-42.7, -67.5) | 44.668304210098 | -73.472226591136 | 310.472 |
| 2 | (-25.6, -67.5) | 44.668363063753 | -73.472027768512 | 247.472 |
| 4 | (50.4, -70.0) | 44.668604314775 | -73.471130481361 | 231.472 |

The fixed links descend from 5.08 m to a 4.64 m base. The bridge owns the
rotunda and its column. Link dimensions and mechanical travel are ASSUMED for simulator fit.
The +X tunnel points 90 degrees left of each XML heading. The parked bearings are
220.472, 157.472 and 141.472 degrees true. The three IK chains move the tunnel,
cab and bogie. The contact seal is rigid.

After generating the wall atlas, run
`python terminal/make_steel_jetway.py <airport-source>/SimObjects/Landmarks/kpbg_steel_jetway`.
Register that directory as a SimObject asset group with the same relative output path
under SimObjects. The airport project owns the placements and parking records.
Do not install the optional static bridges alongside the native ones.

## Original survey and design notes


Author: Repro  
Date: 2026-12-14  

---

## 1. Architecture & Simulator Integration Summary

Per project lead decision (`design note`), **all moving passenger boarding bridges (tunnels, cabs, hydraulic wheel bogies, exterior service stairs) are removed from the exported terminal glTF LODs (`terminal/out/gltf/kpbg_terminal_LOD{0,1,2}.gltf`)** so the scenery author can place **native animated MSFS jetways** that dock cleanly to aircraft doors.

What **remains baked into the terminal mesh** at each gate:
- **Gates 1 & 2:** Fixed Level 2 enclosed glass/aluminum portal stub centered cleanly in `plan` Bays `55–54` (`Gate 1`, `lx = -42.67 m`) and `53–52` (`Gate 2`, `lx = -25.60 m`), protruding from the south concourse wall (`ly = -63.0 → -65.5 m`) with rotunda mating collar, fixed cylindrical steel support column grounded on a concrete pad, overhead 3D backlit `GATE 1` / `GATE 2` sign cabinet, and the sweeping curved airfoil sunshade above it.
- **Gate 3 (Unbridged):** Clean full-height glazing bay centered in `plan` Bay `47–46` (`lx = +25.60 m`) beneath the overhead 3D backlit `GATE 3` sign cabinet (`ly = -63.0 m`); no jetway installed in survey (reserved for future native jetway).
- **Gate 4 (Custom Fixed Walkway + Native Jetway):** Fixed elevated enclosed east-side walkway exiting the east concourse wall (`(48.4, -39.5) → (50.4, -39.5) → (50.4, -65.5)`), supported by two grounded steel piers on concrete pads, terminating in the fixed rotunda mating collar at `(50.4, -65.5)` where a standard native jetway attaches cleanly.

Optional static fallback bridges (for Blender review renders or static fallback) are exported separately via `--export-bridges` into `terminal/out/gltf-bridges/kpbg_jetbridges_optional.gltf`.

---

## 2. Coordinate Frame & World Placement Reference

- **Terminal Local Origin `(0, 0, 0)`:** Ground level (`0.00 m` AGL) beneath terminal center (`44.6690124° N, -73.4720557° W`; `ENU = (-310.7 m, +2007.8 m)` from FAA ARP `44.650944444° N, -73.468138889° W`).
- **Blender Local Axes:** `+X` = ENE along terminal frontage (`067.472°` True), `+Y` = NNW toward landside curb (`337.472°` True), `+Z` = Up.
- **glTF 2.0 Axes (`+Y` Up):** `x_gltf = lx`, `y_gltf = lz`, `z_gltf = -ly`. Apply `-22.528°` yaw around `+Y` (or place in MSFS Scenery Editor at heading `337.472°` True for the `+Y` landside axis / `157.472°` True for the `-Y` airside concourse normal).

---

## 3. Gate-by-Gate Native Jetway Placement Table

| Gate | Fixed End Attachment (Local `X, Y, Z` m) | Fixed End World Coords (WGS84) | Door Floor Height AGL | Door Opening (W × H) | Facade Normal Heading (True) | Stowed Bridge Azimuth (True) | Stowed Reach (Rotunda → Cab) | Stand / Parking Notes (survey) | Real Bridge Type & Recommended MSFS Native Variant |
|---|---|---|---|---|---|---|---|---|---|
| **Gate 1** | Facade door: `(-42.67, -63.0, 5.08)`<br>Rotunda center: `(-42.67, -65.5, 5.08)` | Facade: `44.668342° N, -73.472249° W`<br>Rotunda: `44.668321° N, -73.472237° W` | `5.08 m` (`16'-8"`, `plan` exact) | `2.10 m × 2.55 m` (within `2.70 m × 2.80 m` fixed stub, Bay `55–54`) | `157.5°` T | `202.9°` T (stowed ~45° SW) | `30.8 m` (`101 ft`; cab tip `44.668064° N, -73.472392° W`) | Narrowbody stand (A320/B737/MD-80 class) angled SW off west concourse corner; painted yellow lead-in & hatched wheel safety zone visible in `` | **3-section telescoping corrugated steel apron-drive jetway** (opaque ribbed light-gray/off-white walls, white rotunda, dual-tire hydraulic drive bogie, exterior cab service stairs, under-bridge GPU/PCAir). **Use standard MSFS opaque corrugated-steel 3-tunnel apron-drive jetway.** |
| **Gate 2** | Facade door: `(-25.60, -63.0, 5.08)`<br>Rotunda center: `(-25.60, -65.5, 5.08)` | Facade: `44.668401° N, -73.472049° W`<br>Rotunda: `44.668380° N, -73.472037° W` | `5.08 m` (`16'-8"`, `plan` exact) | `2.10 m × 2.55 m` (within `2.70 m × 2.80 m` fixed stub, Bay `53–52`) | `157.5°` T | `159.1°` T (nearly straight SSE) | `20.9 m` (`69 ft`; cab tip `44.668204° N, -73.471945° W`) | Narrowbody stand directly south of west-central concourse; twin semicircular aircraft nose-gear/tug clearance arcs & hatched bridge safety lane clearly painted on concrete apron (``) | **3-section telescoping corrugated steel apron-drive jetway** (same opaque ribbed steel model as Gate 1, shorter stowed extension). **Use standard MSFS opaque corrugated-steel apron-drive jetway.** |
| **Gate 3** | Facade bay center: `(+25.60, -63.0, 5.08)` | `44.668577° N, -73.471451° W` | `5.08 m` (`16'-8"`, `plan` exact) | `2.10 m × 2.55 m` (open glazing Bay `47–46`) | `157.5°` T | *Unbridged* | *None installed (2024)* | Open concrete ramp position between Gate 2 and Gate 4; no bridge, no hatched bridge zone painted in survey (``) | **No bridge installed as of Spring 2024.** Leave empty for authentic 2024 layout, or attach a matching opaque steel native jetway if modeling future build-out. |
| **Gate 4** | Fixed walkway rotunda center: `(+50.4, -65.5, 5.08)` | `44.668642° N, -73.471152° W` | `5.08 m` (`16'-8"`, `plan` exact) | `2.10 m × 2.55 m` (at south end of fixed east walkway) | `157.5°` T | `125.8°` T (stowed ~32° SE) | `29.7 m` (`97 ft`; cab tip `44.668485° N, -73.470849° W`) | Narrowbody stand angled SE off east concourse corner; hatched safety lane & semicircular apron marking visible at bottom-right of `` | **Fixed elevated east walkway (baked into terminal mesh) + 3-section telescoping corrugated steel apron-drive jetway** pivoting from rotunda `(+50.4, -65.5)`. **Use standard MSFS opaque corrugated-steel apron-drive jetway attached to the terminal's fixed Gate 4 walkway stub.** |

---

## 4. Custom Bridge Evaluation (Per design note)

- **Gates 1, 2 & 4 Moving Bridges:** **No custom animated bridge is needed.** In `` (``), all three installed bridges are standard commercial 3-section opaque steel apron-drive passenger boarding bridges (JBT Jetway / TK style, white/light-gray corrugated steel tunnels, standard rotunda, dual-wheel bogie, side stairs). Native MSFS apron-drive jetways match them well and provide full docking animation.
- **Gate 4 Fixed East Walkway & Gate 1 FIS Connector Note:**
  - Gate 4's long enclosed elevated walkway running south along the exterior east wall of the concourse (`(48.4, -39.5) → (50.4, -65.5)`) **is fixed building architecture** (cannot be substituted by a native jetway link), so it is **kept as part of the terminal mesh** up to the rotunda mating face, where the native MSFS jetway attaches seamlessly.
