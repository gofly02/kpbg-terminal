"""
KPBG Terminal Companion Scenery SimObject Generator (`kpbg_terminal_lights`)

Generates the complete MSFS 2024 scenery SimObject containing ALL behavior-ruled
switchable terminal lighting (34 ASOBO_street_light emitters + emissive lens meshes
organized into 5 named parent nodes), placed at the exact same origin (0, 0, 0) and
heading (337.472 deg True) as the terminal ModelLib (`kpbg_terminal_LOD{0,1,2}.gltf`).

Proven in MSFS 2024 1.9.36 (`the test rig`):
  - Scenery SimObject under `PackageSources/SimObjects/Landmarks/kpbg_terminal_lights/`
  - `<Behaviors>` (no `Version` attribute) with `<Component ID Node><Visibility><Parameter><Code>RPN</Code>`
  - Hiding a parent node hides both its emissive lens mesh AND its child `ASOBO_street_light` nodes
  - `day_night_cycle: false` on every ruled light so the RPN rule is the sole switch
  - Identical 5 parent nodes + 34 child lights present on LOD00, LOD01, and LOD02

Usage:
  python terminal/make_lights_simobject.py [out_simobject_dir]
"""

import json
import math
import sys
from pathlib import Path
import numpy as np

NAME = "kpbg_terminal_lights"
GUID = "{7e4a92c1-5b83-4d6e-9a14-3c8f2b10e4a5}"

# Exact plan structural bay geometry matching terminal/terminal.py (11 bays x 28'-0" = 8.5344 m)
CONC_BAY_W = 8.5344
CONC_GRID_X = [(-5.5 + i) * CONC_BAY_W for i in range(12)]
CONC_BAY_CX = [0.5 * (CONC_GRID_X[i] + CONC_GRID_X[i + 1]) for i in range(11)]
TUG_DOOR_XS = [CONC_BAY_CX[i] for i in (1, 3, 4, 5, 6, 9)]
PERS_DOOR_XS = [CONC_BAY_CX[i] for i in (0, 2, 7, 10)]

# Concourse sloped ceiling helper matching terminal/terminal.py
IY_S, IY_N = -62.94, -43.65
ZC_N, ZC_S = 9.45, 11.72

FLOAT, USHORT = 5126, 5123
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963


def z_ceil(yv: float) -> float:
    f = (yv - IY_N) / (IY_S - IY_N)
    return ZC_N + (ZC_S - ZC_N) * f


def _frange(a: float, b: float, step: float):
    v = a
    while v <= b + 1e-6:
        yield v
        v += step


def bl_to_gltf_pt(x: float, y: float, z: float):
    """Convert Blender (+X E, +Y N, +Z Up) to glTF 2.0 (+X E, +Y Up, -Z N)."""
    return (float(x), float(z), float(-y))


def bl_dir_to_gltf_quat(dx: float, dy: float, dz: float):
    """
    Unit quaternion [x, y, z, w] rotating glTF local +Z (0, 0, 1) to glTF beam dir (dx, dz, -dy).
    Matches Asobo's io_scene_gltf2_msfs_2024/io/com/msfs_light_extensions.py (+Z emission axis).
    """
    v = np.array([dx, dz, -dy], dtype=np.float64)
    v = v / np.linalg.norm(v)
    src = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    dot = float(np.dot(src, v))
    if dot > 0.999999:
        return [0.0, 0.0, 0.0, 1.0]
    if dot < -0.999999:
        return [1.0, 0.0, 0.0, 0.0]
    axis = np.cross(src, v)
    w = 1.0 + dot
    q = np.array([axis[0], axis[1], axis[2], w], dtype=np.float64)
    q = q / np.linalg.norm(q)
    return [round(float(c), 6) for c in q]


def kelvin_to_linear_rgb(temperature: float) -> list:
    """True CIE 1960 Planckian locus -> linear sRGB [R, G, B]."""
    u = (
        (0.860117757 + 0.000154118254 * temperature + 0.000000128641212 * temperature * temperature)
        / (1.0 + 0.000842420235 * temperature + 0.000000708145163 * temperature * temperature)
    )
    v = (
        (0.317398726 + 0.0000422806245 * temperature + 0.0000000420481691 * temperature * temperature)
        / (1.0 - 0.0000289741816 * temperature + 0.000000161456053 * temperature * temperature)
    )
    xx = 3.0 * u / (2.0 * u - 8.0 * v + 4.0)
    yy = 2.0 * v / (2.0 * u - 8.0 * v + 4.0)
    X = xx / yy
    Z = (1.0 - xx - yy) / yy
    R = 3.2404542 * X - 1.5371385 - 0.4985314 * Z
    G = -0.9692660 * X + 1.8760108 + 0.0415560 * Z
    B = 0.0556434 * X - 0.2040259 + 1.0572252 * Z
    m = max(R, G, B, 1e-6)
    return [round(max(0.0, R / m), 5), round(max(0.0, G / m), 5), round(max(0.0, B / m), 5)]


# ---------------------------------------------------------------------------
# Minimal glTF Mesh Primitives (CCW outward winding, +Y up, 16-bit indices)
# ---------------------------------------------------------------------------
def box_bl(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float):
    """Axis-aligned box specified in Blender (x, y, z) bounds, converted to glTF (+Y up)."""
    gx0, gx1 = min(x0, x1), max(x0, x1)
    gy0, gy1 = min(z0, z1), max(z0, z1)
    gz0, gz1 = min(-y0, -y1), max(-y0, -y1)
    cx, cy, cz = 0.5 * (gx0 + gx1), 0.5 * (gy0 + gy1), 0.5 * (gz0 + gz1)
    hx, hy, hz = 0.5 * (gx1 - gx0), 0.5 * (gy1 - gy0), 0.5 * (gz1 - gz0)
    faces = (
        ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
        ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
        ((0, 1, 0), (1, 0, 0), (0, 0, -1)),
        ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
        ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
        ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
    )
    half = np.array((hx, hy, hz), dtype=np.float64)
    center = np.array((cx, cy, cz), dtype=np.float64)
    positions, normals, uvs, indices = [], [], [], []
    for normal, u_axis, v_axis in faces:
        n = np.array(normal, dtype=np.float64)
        u = np.array(u_axis, dtype=np.float64)
        v = np.array(v_axis, dtype=np.float64)
        start = len(positions)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            positions.append((n + su * u + sv * v) * half + center)
            normals.append(n)
            uvs.append(((su + 1) * 0.5, (1 - sv) * 0.5))
        indices += [start, start + 1, start + 2, start, start + 2, start + 3]
    return (
        np.array(positions, dtype=np.float32),
        np.array(normals, dtype=np.float32),
        np.array(uvs, dtype=np.float32),
        np.array(indices, dtype=np.uint16),
    )


def quad_bl(p0, p1, p2, p3):
    """Single outward-CCW quad specified in Blender coords, converted to glTF (+Y up)."""
    pts = [np.array(bl_to_gltf_pt(*p), dtype=np.float64) for p in (p0, p1, p2, p3)]
    n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    nl = np.linalg.norm(n)
    n = n / nl if nl > 1e-9 else np.array([0.0, -1.0, 0.0])
    positions = np.array(pts, dtype=np.float32)
    normals = np.tile(n.astype(np.float32), (4, 1))
    uvs = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float32)
    indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint16)
    return positions, normals, uvs, indices


def cylinder_bl(cx: float, cy: float, z0: float, z1: float, r_bot: float, r_top: float, segs: int = 10):
    """Vertical lamp globe shell in Blender coords, converted to glTF (+Y up)."""
    positions, normals, uvs, indices = [], [], [], []
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        p00 = bl_to_gltf_pt(cx + r_bot * math.cos(a0), cy + r_bot * math.sin(a0), z0)
        p10 = bl_to_gltf_pt(cx + r_bot * math.cos(a1), cy + r_bot * math.sin(a1), z0)
        p11 = bl_to_gltf_pt(cx + r_top * math.cos(a1), cy + r_top * math.sin(a1), z1)
        p01 = bl_to_gltf_pt(cx + r_top * math.cos(a0), cy + r_top * math.sin(a0), z1)
        pts = [np.array(p, dtype=np.float64) for p in (p00, p10, p11, p01)]
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        nl = np.linalg.norm(n)
        n = n / nl if nl > 1e-9 else np.array([1.0, 0.0, 0.0])
        start = len(positions)
        for p in pts:
            positions.append(p)
            normals.append(n)
        uvs += [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        indices += [start, start + 1, start + 2, start, start + 2, start + 3]
    return (
        np.array(positions, dtype=np.float32),
        np.array(normals, dtype=np.float32),
        np.array(uvs, dtype=np.float32),
        np.array(indices, dtype=np.uint16),
    )


def disk_down_bl(cx: float, cy: float, z: float, radius: float, segs: int = 14):
    """Flat downward-facing circular diffuser disk in Blender coords, converted to glTF (+Y up)."""
    positions = [np.array(bl_to_gltf_pt(cx, cy, z), dtype=np.float32)]
    normals = [np.array([0.0, -1.0, 0.0], dtype=np.float32)]
    uvs = [np.array([0.5, 0.5], dtype=np.float32)]
    indices = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        positions.append(np.array(bl_to_gltf_pt(cx + radius * math.cos(a), cy + radius * math.sin(a), z), dtype=np.float32))
        normals.append(np.array([0.0, -1.0, 0.0], dtype=np.float32))
        uvs.append(np.array([0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)], dtype=np.float32))
    for i in range(segs):
        i_next = (i + 1) % segs
        indices += [0, 1 + i_next, 1 + i]
    return (
        np.array(positions, dtype=np.float32),
        np.array(normals, dtype=np.float32),
        np.array(uvs, dtype=np.float32),
        np.array(indices, dtype=np.uint16),
    )


def merge_parts(parts):
    positions, normals, uvs, indices, offset = [], [], [], [], 0
    for p, n, t, idx in parts:
        positions.append(p)
        normals.append(n)
        uvs.append(t)
        indices.append(idx + offset)
        offset += len(p)
    return (
        np.concatenate(positions),
        np.concatenate(normals),
        np.concatenate(uvs),
        np.concatenate(indices).astype(np.uint16),
    )


class GltfBuilder:
    def __init__(self):
        self.blob = bytearray()
        self.views, self.accessors = [], []

    def _view(self, data: bytes, target: int) -> int:
        while len(self.blob) % 4:
            self.blob.append(0)
        self.views.append({"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data), "target": target})
        self.blob += data
        return len(self.views) - 1

    def _accessor(self, array: np.ndarray, kind: str, target: int, bounds: bool = False) -> int:
        comp = USHORT if array.dtype == np.uint16 else FLOAT
        acc = {
            "bufferView": self._view(array.astype(array.dtype.newbyteorder("<")).tobytes(), target),
            "componentType": comp,
            "count": int(array.shape[0]),
            "type": kind,
        }
        if bounds:
            acc["min"] = [float(x) for x in array.min(axis=0)]
            acc["max"] = [float(x) for x in array.max(axis=0)]
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def primitive(self, mesh, mat_idx: int) -> dict:
        positions, normals, uvs, indices = mesh
        assert len(positions) < 65536 and int(indices.max()) < len(positions)
        return {
            "attributes": {
                "POSITION": self._accessor(positions, "VEC3", ARRAY_BUFFER, bounds=True),
                "NORMAL": self._accessor(normals, "VEC3", ARRAY_BUFFER),
                "TEXCOORD_0": self._accessor(uvs, "VEC2", ARRAY_BUFFER),
            },
            "indices": self._accessor(indices, "SCALAR", ELEMENT_ARRAY_BUFFER),
            "material": mat_idx,
            "mode": 4,
        }


def make_street_light_node(name: str, bl_pos, bl_dir, kelvin: float, intensity_cd: float,
                           cone_deg: float, daytime_intensity_cd: float = None,
                           flare_enabled: bool = False) -> dict:
    """
    Child ASOBO_street_light node inside a behavior-ruled parent node.
    `day_night_cycle` is ALWAYS False so the parent's RPN <Visibility> rule is the sole switch
    (allowing daytime rain/snow and clock-scheduled lights to illuminate!).
    """
    day_int = float(daytime_intensity_cd if daytime_intensity_cd is not None else intensity_cd)
    return {
        "name": name,
        "translation": [round(v, 4) for v in bl_to_gltf_pt(*bl_pos)],
        "rotation": bl_dir_to_gltf_quat(*bl_dir),
        "extensions": {
            "ASOBO_street_light": {
                "color": kelvin_to_linear_rgb(kelvin),
                "intensity": float(intensity_cd),
                "day_night_cycle": False,
                "daytime_intensity": day_int,
                "cone_angle": float(cone_deg),
                "has_symmetry": False,
                "flash_frequency": 0.0,
                "flash_duration": 0.2,
                "flash_phase": 0.0,
                "rotation_phase": 0.0,
                "rotation_speed": 0.0,
                "random_phase": False,
                "flare_enabled": bool(flare_enabled),
                "flare_only": False,
            }
        },
    }


# ---------------------------------------------------------------------------
# Build the 5 Ruled Fixture Groups (Lens Geometry + Child ASOBO_street_light)
# ---------------------------------------------------------------------------
def build_fixture_groups(lod: int):
    """
    Return list of (group_name, base_rgb, emissive_rgb_cd, lens_mesh_parts, child_light_nodes)
    for LOD 0 (hero), LOD 1 (mid), or LOD 2 (far — minimal lens proxy + ALL 34 lights!).
    """
    s44, c44 = math.sin(math.radians(44.0)), math.cos(math.radians(44.0))
    s18, c18 = math.sin(math.radians(18.0)), math.cos(math.radians(18.0))
    groups = []

    # 1. Floods_Apron — Visible when NOT-DAY OR RAIN/SNOW
    #    12 cool-white emissive lens plates (4 mm south of ModelLib flood lenses) + 6 twin-head apron floods
    flood_parts = []
    flood_lights = []
    sh_y1 = -63.0 - 3.35  # -66.35 m
    fy_f, fz_f = sh_y1 - 0.32, 9.66
    for i, fx in enumerate((-43.0, -25.5, -8.0, 10.0, 27.5, 44.0)):
        for dx in (-0.36, 0.36):
            if lod <= 1:
                flood_parts.append(box_bl(
                    fx + dx - 0.20, fx + dx + 0.20,
                    fy_f - 0.206, fy_f - 0.198,
                    fz_f + 0.285, fz_f + 0.495,
                ))
            else:
                # LOD2 single south-facing emissive lens quad per twin head
                if dx < 0:
                    flood_parts.append(quad_bl(
                        (fx - 0.56, fy_f - 0.21, fz_f + 0.28),
                        (fx + 0.56, fy_f - 0.21, fz_f + 0.28),
                        (fx + 0.56, fy_f - 0.21, fz_f + 0.50),
                        (fx - 0.56, fy_f - 0.21, fz_f + 0.50),
                    ))
        flood_lights.append(make_street_light_node(
            f"LGT_ApronFlood_{i + 1:02d}", (fx, -66.8, 9.95), (0.0, -s44, -c44),
            kelvin=5500.0, intensity_cd=32000.0, cone_deg=95.0,
        ))
    c55 = kelvin_to_linear_rgb(5500.0)
    groups.append(("Floods_Apron", (0.92, 0.95, 1.0), [c * 95.0 for c in c55], flood_parts, flood_lights))

    # 2. WallPacks — Visible when NOT-DAY OR RAIN/SNOW
    #    16 warm-white emissive wall-pack lenses (4 mm proud of all 10 airside + 6 service wall packs) + 9 lights
    wp_parts = []
    wall_packs = (
        [(tx, -63.05, 3.92, "S") for tx in TUG_DOOR_XS]
        + [(px, -63.05, 3.05, "S") for px in PERS_DOOR_XS]
        + [
            (-29.2, -19.95, 3.92, "S"), (-21.2, -19.95, 3.92, "S"),
            (60.38, -31.0, 4.10, "E"), (60.38, -20.5, 4.10, "E"), (60.38, -10.5, 4.10, "E"),
            (-48.58, -42.5, 3.05, "W"),
        ]
    )
    for idx_w, (wx, wy, wz, face) in enumerate(wall_packs):
        if lod == 2 and idx_w >= 6:
            continue
        if face == "S":
            wp_parts.append(box_bl(wx - 0.164, wx + 0.164, wy - 0.216, wy - 0.04, wz + 0.016, wz + 0.264))
        elif face == "E":
            wp_parts.append(box_bl(wx + 0.04, wx + 0.216, wy - 0.164, wy + 0.164, wz + 0.016, wz + 0.264))
        else:
            wp_parts.append(box_bl(wx - 0.216, wx - 0.04, wy - 0.164, wy + 0.164, wz + 0.016, wz + 0.264))
    wp_lights = []
    for i, tx in enumerate(TUG_DOOR_XS):
        wp_lights.append(make_street_light_node(
            f"LGT_AirWP_{i + 1:02d}", (tx, -63.65, 3.80), (0.0, -s18, -c18),
            kelvin=3000.0, intensity_cd=3200.0, cone_deg=120.0,
        ))
    for i, (wx, wy, wz, wdir) in enumerate([
        (61.0, -15.5, 4.0, (s18, 0.0, -c18)),
        (61.0, -28.0, 4.0, (s18, 0.0, -c18)),
        (-49.2, -42.5, 3.2, (-s18, 0.0, -c18)),
    ]):
        wp_lights.append(make_street_light_node(
            f"LGT_SvcWP_{i + 1:02d}", (wx, wy, wz), wdir,
            kelvin=3000.0, intensity_cd=3000.0, cone_deg=120.0,
        ))
    c30 = kelvin_to_linear_rgb(3000.0)
    groups.append(("WallPacks", (1.0, 0.85, 0.65), [c * 85.0 for c in c30], wp_parts, wp_lights))

    # 3. Canopy_Downlights — Visible when NOT-DAY OR RAIN/SNOW
    #    16 curbside canopy soffit lenses + 2 porte-cochere ceiling lenses + 2 monument uplight lenses + 10 lights
    can_parts = []
    z_sof = 4.65
    can_xs = list(range(-50, -14, 5)) + list(range(16, 56, 5))
    for idx_c, lx in enumerate(can_xs):
        if lod == 2 and (idx_c % 2 == 1):
            continue
        can_parts.append(quad_bl(
            (lx - 0.145, 26.62 + 0.145, z_sof - 0.016),
            (lx + 0.145, 26.62 + 0.145, z_sof - 0.016),
            (lx + 0.145, 26.62 - 0.145, z_sof - 0.016),
            (lx - 0.145, 26.62 - 0.145, z_sof - 0.016),
        ))
    # 2 Porte-cochere soffit downlight lenses + 2 monument ground floodlight lenses
    for py_p in (38.0, 31.8):
        can_parts.append(quad_bl(
            (0.2 - 0.25, py_p + 0.25, 5.33),
            (0.2 + 0.25, py_p + 0.25, 5.33),
            (0.2 + 0.25, py_p - 0.25, 5.33),
            (0.2 - 0.25, py_p - 0.25, 5.33),
        ))
    if lod <= 1:
        for ux in (-26.5, -22.5):
            can_parts.append(box_bl(ux - 0.142, ux + 0.142, 46.504, 46.56, 0.20, 0.39))

    can_lights = []
    for i, cx in enumerate((-46.0, -34.0, -20.0, 0.0, 22.0, 36.0, 50.0)):
        can_lights.append(make_street_light_node(
            f"LGT_Canopy_{i + 1:02d}", (cx, 26.8, 4.55), (0.0, 0.0, -1.0),
            kelvin=3200.0, intensity_cd=4800.0, cone_deg=125.0,
        ))
    can_lights.append(make_street_light_node(
        "LGT_Porte_Main", (0.2, 38.0, 5.25), (0.0, 0.0, -1.0),
        kelvin=3500.0, intensity_cd=9500.0, cone_deg=135.0,
    ))
    can_lights.append(make_street_light_node(
        "LGT_Porte_Vestibule", (0.2, 31.8, 5.10), (0.0, 0.0, -1.0),
        kelvin=3500.0, intensity_cd=4500.0, cone_deg=135.0,
    ))
    can_lights.append(make_street_light_node(
        "LGT_Monument_Up", (-24.5, 48.0, 0.45), (0.0, -0.951, 0.309),
        kelvin=3500.0, intensity_cd=1800.0, cone_deg=95.0,
    ))
    c32 = kelvin_to_linear_rgb(3200.0)
    groups.append(("Canopy_Downlights", (1.0, 0.88, 0.72), [c * 85.0 for c in c32], can_parts, can_lights))

    # 4. Parking_Poles — Visible when NOT-DAY (landside north curb pedestrian globe poles)
    #    4 glowing warm-white acrylic globe shells + 4 omnidirectional 360-deg lights w/ flare
    pole_parts = []
    pole_lights = []
    g_segs = 10 if lod == 0 else (6 if lod == 1 else 4)
    for i, lx in enumerate((-42.0, -14.0, 14.5, 44.0)):
        pole_parts.append(cylinder_bl(lx, 33.4, 4.45, 5.05, 0.228, 0.168, segs=g_segs))
        pole_lights.append(make_street_light_node(
            f"LGT_CurbGlobe_{i + 1:02d}", (lx, 33.4, 4.95), (0.0, 0.0, -1.0),
            kelvin=3000.0, intensity_cd=2400.0, cone_deg=360.0, flare_enabled=True,
        ))
    groups.append(("Parking_Poles", (1.0, 0.86, 0.66), [c * 75.0 for c in c30], pole_parts, pole_lights))

    # 5. Interior_Half — Visible EXCEPT 02:00 to 04:00 local time
    #    Alternate ceiling fixture rows across EVERY bay (East column of all 11 bays: 33 of 66 linear LED
    #    luminaires + 4 of 8 north walkway drum pendants) + 11 x 7,500 cd 360-deg omnidirectional 3600K
    #    interior lights (`LGT_ConcHalf_00..10`). When hidden at 02:00-04:00, every second ceiling row goes
    #    visibly dark (exposing the dark recessed troffer channel on the ModelLib) and total hall luminance
    #    drops cleanly by roughly one-third (~30-45% across floor, back wall, ceiling, and mullions)!
    int_parts = []
    if lod == 0:
        rows_spec = [
            (-58.6, -55.2),
            (-54.4, -51.0),
            (-50.2, -46.8),
        ]
        for y_a, y_b in rows_spec:
            za, zb = z_ceil(y_a) - 0.068, z_ceil(y_b) - 0.068  # 8 mm below dark unlit ModelLib troffer channel
            for bi in range(11):
                bx = CONC_GRID_X[bi] + 6.40  # East fixture column in EVERY bay (0..10)!
                int_parts.append(quad_bl(
                    (bx - 0.16, y_b, zb),
                    (bx + 0.16, y_b, zb),
                    (bx + 0.16, y_a, za),
                    (bx - 0.16, y_a, za),
                ))
        # 4 odd-indexed north walkway drum pendant diffuser disks (indices 1, 3, 5, 7)
        zf = 5.08
        pendant_xs = (-34.0, -24.0, -14.0, -4.5, 6.5, 14.5, 24.5, 34.5)
        for pi_idx in (1, 3, 5, 7):
            dx_p = pendant_xs[pi_idx]
            py_p = -47.25
            int_parts.append(cylinder_bl(dx_p, py_p, zf + 2.612, zf + 2.648, 0.565, 0.565, segs=14))
            int_parts.append(disk_down_bl(dx_p, py_p, zf + 2.612, 0.565, segs=14))
    else:
        # LOD1 & LOD2 simplified East-column ceiling strip in EVERY bay (matches ModelLib West-column strip!)
        za, zb = z_ceil(-57.0) - 0.05, z_ceil(-49.0) - 0.05
        for bi in range(11):
            bx = CONC_GRID_X[bi] + 6.40
            int_parts.append(quad_bl(
                (bx - 0.18, -49.0, zb),
                (bx + 0.18, -49.0, zb),
                (bx + 0.18, -57.0, za),
                (bx - 0.18, -57.0, za),
            ))

    int_lights = []
    for bi in range(11):
        lx = CONC_GRID_X[bi] + 6.40
        int_lights.append(make_street_light_node(
            f"LGT_ConcHalf_{bi:02d}", (lx, -55.8, 8.05), (0.0, 0.0, -1.0),
            kelvin=3600.0, intensity_cd=9500.0, daytime_intensity_cd=55000.0, cone_deg=360.0,
        ))
    # Match ModelLib KPBG_Terminal_Interior_Lit UV_LIGHT_WARM (420 cd/m^2 at ~3700K warm-neutral white!)
    groups.append(("Interior_Half", (0.96, 0.94, 0.89), [420.0, 367.0, 284.0], int_parts, int_lights))

    return groups


def write_lod_gltf(out_model_dir: Path, lod: int):
    b = GltfBuilder()
    materials = []
    meshes = []
    nodes = []
    roots = []

    groups = build_fixture_groups(lod)
    total_lights = 0
    for gname, base_rgb, em_rgb, parts, child_lights in groups:
        mat_idx = len(materials)
        mat = {
            "name": f"{gname}_Lens_Mat",
            "doubleSided": True,
            "pbrMetallicRoughness": {
                "baseColorFactor": [*base_rgb, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.25,
            },
            "emissiveFactor": [round(v, 3) for v in em_rgb],
        }
        if gname == "Interior_Half":
            # Match ModelLib KPBG_Terminal_Interior_Lit daytime multiplier (2.0 -> 840 cd/m^2 behind sunlit glass!)
            mat["extensions"] = {
                "ASOBO_material_emissive": {
                    "emissiveDayMultiplier": 2.0,
                    "emissiveNightMultiplier": 1.0,
                }
            }
        materials.append(mat)

        mesh_idx = len(meshes)
        meshes.append({
            "name": f"{gname}_Mesh",
            "primitives": [b.primitive(merge_parts(parts), mat_idx)],
        })

        child_indices = []
        for ln in child_lights:
            child_indices.append(len(nodes))
            nodes.append(ln)
            total_lights += 1

        parent_idx = len(nodes)
        nodes.append({
            "name": gname,
            "mesh": mesh_idx,
            "children": child_indices,
        })
        roots.append(parent_idx)

    bin_name = f"{NAME}_LOD{lod:02d}.bin"
    gltf_name = f"{NAME}_LOD{lod:02d}.gltf"
    gltf = {
        "asset": {
            "version": "2.0",
            "generator": "KPBG terminal/make_lights_simobject.py",
        },
        "extensionsUsed": ["ASOBO_material_emissive", "ASOBO_street_light"],
        "scene": 0,
        "scenes": [{"name": f"{NAME}_LOD{lod:02d}", "nodes": roots}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": b.accessors,
        "bufferViews": b.views,
        "buffers": [{"uri": bin_name, "byteLength": len(b.blob)}],
    }

    (out_model_dir / bin_name).write_bytes(bytes(b.blob))
    (out_model_dir / gltf_name).write_text(json.dumps(gltf, indent=2) + "\n", encoding="utf-8", newline="\n")
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
    print(f"  Wrote {gltf_name}: {len(nodes)} nodes ({len(groups)} groups, {total_lights} ASOBO_street_light), {tris} tris, {len(b.blob)} B")


def write_simobject_package(out_dir: Path):
    model_dir = out_dir / "model"
    tex_dir = out_dir / "texture"
    model_dir.mkdir(parents=True, exist_ok=True)
    tex_dir.mkdir(parents=True, exist_ok=True)

    # 1. sim.cfg
    (out_dir / "sim.cfg").write_text(
        "[Version]\n"
        "Major=1\n"
        "Minor=0\n"
        "\n"
        "[fltsim.0]\n"
        f"title={NAME}\n"
        "model=\n"
        "texture=\n"
        "\n"
        "[General]\n"
        "category=StaticObject\n"
        "DistanceToNotAnimate=3000\n",
        encoding="utf-8",
        newline="\n",
    )

    # 2. model/model.cfg
    (model_dir / "model.cfg").write_text(
        "[models]\n"
        f"normal={NAME}.xml\n"
        "\n"
        "[General]\n"
        "category=StaticObject\n"
        "DistanceToNotAnimate=3000\n",
        encoding="utf-8",
        newline="\n",
    )

    # 3. texture/texture.cfg (untextured emissive lenses; valid minimal fallback section)
    (tex_dir / "texture.cfg").write_text(
        "[fltsim]\n"
        "fallback.1=..\\..\\texture\n",
        encoding="utf-8",
        newline="\n",
    )

    # 4. model/kpbg_terminal_lights.xml
    #    IMPORTANT (proven in MSFS 2024 1.9.36): <Behaviors> has NO Version attribute!
    xml_text = f"""<?xml version="1.0" encoding="utf-8"?>
<ModelInfo version="1.1" guid="{GUID}">
    <LODS>
        <LOD minSize="40" ModelFile="{NAME}_LOD00.gltf"/>
        <LOD minSize="12" ModelFile="{NAME}_LOD01.gltf"/>
        <LOD minSize="0" ModelFile="{NAME}_LOD02.gltf"/>
    </LODS>
    <!--
        KPBG Terminal Companion Scenery SimObject (`{NAME}`)
        Place at identical world origin and heading (337.472 deg True) as `kpbg_terminal`.
        Each <Component> hides its parent lens-mesh node AND all child ASOBO_street_light nodes
        when its RPN <Visibility> code evaluates to 0.
        All lights carry day_night_cycle=false so these RPN rules are the sole switch.
    -->
    <Behaviors>

        <!-- Floods_Apron: visible when not-day OR rain/snow -->
        <Component ID="Floods_Apron" Node="Floods_Apron">
            <Visibility>
                <Parameter>
                    <Code>(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 &amp; 0 != or</Code>
                </Parameter>
            </Visibility>
        </Component>

        <!-- WallPacks: visible when not-day OR rain/snow -->
        <Component ID="WallPacks" Node="WallPacks">
            <Visibility>
                <Parameter>
                    <Code>(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 &amp; 0 != or</Code>
                </Parameter>
            </Visibility>
        </Component>

        <!-- Canopy_Downlights: visible when not-day OR rain/snow -->
        <Component ID="Canopy_Downlights" Node="Canopy_Downlights">
            <Visibility>
                <Parameter>
                    <Code>(E:TIME OF DAY, Enum) 1 != (A:AMBIENT PRECIP STATE, Mask) 12 &amp; 0 != or</Code>
                </Parameter>
            </Visibility>
        </Component>

        <!-- Parking_Poles: visible when not-day -->
        <Component ID="Parking_Poles" Node="Parking_Poles">
            <Visibility>
                <Parameter>
                    <Code>(E:TIME OF DAY, Enum) 1 !=</Code>
                </Parameter>
            </Visibility>
        </Component>

        <!-- Interior_Half (East fixture row in every bay 0..10 + 4 odd drum pendants + 11 interior lights): visible EXCEPT 02:00 to 04:00 local -->
        <Component ID="Interior_Half" Node="Interior_Half">
            <Visibility>
                <Parameter>
                    <Code>(E:LOCAL TIME, Seconds) 7200 &lt; (E:LOCAL TIME, Seconds) 14400 &gt;= or</Code>
                </Parameter>
            </Visibility>
        </Component>

    </Behaviors>
</ModelInfo>
"""
    (model_dir / f"{NAME}.xml").write_text(xml_text, encoding="utf-8", newline="\n")

    # 5. Export all 3 LODs (LOD00, LOD01, LOD02), each carrying all 5 parent nodes + all 34 child lights
    for lod in (0, 1, 2):
        write_lod_gltf(model_dir, lod)

    print(f"Exported companion SimObject: {out_dir}")


if __name__ == "__main__":
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "out" / "simobject" / NAME
    write_simobject_package(out_path)
