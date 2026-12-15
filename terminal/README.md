# Plattsburgh International Airport (`KPBG`) — Standalone Passenger Terminal Asset

Author: Repro  
Target Simulator: Microsoft Flight Simulator 2024 (`glTF 2.0` + `ASOBO_street_light` + `ASOBO_material_day_night_switch` + `ASOBO_material_emissive` + `ASOBO_material_glass_v2` + `ASOBO_material_detail_map`, `+Y` up, metres, triangles only)  
Status: **4K Hero Release + MSFS 2024 SDK Lighting Complete** (`design note` through `design note`, 4K 3-set native textures + 1K LOD2 copies, 40 `ASOBO_street_light` emitters across all LODs, 24/7 interior lighting, dusk-to-dawn exterior switching, SDK `ASOBO_material_glass_v2`, and 24-hour solar day-cycle animation verified)

---

## 1. Asset Specifications & Budget Report (4K Hero Release)

### Geometry & LOD Hierarchy (`terminal/out/gltf/` — Native MSFS Jetway Ready)
Per `design note`, the three moving passenger boarding bridges (Gates 1, 2, 4) are **removed from the terminal glTF LODs** so native animated MSFS jetways dock cleanly to the terminal's fixed gate stubs, rotunda pedestals, and Gate 4 fixed east walkway (see [`GATES.md`](GATES.md)). Static fallback bridges are exported separately behind `--export-bridges` into `terminal/out/gltf-bridges/`.

| Export File | Triangles | Vertices | Primitives / Materials | Texture Tier | Notes |
|---|---:|---:|---|---|---|
| `out/gltf/kpbg_terminal_LOD0.gltf` | **103,052** | 193,310 | 7 / 7 + **11 always-on SDK lights** | **4K (`4096×4096`)** + `512` mottle | Hero detail (`< 150,000` allowance): ModelLib always-on lighting only (11 `360°` interior 24h lights, always-on West-row ceiling LEDs, backlit sign cabinets); includes `manual/KPBG_Monument_Sign.blend` cap stone |
| `out/gltf/kpbg_terminal_LOD1.gltf` | **13,800** | 27,080 | 7 / 7 + **11 always-on SDK lights** | **4K (`4096×4096`)** + `512` mottle | Mid-range (`13.4%` of LOD0): simplified interior shell & block furniture, single glazing reveal, zero people |
| `out/gltf/kpbg_terminal_LOD2.gltf` | **1,408** | 2,820 | 5 / 5 + **11 always-on SDK lights** | **1K (`1024×1024`)** + `512` mottle | Far silhouette (`< 2,000` budget): flat painted emissive glazing only, zero interior geometry, dedicated `1K` texture copies |
| `out/simobject/kpbg_terminal_lights/` | **710 / 466 / 158** (`LOD00/01/02`) | — | 5 lens groups + **40 ruled SDK lights** | Untextured emissive PBR | Companion MSFS 2024 Scenery SimObject (`StaticObject`) placed at identical origin & heading (`337.472° T`); RPN `<Behaviors>` switch `Floods_Apron`, `WallPacks`, `Canopy_Downlights`, `Parking_Poles`, and `Interior_Half` across all 3 LODs |
| `out/gltf-bridges/kpbg_jetbridges_optional.gltf` | **2,856** | 5,250 | 3 / 3 | **4K (`4096×4096`)** + `512` mottle | Optional standalone static preview/fallback bridges (Gates 1, 2, 4) |

- **Materials (7 in LOD0/LOD1, 5 in LOD2 — all sharing the same 3 × 4K PBR sets + 1 × 4K Emissive, ZERO extra VRAM):**
  1. `KPBG_Terminal_Masonry` — Native 4K PBR (`kpbg_masonry_*`, 4 × `1024 px` bands: fieldstone, modular brick, `8"×16"` split-face CMU, cedar wood soffit & overhead tug doors) + `ASOBO_material_detail_map` (`UVScale: 0.431`)
  2. `KPBG_Terminal_Walls` — Native 4K PBR (**strictly unlit** on glTF export — zero `emissiveTexture`/`emissiveFactor`!) + `ASOBO_material_detail_map` (`UVScale: 0.371`) covering exterior metal panels, trims, and unlit fixture housings/lenses (overlaid by glowing lenses in companion SimObject `kpbg_terminal_lights` when switched ON)
  3. `KPBG_Terminal_Roof_Equip` — Native 4K PBR (`kpbg_roof_*`, 4 × `2048 px` quadrants: seamless 64-course shingles, TPO seams & induction-weld fasteners, EPDM, standing-seam metal, riveted HVAC, coils, copper, walkway pads & concrete) + `ASOBO_material_detail_map` (`UVScale: 0.593`)
  4. `KPBG_Terminal_Glass` — Painted non-concourse architectural glazing (landside ticketing wings, 2007 offices, dark reflective door vision lites & overhead tug-door windows, `LOD2` concourse fallback): **Dusk-to-Dawn Switched** (`emissiveFactor: [65, 65, 65] cd/m²`, `ASOBO_material_day_night_switch: {enabled: true}`, `ASOBO_material_emissive: {emissiveDayMultiplier: 0.0, emissiveNightMultiplier: 1.0}`)
  5. `KPBG_Terminal_Concourse_Glass` *(LOD0 & LOD1 only)* — Physically normal MSFS 2024 SDK Glass (`alphaMode: "BLEND"`, `doubleSided: false`, `baseColorFactor: [0.18, 0.22, 0.24, 0.04]`, `metallicFactor: 0.0`, `roughnessFactor: 0.02`, `ASOBO_material_glass_v2: {glassWidth: 0.0}`) revealing the 24/7-lit 3D Level 2 concourse hall while retaining normal exterior reflections
  6. `KPBG_Terminal_Interior_Lit` *(LOD0 & LOD1 only; shares Set 2 4K textures)* — **24/7 Always-ON** glazed concourse interior material (**no** day/night switch; `emissiveFactor: [420, 420, 420] cd/m²`, `ASOBO_material_emissive: {emissiveDayMultiplier: 2.0, emissiveNightMultiplier: 1.0}`) giving `~420 cd/m²` warm-neutral linear LED ceiling bars (West column of every bay `0..10`) & 4 even copper drum pendants alongside gamma-calibrated `~14–18 cd/m²` warm light grey-beige indirect bounce on interior floor/walls/ceiling
  7. `KPBG_Terminal_Sign_Lit` *(shares Set 2 4K textures)* — **24/7 Always-ON** internally illuminated sign cabinets & interior backlit displays (`GATE 1–4`, `DEPARTURES / DÉPARTS`, `ARRIVALS / ARRIVÉES`, monument sign, overhead wayfinding signs, active gate FIDS, cafe menu boards, vending fronts; `emissiveFactor: [65, 65, 65] cd/m²`, `ASOBO_material_emissive: {emissiveDayMultiplier: 0.35, emissiveNightMultiplier: 1.0}`)
- **World Placement:** Origin `(0, 0, 0)` at ground level beneath terminal center (`44.6690124° N, -73.4720557° W`; `ENU = (-310.7 m, +2007.8 m)` from FAA ARP). Rotate `-22.528°` yaw around `+Y` to align with True North (`157.472°` runway grid).

### Texture Memory Report (Before 2K vs. After Native 4K + 1K LOD2 Copies)
Zero external or photo-copied pixels; 100% deterministic native `4096×4096` procedural synthesis via `terminal/texgen.py` (no upscaling).

| Texture File | Resolution | Slot | Disk Size (PNG) | Est. BCn VRAM (w/ Mips) |
|---|---|---|---:|---:|
| `` | `4096×4096` | Set 1 Masonry/Wood/Doors Albedo (sRGB) | `10.66 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Set 1 Masonry/Wood/Doors Normal (Linear) | `24.68 MB` | `21.33 MB` (BC5) |
| `` | `4096×4096` | Set 1 Masonry/Wood/Doors ORM (Linear) | `5.57 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Set 2 Metal/Signage/Glazing Albedo (sRGB) | `2.44 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Set 2 Metal/Signage/Glazing Normal (Linear) | `2.32 MB` | `21.33 MB` (BC5) |
| `` | `4096×4096` | Set 2 Metal/Signage/Glazing ORM (Linear) | `0.99 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Set 3 Roof/Equip/Concrete Albedo (sRGB) | `6.87 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Set 3 Roof/Equip/Concrete Normal (Linear) | `9.88 MB` | `21.33 MB` (BC5) |
| `` | `4096×4096` | Set 3 Roof/Equip/Concrete ORM (Linear) | `2.57 MB` | `10.67 MB` (BC1) |
| `` | `4096×4096` | Night Emissive (sRGB) | `0.64 MB` | `10.67 MB` (BC1) |
| `` (+ `.xml`) | `512×512` | Shared `ASOBO_material_detail_map` (`MTL_BITMAP_ADD_DECAL0`) | `0.06 MB` | `0.17 MB` (BC1) |
| **LOD0 / LOD1 Total (Before 2K → After 4K)** | **10 × `4096` + 1 × `512`** | **3 PBR sets + 1 Emissive + 1 Mottle** | **`11.03 → 66.68 MB`** | **`~24.2 → ~138.8 MB`** *(35% below `214 MB` BTV comparable)* |
| **LOD2 Dedicated 1K Copies (`*`)** | **10 × `1024` + 1 × `512`** | **Used exclusively by `kpbg_terminal_LOD2.gltf`** | **`7.21 MB`** | **`~8.8 MB`** |

### Main Wall & Signage Texel Density Report (Before 2K Single Wall Set → After 4K Split Sets)

| Surface | Before (2K, 8 × `256 px` bands) | After (4K, 2 wall sets × 4 × `1024 px` bands) | Improvement |
|---|---|---|---|
| **Airside Level 1 Split-Face CMU (`4.95 m` tall)** | `1.93 cm/px` V × `0.68 cm/px` H | **`0.48 cm/px` V × `0.50 cm/px` H** *(isotropic `8"×16"`)* | **4.0× vertical** |
| **Airside Evergreen Metal Piers (`4.07 m` tall)** | `1.59 cm/px` V × `0.40 cm/px` H | **`0.40 cm/px` V × `0.25 cm/px` H** | **4.0× vertical** |
| **Airside Overhead Tug Doors (`4.2 × 3.4 m`)** | `1.33 cm/px` V × `0.82 cm/px` H | **`0.33 cm/px` V × `0.21 cm/px` H** | **4.0× both axes** |
| **2007 Entrance Fieldstone (`4.3 m` base / `5.35 m` piers)** | `1.68–2.09 cm/px` V | **`0.42–0.52 cm/px` V × `0.34 cm/px` H** | **4.0× vertical** |
| **2007 Red Brick Flank (`3.10 m` tall)** | `1.21 cm/px` V × `0.59 cm/px` H | **`0.30 cm/px` V × `0.29 cm/px` H** *(isotropic)* | **4.0× vertical** |
| **2018 Landside Pale Sage Wing Walls (`5.20 m` tall)** | `2.03 cm/px` V × `0.68 cm/px` H | **`0.51 cm/px` V × `0.39 cm/px` H** | **4.0× vertical** |
| **2007 Shingle Roof Planes (all 8 hips/gables)** | `1.5–6.1 cm/px` *(trapezoid-stretched)* | **`0.44 cm/px` V × `0.44 cm/px` H** *(planar `5.5"` exposure)* | **3.4–13.9×** |
| **Monument Sign (`5.33 × 1.92 m` face)** | `0.95 × 0.79 cm/px` *(2.48× stretched)* | **`0.37 × 0.37 cm/px`** *(exact `1:1`)* | **2.6× & zero stretch** |
| **Airside `GATE 1..4` Sign Faces (`2.58 × 0.76 m`)** | `2.06 × 1.08 cm/px` *(4.21× stretched)* | **`0.46 × 0.46 cm/px`** *(exact `1:1`)* | **4.5× & zero stretch** |
| **Canopy `DEPARTURES` / `ARRIVALS` (`4.82 × 0.54 m`)** | `2.68 × 1.55 cm/px` *(3.95× stretched)* | **`0.34 × 0.34 cm/px`** *(exact `1:1`)* | **7.9× & zero stretch** |

### MSFS 2024 SDK Lighting Schedule & Material Verification (Docs Verified vs. Assumed)

#### Authoritative MSFS 2024 SDK Documentation & Exporter Sources Used
All MSFS 2024 glTF extensions were verified directly against the local MSFS 2024 SDK (`an absolute path 2024 SDK\Documentation\public\retail\`, `an absolute path 2024 SDK\Schemas\`, and the official MSFS 2024 Blender exporter `an absolute path 2024 SDK\Tools\Blender\addons\io_scene_gltf2_msfs_2024\`):
- **SDK Page Titles Consulted:**
  1. **`Light Tools`** (`models-and-textures/plugins/light-tools`) — Defines **Street Lights** (*"fast lights"*, highly optimised for multiple scenery lights, conical `0°–360°`, candela intensity, `Day Night Cycle` / `Night Only`, `Lens Flare`), **Advanced Lights** (more computationally expensive, not linked to day/night cycle), and the explicit rule: *"Lights should be present on all LODs for the scenery element, otherwise users will see the lights 'pop' into existence as the LODs change."*
  2. **`glTF Schemas`** (`models-and-textures/plugins/gltf-schemas`) + `Schemas/ASOBO_material_emissive/gltf.ASOBO_material_emissive.schema.json` + `Schemas/ASOBO_material_glass_v2/gltf.ASOBO_material_glass_v2.schema.json`
  3. **`FlightSim Materials`** & **`FlightSim Material Parameters`** (`models-and-textures/textures/materials/flightsim-materials` & `flightsim-material-parameters`) — Documents `Day Night Cycle`, `Emissive Scale / Multiplier`, `Day Multiplier`, `Night Multiplier`, `Standard`, and `Glass` (`Glass Thickness (mm)`).
  4. **`Translucent Elements`** (`models-and-textures/modeling/aircraft/cockpit/textures/translucent-elements`) — Official Glass setup: `Glass` preset, `alphaMode: "BLEND"`, `Base Colour Alpha: 0.01`, `Roughness: 0.0`, `Metalness: 0.0` (our prior export mistakenly had `metallicFactor: 0.15`, `alpha: 0.28`, and deprecated MSFS 2020 `ASOBO_material_glass` with `glassReflectionMaskFactor: 1.0`, causing the chrome-mirror defect in ``).
  5. **`Exterior Lights` (section *"Light Materials And Textures"*)** & **`Cockpit And Cabin Lights`** — Confirms MSFS 2024 emissive intensity is physical **candela/m² (`cd/m²`)**, and confirms `emissiveFactor` scales luminance directly.
- **Confirmed Directly from `io_scene_gltf2_msfs_2024` Exporter Source:**
  - **Scenery Model Lights (`asobo_street_light.py`, `msfs_light_extensions.py`):** Written on glTF `node`s as **`ASOBO_street_light`** (replacing deprecated MSFS 2020 `ASOBO_macro_light`) with fields `color` (linear RGB), `intensity` (cd), `day_night_cycle`, `daytime_intensity` (emitted when `day_night_cycle == false`), `cone_angle`, `has_symmetry`, `flash_frequency`, `flash_duration`, `flash_phase`, `rotation_phase`, `rotation_speed`, `random_phase`, `flare_enabled`, `flare_only`. Node rotation post-multiplies `Rx(180°)` so the cone emits along the glTF node's **local `+Z` axis** (verified empirically against Blender's glTF exporter).
  - **Emissive Day/Night & Scaling (`asobo_material_day_night_switch.py`, `asobo_material_emissive.py`, `asobo_material_common.py`):** Night-only switching uses `"ASOBO_material_day_night_switch": {"enabled": true}`; separate day/night multipliers use `"ASOBO_material_emissive": {"emissiveDayMultiplier": ..., "emissiveNightMultiplier": ...}`; HDR luminance is written directly into `emissiveFactor` (`cd/m²`) while `KHR_materials_emissive_strength` is explicitly stripped (`pop("KHR_materials_emissive_strength")`).
  - **MSFS 2024 Glass (`asobo_material_glass.py`):** Uses `"ASOBO_material_glass_v2": {"glassWidth": 0.0}` with `alphaMode: "BLEND"`, `metallicFactor: 0.0`, `roughnessFactor: 0.02`, `baseColorFactor` alpha `0.04`.
- **Marked `ASSUMED` (Not Explicitly Quantified in SDK Docs; Tuned for Photometric Realism & Pending In-Sim Visual Check):**
  - **Numeric Light Count Cap:** `Light Tools` states Street Lights are *"fast lights"* expected to be used in multiples, without publishing a fixed hard numeric limit; **40** total `ASOBO_street_light` emitters (shared identically across `LOD0`, `LOD1`, and `LOD2`) is `ASSUMED` well within MSFS 2024 scenery budgets.
  - **Exact Architectural Candela & Emissive `cd/m²` Values:** Real-world architectural targets (`45,000 cd` daytime concourse bay downlights / `6,000 cd` night; `32,000 cd` apron floods; `45–80 cd/m²` emissive scales; `emissiveDayMultiplier: 3.5` on `KPBG_Terminal_Interior_Lit`) are `ASSUMED` estimates for MSFS 2024's HDR exposure curve and should be fine-tuned after the next in-sim capture.
  - **True Linear Kelvin Color:** `ASSUMED` MSFS 2024's `ASOBO_street_light.color` expects standard linear RGB from CIE `XYZ → sRGB` (Asobo's `msfs_lights.py` applies an extra `pow(..., 2.2)` on already-linear XYZ→sRGB values, which shifts `3500 K` to saturated orange `[1.0, 0.29, 0.05]`; we emit true linear CIE RGB).

#### Two-Object MSFS 2024 Smart-Lighting Architecture (Proven in MSFS 2024 `1.9.36`)
Per live simulator verification (`the test rig`), `<Behaviors>` RPN rules do not execute on ordinary `ModelLib` scenery objects, but execute cleanly on scenery `SimObject`s (`category=StaticObject`) under `<Behaviors>` (with **no `Version` attribute**), where hiding a parent node hides both its emissive lens mesh and its child `ASOBO_street_light` emitters:
1. **Terminal ModelLib (`terminal/out/gltf/kpbg_terminal_LOD{0,1,2}.gltf`):** Carries **always-on lighting only** — `11` always-on 24h `360°` omnidirectional interior concourse `ASOBO_street_light` emitters (`LGT_ConcAlways_00..10`), always-on West-column ceiling LED luminaires & subtle indirect hall bounce (`KPBG_Terminal_Interior_Lit` at `420 cd/m²`), and always-on backlit sign cabinets & FIDS (`KPBG_Terminal_Sign_Lit` at `65 cd/m²`). Exterior fixture housings on `KPBG_Terminal_Walls` carry **zero** emissive.
2. **Companion Scenery SimObject (`terminal/out/simobject/kpbg_terminal_lights/`):** Copy into `PackageSources/SimObjects/Landmarks/kpbg_terminal_lights/` (asset group `<Type>SimObject</Type>`, `sim.cfg`, `model/model.cfg`, `model/kpbg_terminal_lights.xml`, `model/kpbg_terminal_lights_LOD0{0,1,2}.{gltf,bin}`, `texture/texture.cfg`) and place `<SimObject containerTitle="kpbg_terminal_lights"/>` at the **exact same origin `(44.6690124° N, -73.4720557° W, 0 m AGL)` and heading (`337.472°` True)** as the terminal ModelLib (note: a new SimObject requires a simulator restart before first draw). Every light inside a ruled group has `day_night_cycle: false` so its RPN `<Visibility>` rule is the sole switch, and all 40 lights exist identically on `LOD00`, `LOD01`, and `LOD02`.

#### Electrician's Terminal Lighting Schedule (`11` ModelLib Always-ON + `40` SimObject Ruled = `51` Real `ASOBO_street_light` Emitters)

| Object / Parent Node | Fixture Group | Real SDK Lights | Emissive Lenses / Surfaces | On-Hours / RPN Rule | SDK Light Type | Color Temp | Intensity (Night / Day) | Cone | Emissive Lens |
|---|---|---:|---:|---|---|---:|---|---:|---|
| **ModelLib** (`kpbg_terminal`) | **Concourse L2 Always-ON Ceiling LEDs** *(West row, all 11 bays `0..10`)* | **11** (`LGT_ConcAlways_00..10`) | 33 recessed linear troffers + 4 even drum pendants + baseline hall bounce (`KPBG_Terminal_Interior_Lit`) | **24/7 Always ON** (`day_night_cycle: false`) | `ASOBO_street_light` | `3600 K` | `4,500 cd` / `35,000 cd` (`daytime_intensity`) | `360°` | **Yes** (`420 cd/m²` fixtures, `14–18 cd/m²` indirect bounce; `emissiveDayMultiplier: 2.0`) |
| **ModelLib** (`kpbg_terminal`) | **Sign Cabinets, Wayfinding, FIDS & Menus** *(`GATE 1–4`, `DEP`/`ARR`, Monument, interior screens)* | **0** *(emissive-only)* | 8 exterior sign cabinets + 4 wayfinding + 7 FIDS + 4 menus + 2 kiosks (`KPBG_Terminal_Sign_Lit`) | **24/7 Always ON** (`emissiveDayMultiplier: 0.35`, night `1.0`) | Emissive only | `4500 K` | — | — | **Yes** (`~65 cd/m²` night / `~23 cd/m²` day) |
| **ModelLib** (`kpbg_terminal`) | **Non-Concourse Windows & Door Vision Lites** | **0** *(emissive-only)* | Wings, 2007 offices, dark glass tug/pers door lites, `LOD2` concourse (`KPBG_Terminal_Glass`) | **Dusk–Dawn** (`ASOBO_material_day_night_switch`) | Emissive only | `3200 K` | — | — | **Yes** (`~65 cd/m²` night / `0` day) |
| **SimObject** `Floods_Apron` | **Airside Twin-Head Apron Floodlights** *(canopy deck `z=9.95 m`)* | **6** (`LGT_ApronFlood_01..06`) | 12 cool-white emissive lens plates | **Not-day OR rain/snow:** `(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 & 0 != or` | `ASOBO_street_light` (`day_night_cycle: false`) | `5500 K` | `32,000 cd` / `32,000 cd` *(ruled)* | `95°` | **Yes** (`~95 cd/m²` cool LED lens) |
| **SimObject** `WallPacks` | **Airside Tug/Pers & Service Yard Wall Packs** | **9** (`6` airside tug + `3` service) | 16 warm-white wall-pack diffuser shells | **Not-day OR rain/snow:** `(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 & 0 != or` | `ASOBO_street_light` (`day_night_cycle: false`) | `3000 K` | `3,200` / `3,000 cd` *(ruled)* | `120°` | **Yes** (`~85 cd/m²` warm lens; all 16 housings glow) |
| **SimObject** `Canopy_Downlights` | **Curbside Canopy Soffits, Porte-Cochere & Monument Uplight** | **10** (`7` canopy + `2` porte + `1` monu) | 16 soffit lenses + 2 porte + 2 monument lenses | **Not-day OR rain/snow:** `(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 & 0 != or` | `ASOBO_street_light` (`day_night_cycle: false`) | `3200–3500 K` | `4,800` / `9,500` / `4,500` / `1,800 cd` *(ruled)* | `95°–135°` | **Yes** (`~85 cd/m²` warm recessed lenses) |
| **SimObject** `Parking_Poles` | **Landside North Curb Pedestrian Globe Lamp Poles** | **4** (`LGT_CurbGlobe_01..04`) | 4 glowing acrylic globe shells | **Not-day:** `(E:TIME OF DAY, Enum) 1 !=` | `ASOBO_street_light` (`day_night_cycle: false`, `flare_enabled`) | `3000 K` | `2,400 cd` / `2,400 cd` *(ruled)* | `360°` | **Yes** (`~75 cd/m²` warm glowing globes) |
| **SimObject** `Interior_Half` | **Concourse L2 Scheduled Alternate Ceiling Rows** *(East row in all 11 bays `0..10` + 4 odd pendants)* | **11** (`LGT_ConcHalf_00..10`) | 33 East-row linear LED bars + 4 odd drum pendant diffusers | **Visible except `02:00–04:00` local:** `(E:LOCAL TIME, Seconds) 7200 < (E:LOCAL TIME, Seconds) 14400 >= or` | `ASOBO_street_light` (`day_night_cycle: false`) | `3600 K` | `9,500 cd` / `55,000 cd` *(ruled)* | `360°` | **Yes** (`420 cd/m²` night / `840 cd/m²` day via `emissiveDayMultiplier: 2.0`; reveals dark recessed troffers when hidden) |
| **Combined Total** | **2 objects (same origin & heading)** | **51 fast lights** (`11` ModelLib + `40` SimObject) | All lenses & signs present on `LOD0`/`LOD1`/`LOD2` | All switchable lights strictly RPN-ruled | `ASOBO_street_light` | `3000–5500 K` | Photometric `cd` | `95°–360°` | Zero daytime glow on unlit exterior housings |

- **design note Texture Memory Delta:** Adding the shared `512 px` FFT low-frequency band-limited detail mottle (`` + `.xml` sidecar) added only **`62.6 KB` (`+0.6%`)** on disk and **`0.17 MB` (`+0.7%`)** in compressed VRAM while breaking repetition across every wall run, roof deck, and rooftop unit via deterministic hash-derived whole-number UV0 offsets.
- **design note Texture Savings:** Removing moving jet bridges saves `2,856` triangles on `LOD0` (`-9.5%`) and frees `0.29 MB` of `.bin` buffer memory; no separate bridge texture sheet was ever needed because the terminal already uses a packed 2-atlas budget.

---

## 2. Rebuild Command (Headless Blender 5.1)

Requires Blender 5.1 and system Python 3.12 (`numpy`, `scipy`, `Pillow`):

```powershell
& "an absolute path Files\Blender Foundation\Blender 5.1\blender.exe" `
    --background --factory-startup `
    --python terminal/terminal.py -- out --export-bridges
```

- Automatically invokes `terminal/texgen.py` to regenerate all 8 PNGs + `.xml`.
- Rebuilds `terminal/out/terminal.blend`, exports `terminal/out/gltf/kpbg_terminal_LOD{0,1,2}.gltf` (+ `.bin`), optionally exports `terminal/out/gltf-bridges/kpbg_jetbridges_optional.gltf` when `--export-bridges` is passed, and renders all **16 `1920×1080` Cycles views** (64 samples, AgX, OpenImageDenoise):
  - **4 Day Sides:** `kpbg-terminal-{north,south,west,east}`
  - **4 Dusk Sides:** `kpbg-terminal-{north,south,west,east}`
  - **Aerial & Roof Plan:** ``, ``
  - **6 Close-ups:** `kpbg-terminal-close-{entrance,jetbridge,wallbase,roofequip,roof-concourse,roof-2007}`
  - **4 Oblique Airside Dusk Glazing Close-ups (`15 m` off south facade, bridges hidden):** `kpbg-terminal-close-glazing-interior-{1..4}` (BEFORE painted one-hall set preserved as `kpbg-terminal-close-glazing-{1..4}`)
- Optional flags: `--quick` (`1280×720`, 28 samples, subset of views), `--no-gltf` (skip glTF export), `--dusk-only`, `--interior-pass`, `--4k-pass` (renders `close-entrance`, `close-roof-2007`, straight-on `sign-{monument,departures,arrivals,gate3}`, `south-day`, `south-dusk`, `close-wallbase`, `close-roof-concourse`, and `close-glazing-interior-{1..4}`).

### 24-Hour Solar Day-Cycle Animation (`terminal/daycycle.py`)

Renders a seamless 24-hour looping animation (`144` frames, `10` min/frame, `18` fps = `8.0 s`, `960×540`, Cycles OptiX 36 spp + OpenImageDenoise, fixed SE-airside 3/4 hero camera showing airside concourse, roofs, jet bridges, apron shadows, and sky) saved to `terminal/out/kpbg-terminal-daycycle.gif` (256-color per-frame adaptive Floyd-Steinberg dithered palette, `< 25 MB`) and `terminal/out/kpbg-terminal-daycycle.mp4` (H.264):

```powershell
& "an absolute path Files\Blender Foundation\Blender 5.1\blender.exe" `
    --background terminal/out/terminal.blend `
    --python terminal/daycycle.py -- --render-all
```

- **Solar Ephemeris (NOAA General Solar Position, December 14, `44.669° N, 73.472° W`, EST / UTC-5):**
  - **Sunrise (`-0.833°`):** `07:23 EST` (`Az 122.61° T`)
  - **Solar Noon:** `11:48 EST` (`El +22.17°`, `Az 179.87° T` due South)
  - **Sunset (`-0.833°`):** `16:15 EST` (`Az 237.55° T`)
  - **Model Orientation (`GATES.md`):** Blender `+Y` (landside curb) faces `337.472°` True (`ShaderNodeTexSky` `sun_rotation = (Az_true + 22.528°) mod 360°`, empirically verified in Blender 5.1).
  - **Twilight & Photocell Curve:** Smooth civil-twilight sky/ambient lift (`+6.5° → -9°`) and gentle auto-exposure (`-0.22 EV` noon → `+0.82 EV` civil twilight → `+0.68 EV` dark-blue night); photocell switches building lights ON from `+0.5° → -4.0°` at dusk (`16:05–16:35 EST`), stays ON all night, and switches OFF from `-1.5° → +3.5°` after dawn (`07:18–07:52 EST`) with zero dark-unlit frames. Frame `143` (`09:50 EST`) leads directly into Frame `0` (`10:00 EST`) with no duplicated boundary frame.

| Frame | Local Time (EST) | Solar Azimuth (° True) | Solar Elevation (°) | Building Lights | Exposure (EV) |
|---:|---|---:|---:|---:|---:|
| `0` | `10:00` | `153.89°` | `+17.79°` | `0%` | `-0.16` |
| `8` | `11:20` | `172.94°` | `+21.86°` | `0%` | `-0.22` |
| `16` | `12:40` | `192.68°` | `+21.16°` | `0%` | `-0.22` |
| `24` | `14:00` | `211.23°` | `+15.82°` | `0%` | `-0.10` |
| `32` | `15:20` | `227.56°` | `+6.79°` | `0%` | `+0.12` |
| `40` | `16:40` | `241.83°` | `-4.81°` | `100%` | `+0.78` |
| `48` | `18:00` | `254.90°` | `-18.01°` | `100%` | `+0.68` |
| `56` | `19:20` | `268.03°` | `-32.04°` | `100%` | `+0.68` |
| `64` | `20:40` | `283.30°` | `-46.15°` | `100%` | `+0.68` |
| `72` | `22:00` | `305.09°` | `-59.13°` | `100%` | `+0.68` |
| `80` | `23:20` | `342.35°` | `-67.73°` | `100%` | `+0.68` |
| `88` | `00:40` | `30.39°` | `-66.01°` | `100%` | `+0.68` |
| `96` | `02:00` | `62.22°` | `-55.61°` | `100%` | `+0.68` |
| `104` | `03:20` | `81.44°` | `-42.11°` | `100%` | `+0.68` |
| `112` | `04:40` | `95.81°` | `-27.94°` | `100%` | `+0.68` |
| `120` | `06:00` | `108.78°` | `-14.08°` | `100%` | `+0.68` |
| `128` | `07:20` | `122.08°` | `-1.26°` | `99%` | `+0.78` |
| `136` | `08:40` | `136.88°` | `+9.71°` | `0%` | `+0.08` |

---

## 3. Documentation Index

- [`GATES.md`](GATES.md) — Native MSFS jetway attachment coordinates (local metres + WGS84 lat/lon), floor heights, facade normal headings, stowed azimuths, and bridge type recommendations for Gates 1–4.
- [`manual/README.md`](manual/README.md) — Hand-made Blender part override workflow (`terminal/manual/*.blend`), complete list of the 14 modular generated object names, LOD1/LOD2 rules, material validation rules, and the `KPBG_Monument_Sign.blend` proof example.

---

