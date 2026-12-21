"""Release-grade procedural Blender 5.1 generator for the KPBG Passenger Terminal (Round 3).

Author: Repro
Coordinate convention (Blender):
  - Metres, Z up, +X along terminal frontage (West -> East, 67.472 deg True),
    +Y toward North/Landside curb (337.472 deg True), -Y toward South/Airside ramp.
  - Origin (0, 0, 0) at ground level beneath center of terminal (ENU -310.7, +2007.8 from ARP).
  - Plan footprint & rooftop equipment calibrated directly against survey measurements
    and 2014-2015  survey.
glTF 2.0 export:
  - Standard glTF (+Y up, metres, triangles only, external .bin + 2x2048px PBR + 2048px emissive).

Usage:
  "an absolute path Files\\Blender Foundation\\Blender 5.1\\blender.exe" ^
      --background --factory-startup --python terminal/terminal.py -- out
  Optional flags after --:
    --quick   Fast 1280x720 28-sample diagnostic renders for iterative comparison rounds
    --no-gltf Skip glTF LOD export (faster during geometry iteration)
"""
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys

import addon_utils
import bmesh
import bpy
from mathutils import Vector, Quaternion

TERM_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# UV Region Map (exact mapping into 3 x 4096x4096 native PBR sets; LOD2 uses 1K copies!)
# ---------------------------------------------------------------------------
# Set 1 (KPBG_Terminal_Masonry, MAT_MASONRY): 4 horizontal bands x 1024px tall (4096x4096)
UV_STONE      = (0.00, 1.00, 0.002, 0.248)   # Band 0 (4096x1024): Adirondack gray fieldstone ashlar
UV_BRICK      = (0.00, 1.00, 0.252, 0.498)   # Band 1 (4096x1024): 2007 warm red-brown running-bond brick
UV_CMU        = (0.00, 1.00, 0.502, 0.748)   # Band 2 (4096x1024): Dark charcoal split-face CMU block
UV_WOOD_SOFF  = (0.002, 0.498, 0.752, 0.998) # Band 3L (2048x1024): Warm cedar tongue-and-groove wood-slat soffit
UV_ROLLUP     = (0.502, 0.998, 0.752, 0.998) # Band 3R (2048x1024): Corrugated galvanized overhead tug door

# Set 2 (KPBG_Terminal_Walls & KPBG_Terminal_Glass, MAT_WALLS/MAT_GLASS): 4 horizontal bands x 1024px tall (4096x4096)
UV_GREEN_MTL  = (0.00, 1.00, 0.002, 0.248)   # Band 0 (4096x1024): Deep evergreen Kingspan insulated metal panels
UV_SAGE_MTL   = (0.00, 1.00, 0.252, 0.498)   # Band 1 (4096x1024): Pale sage-gray Kingspan insulated metal panels
UV_WHITE_ALU  = (0.002, 0.498, 0.502, 0.748) # Band 2L (2048x1024): White ACM rainscreen cladding & painted aluminum
UV_LOUVER     = (0.502, 0.748, 0.502, 0.748) # Band 2M (1024x1024): Dark anodized drainable mechanical louvers
UV_JB_STEEL   = (0.752, 0.998, 0.502, 0.748) # Band 2R (1024x1024): Corrugated steel jet bridge tunnel skin

# Set 2 Band 3 (V 0.75..1.00, 4096x1024): 6 Painted Glazing Bays (Left 2048) + 4K Signage & Diffusers (Right 2048)
UV_CONC_GATE  = (0.002, 0.081, 0.754, 0.996) # Bay 0 (340x1024): Concourse Gate Zone (LOD2 fallback)
UV_CONC_SEAT  = (0.085, 0.164, 0.754, 0.996) # Bay 1 (340x1024): Concourse Open Seating (LOD2 fallback)
UV_CONC_CENT  = (0.168, 0.247, 0.754, 0.996) # Bay 2 (340x1024): Concourse Central Walkway / Entry Atrium
UV_CONC_CAFE  = (0.251, 0.330, 0.754, 0.996) # Bay 3 (340x1024): Concourse Rendezvous Cafe Zone
UV_OFFICE_SP  = (0.334, 0.413, 0.754, 0.996) # Bay 4 (340x1024): L2 Wing w/ bright warm-white upper + frosted spandrel
UV_OFFICE_DIM = (0.417, 0.496, 0.754, 0.996) # Bay 5 (340x1024): Closed partitioned office (2007 brick flank)
UV_GLASS_SKY  = (0.090, 0.158, 0.870, 0.972) # Clerestory & skylight glow

UV_SIGN_MONU  = (0.5005, 0.8520, 0.8735, 0.9995) # 4K Bilingual monument sign (1440x516 px, exact 2.79:1!)
UV_SIGN_DEP   = (0.5005, 0.8432, 0.8296, 0.8677) # 4K DEPARTURES / DEPARTS (1404x156 px, exact 9.00:1!)
UV_SIGN_ARR   = (0.5005, 0.8432, 0.7856, 0.8237) # 4K ARRIVALS / ARRIVEES (1404x156 px, exact 9.00:1!)
UV_SIGN_WAY   = (0.5005, 0.7475, 0.7524, 0.7817) # 4K Interior concourse wayfinding sign (1012x120 px, exact 8.43:1!)
UV_INT_CEIL   = (0.7510, 0.7754, 0.7529, 0.7812) # 4K Interior acoustic ceiling & back wall (24/7 warm indirect bounce)
UV_INT_CEDAR  = (0.7773, 0.8018, 0.7529, 0.7812) # 4K Interior curved cedar slat bulkhead (24/7 warm uplight bounce)
UV_INT_FLOOR  = (0.8037, 0.8281, 0.7529, 0.7812) # 4K Interior terrazzo/holdroom floor (24/7 soft floor bounce)
UV_DOOR_GLASS = (0.8301, 0.8535, 0.7529, 0.7812) # 4K Dark reflective door vision glass by day / warm lit at night
UV_GATE_1     = (0.8570, 0.9936, 0.9575, 0.9975) # 4K GATE 1 cabinet face (560x164 px, exact 3.41:1!)
UV_GATE_2     = (0.8570, 0.9936, 0.9126, 0.9526) # 4K GATE 2 cabinet face (560x164 px, exact 3.41:1!)
UV_GATE_3     = (0.8570, 0.9936, 0.8677, 0.9077) # 4K GATE 3 cabinet face (560x164 px, exact 3.41:1!)
UV_GATE_4     = (0.8570, 0.9936, 0.8228, 0.8628) # 4K GATE 4 cabinet face (560x164 px, exact 3.41:1!)
UV_LIGHT_COOL = (0.8575, 0.9235, 0.7530, 0.8170) # Cool-white apron floodlight diffuser
UV_LIGHT_WARM = (0.9275, 0.9935, 0.7530, 0.8170) # Warm-white soffit/wall-pack/LED troffer diffuser

# Set 3 (KPBG_Terminal_Roof_Equip, MAT_ROOF): 4 specialized 2048x2048 quadrants (4096x4096)
UV_SHINGLE_S  = (0.002, 0.248, 0.502, 0.998) # Q-TL Left:  Sun-weathered charcoal-slate shingles w/ bundle variation
UV_SHINGLE_N  = (0.252, 0.498, 0.502, 0.998) # Q-TL Right: North-slope shingles w/ moss/lichen & damp streaks
UV_TPO        = (0.502, 0.998, 0.627, 0.998) # Q-TR Upper: Weathered TPO membrane (roll seams, fasteners, blotches)
UV_DARK_EPDM  = (0.502, 0.748, 0.502, 0.623) # Q-TR BL:    Dark weathered EPDM membrane (porte-cochere & carpet)
UV_STANDSEAM  = (0.752, 0.998, 0.502, 0.623) # Q-TR BR:    Standing-seam curved architectural metal roof panels
UV_GALV       = (0.002, 0.248, 0.252, 0.498) # Q-BL1: Galvanized steel / RTU housing / flashing / crickets
UV_COIL       = (0.252, 0.498, 0.252, 0.498) # Q-BL2: RTU coil grille / condenser louvers
UV_COPPER     = (0.002, 0.248, 0.002, 0.248) # Q-BL3: Weathered copper gutters, downspouts & lightning rods
UV_WALKPAD    = (0.252, 0.498, 0.127, 0.248) # Q-BL4 Top: Diamond-tread gray TPO roof walkway pad
UV_RUBBER     = (0.252, 0.498, 0.002, 0.123) # Q-BL4 Bot: Pleated accordion rubber & jet bridge tires
UV_CONCRETE   = (0.502, 0.848, 0.002, 0.498) # Q-BR1: Weathered concrete curb/plinth/terrazzo
UV_YELLOW     = (0.852, 0.998, 0.252, 0.498) # Q-BR2: Safety yellow bollards, gas pipes & PCAir hoses
UV_DARK_STEEL = (0.852, 0.998, 0.002, 0.248) # Q-BR3: Matte dark charcoal steel / parapet cap / ladders / sleepers

MAT_WALLS = 0
MAT_ROOF = 1
MAT_GLASS = 2
MAT_CONC_GLASS = 3
MAT_MASONRY = 4
MAT_INT_LIT = 5
MAT_SIGN_LIT = 6


# ---------------------------------------------------------------------------
# Argument Parsing
# ---------------------------------------------------------------------------
def parse_args():
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    out_dir = "out"
    quick = False
    no_gltf = False
    export_bridges = False
    dusk_only = False
    interior_pass = False
    pass_4k = False
    export_only = False
    monument_proof = False
    gate3_night_proof = False
    for a in args:
        if a == "--quick":
            quick = True
        elif a == "--no-gltf":
            no_gltf = True
        elif a == "--export-bridges":
            export_bridges = True
        elif a == "--dusk-only":
            dusk_only = True
        elif a == "--interior-pass":
            interior_pass = True
        elif a == "--4k-pass":
            pass_4k = True
        elif a == "--export-only":
            export_only = True
        elif a == "--monument-proof":
            monument_proof = True
        elif a == "--gate3-night-proof":
            gate3_night_proof = True
        elif not a.startswith("--"):
            out_dir = a
    if not os.path.isabs(out_dir):
        out_dir = os.path.join(TERM_DIR, out_dir)
    return out_dir, quick, no_gltf, export_bridges, dusk_only, interior_pass, pass_4k, export_only, monument_proof, gate3_night_proof


# ---------------------------------------------------------------------------
# PBR Material Creation (glTF 2.0 compliant ORM + Normal + Emissive)
# ---------------------------------------------------------------------------
def load_image(path: str, colorspace: str = "sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def build_pbr_materials(tex_dir: str):
    m_alb = load_image(os.path.join(tex_dir, "kpbg_masonry_albedo.png"), "sRGB")
    m_nrm = load_image(os.path.join(tex_dir, "kpbg_masonry_normal.png"), "Non-Color")
    m_orm = load_image(os.path.join(tex_dir, "kpbg_masonry_orm.png"), "Non-Color")

    w_alb = load_image(os.path.join(tex_dir, "kpbg_walls_albedo.png"), "sRGB")
    w_nrm = load_image(os.path.join(tex_dir, "kpbg_walls_normal.png"), "Non-Color")
    w_orm = load_image(os.path.join(tex_dir, "kpbg_walls_orm.png"), "Non-Color")
    w_emi = load_image(os.path.join(tex_dir, "kpbg_terminal_emissive.png"), "sRGB")

    r_alb = load_image(os.path.join(tex_dir, "kpbg_roof_albedo.png"), "sRGB")
    r_nrm = load_image(os.path.join(tex_dir, "kpbg_roof_normal.png"), "Non-Color")
    r_orm = load_image(os.path.join(tex_dir, "kpbg_roof_orm.png"), "Non-Color")
    d_mot = load_image(os.path.join(tex_dir, "kpbg_detail_mottle.png"), "Non-Color")

    def make_mat(name: str, alb, nrm, orm, emi=None, normal_str=0.85, coat=0.0, detail_scale: float = 0.0):
        m = bpy.data.materials.new(name=name)
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (880, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (560, 0)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        n_alb = nt.nodes.new("ShaderNodeTexImage")
        n_alb.image = alb
        n_alb.location = (-360, 260)

        n_orm = nt.nodes.new("ShaderNodeTexImage")
        n_orm.image = orm
        n_orm.location = (-360, -20)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-80, -20)
        nt.links.new(n_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.name = "KPBG_Mix_AO"
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = 0.65
        mix_ao.location = (40, 220)
        nt.links.new(n_alb.outputs["Color"], mix_ao.inputs[6])
        nt.links.new(sep.outputs["Red"], mix_ao.inputs[7])

        if detail_scale > 0.0:
            # Exact Cycles equivalent of MSFS ASOBO_material_detail_map:
            # BaseColor * (Detail(UV0 * UVScale) * 2.0), where Detail 0.5 = neutral 1.0x!
            uv_n = nt.nodes.new("ShaderNodeTexCoord")
            uv_n.location = (-740, 560)
            uv_sc = nt.nodes.new("ShaderNodeVectorMath")
            uv_sc.operation = "SCALE"
            uv_sc.inputs["Scale"].default_value = detail_scale
            uv_sc.location = (-540, 560)
            nt.links.new(uv_n.outputs["UV"], uv_sc.inputs[0])

            n_det = nt.nodes.new("ShaderNodeTexImage")
            n_det.name = "KPBG_Detail_Mottle"
            n_det.image = d_mot
            n_det.extension = "REPEAT"
            n_det.location = (-340, 560)
            nt.links.new(uv_sc.outputs["Vector"], n_det.inputs["Vector"])

            det_x2 = nt.nodes.new("ShaderNodeVectorMath")
            det_x2.operation = "SCALE"
            det_x2.inputs["Scale"].default_value = 2.0
            det_x2.location = (-40, 520)
            nt.links.new(n_det.outputs["Color"], det_x2.inputs[0])

            mix_det = nt.nodes.new("ShaderNodeMix")
            mix_det.name = "KPBG_Mix_Detail"
            mix_det.data_type = "RGBA"
            mix_det.blend_type = "MULTIPLY"
            mix_det.inputs["Factor"].default_value = 1.0
            mix_det.location = (280, 260)
            nt.links.new(mix_ao.outputs[2], mix_det.inputs[6])
            nt.links.new(det_x2.outputs["Vector"], mix_det.inputs[7])
            nt.links.new(mix_det.outputs[2], bsdf.inputs["Base Color"])
            m["kpbg_detail_scale"] = detail_scale
        else:
            nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])

        n_nrm = nt.nodes.new("ShaderNodeTexImage")
        n_nrm.image = nrm
        n_nrm.location = (-360, -320)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_str
        nmap.location = (40, -300)
        nt.links.new(n_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

        if emi is not None:
            n_emi = nt.nodes.new("ShaderNodeTexImage")
            n_emi.image = emi
            n_emi.location = (-360, -600)
            nt.links.new(n_emi.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.0

        if coat > 0.0 and "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
            bsdf.inputs["Coat Roughness"].default_value = 0.05

        return m

    # Real tinted, sky-reflective architectural 1" IGU glass for the Level 2 Concourse (design note)!
    # Cycles: Frontfacing (outer pane) uses physical Fresnel mix (IOR=1.52) of tinted Transparent + Glossy;
    # Backfacing (inner IGU pane 25.4mm behind outer) uses subtle 7% secondary reflection (avoids TIR > 41.1 deg!).
    # glTF 2.0 export: temporarily switches to standard BLEND Principled BSDF + ASOBO_material_glass.
    m_cglass = bpy.data.materials.new(name="KPBG_Terminal_Concourse_Glass")
    m_cglass.blend_method = "BLEND" if hasattr(m_cglass, "blend_method") else "HASHED"
    cnt = m_cglass.node_tree
    cnt.nodes.clear()
    c_out = cnt.nodes.new("ShaderNodeOutputMaterial")
    c_out.name = "KPBG_CGlass_Out"
    c_out.location = (960, 0)

    c_trans = cnt.nodes.new("ShaderNodeBsdfTransparent")
    c_trans.inputs["Color"].default_value = (0.46, 0.64, 0.72, 1.0)  # architectural blue-green low-E tint (reads unmistakably as tinted glass!)
    c_trans.location = (-120, 220)

    c_gloss = cnt.nodes.new("ShaderNodeBsdfGlossy")
    c_gloss.inputs["Color"].default_value = (0.90, 0.96, 1.00, 1.0)
    c_gloss.inputs["Roughness"].default_value = 0.016
    c_gloss.location = (-120, 20)

    c_fres = cnt.nodes.new("ShaderNodeFresnel")
    c_fres.inputs["IOR"].default_value = 1.52
    c_fres.location = (-480, 280)

    c_map = cnt.nodes.new("ShaderNodeMapRange")
    c_map.clamp = True
    c_map.inputs["From Min"].default_value = 0.0
    c_map.inputs["From Max"].default_value = 1.0
    c_map.inputs["To Min"].default_value = 0.24   # crisp blue-sky reflection even head-on; interior stays clearly legible!
    c_map.inputs["To Max"].default_value = 0.92   # strong mirror sky reflection at grazing angles!
    c_map.location = (-280, 320)
    cnt.links.new(c_fres.outputs["Fac"], c_map.inputs["Value"])

    c_front_mix = cnt.nodes.new("ShaderNodeMixShader")
    c_front_mix.name = "KPBG_CGlass_Front"
    c_front_mix.location = (160, 180)
    cnt.links.new(c_map.outputs["Result"], c_front_mix.inputs["Fac"])
    cnt.links.new(c_trans.outputs["BSDF"], c_front_mix.inputs[1])
    cnt.links.new(c_gloss.outputs["BSDF"], c_front_mix.inputs[2])

    # Inner IGU face (Backfacing when viewed from outside): crisp faint secondary reflection + clear pass-through (NO TIR!)
    c_in_trans = cnt.nodes.new("ShaderNodeBsdfTransparent")
    c_in_trans.inputs["Color"].default_value = (0.95, 0.98, 0.99, 1.0)
    c_in_trans.location = (-120, -160)
    c_in_mix = cnt.nodes.new("ShaderNodeMixShader")
    c_in_mix.inputs["Fac"].default_value = 0.07
    c_in_mix.location = (160, -100)
    cnt.links.new(c_in_trans.outputs["BSDF"], c_in_mix.inputs[1])
    cnt.links.new(c_gloss.outputs["BSDF"], c_in_mix.inputs[2])

    c_geom = cnt.nodes.new("ShaderNodeNewGeometry")
    c_geom.location = (160, 380)
    c_face_mix = cnt.nodes.new("ShaderNodeMixShader")
    c_face_mix.name = "KPBG_CGlass_Mix"
    c_face_mix.location = (420, 140)
    cnt.links.new(c_geom.outputs["Backfacing"], c_face_mix.inputs["Fac"])
    cnt.links.new(c_front_mix.outputs["Shader"], c_face_mix.inputs[1])
    cnt.links.new(c_in_mix.outputs["Shader"], c_face_mix.inputs[2])

    # Let sunlight/interior shadow rays pass cleanly through both IGU panes without artificial black shadows
    c_lp = cnt.nodes.new("ShaderNodeLightPath")
    c_lp.location = (420, 360)
    c_sh_trans = cnt.nodes.new("ShaderNodeBsdfTransparent")
    c_sh_trans.inputs["Color"].default_value = (0.96, 0.98, 0.99, 1.0)
    c_sh_trans.location = (420, -120)
    c_sh_mix = cnt.nodes.new("ShaderNodeMixShader")
    c_sh_mix.name = "KPBG_CGlass_Final"
    c_sh_mix.location = (700, 140)
    cnt.links.new(c_lp.outputs["Is Shadow Ray"], c_sh_mix.inputs["Fac"])
    cnt.links.new(c_face_mix.outputs["Shader"], c_sh_mix.inputs[1])
    cnt.links.new(c_sh_trans.outputs["BSDF"], c_sh_mix.inputs[2])
    cnt.links.new(c_sh_mix.outputs["Shader"], c_out.inputs["Surface"])

    # Standby Principled BSDF node used ONLY during glTF 2.0 export so MSFS 2024 receives exact SDK Glass:
    # Verified in MSFS 2024 SDK 'Translucent Elements' & 'asobo_material_glass.py':
    #   alphaMode=BLEND, Metallic=0.0, low Roughness (0.02), very low baseColor Alpha (0.04), ASOBO_material_glass_v2!
    c_bsdf = cnt.nodes.new("ShaderNodeBsdfPrincipled")
    c_bsdf.name = "KPBG_CGlass_GLTF"
    c_bsdf.inputs["Base Color"].default_value = (0.14, 0.22, 0.25, 1.0)
    c_bsdf.inputs["Roughness"].default_value = 0.02
    c_bsdf.inputs["Metallic"].default_value = 0.0
    c_bsdf.inputs["Alpha"].default_value = 0.04
    c_bsdf.location = (680, -260)

    # Non-simple irrational-like UVScale ratios per material (design note Sec. 1): 0.371 (Walls), 0.593 (Roof), 0.431 (Masonry)
    m_walls = make_mat("KPBG_Terminal_Walls", w_alb, w_nrm, w_orm, emi=w_emi, normal_str=0.88, detail_scale=0.371)
    m_roof = make_mat("KPBG_Terminal_Roof_Equip", r_alb, r_nrm, r_orm, emi=None, normal_str=0.92, detail_scale=0.593)
    m_glass = make_mat("KPBG_Terminal_Glass", w_alb, w_nrm, w_orm, emi=w_emi, normal_str=0.55, coat=0.0, detail_scale=0.0)
    m_masonry = make_mat("KPBG_Terminal_Masonry", m_alb, m_nrm, m_orm, emi=None, normal_str=0.92, detail_scale=0.431)
    # 24/7 Always-ON glazed interior material (shares Set 2 4K textures -> ZERO extra VRAM; NO day/night switch!)
    m_int_lit = make_mat("KPBG_Terminal_Interior_Lit", w_alb, w_nrm, w_orm, emi=w_emi, normal_str=0.50, detail_scale=0.0)
    # 24/7 Always-ON backlit architectural sign cabinets (GATE 1-4, DEPARTURES/ARRIVALS, monument; ZERO extra VRAM!)
    m_sign_lit = make_mat("KPBG_Terminal_Sign_Lit", w_alb, w_nrm, w_orm, emi=w_emi, normal_str=0.45, detail_scale=0.0)
    return [m_walls, m_roof, m_glass, m_cglass, m_masonry, m_int_lit, m_sign_lit]


def set_emissive_strength(mats, strength: float):
    for m in (mats[MAT_WALLS], mats[MAT_GLASS], mats[MAT_INT_LIT], mats[MAT_SIGN_LIT]):
        for node in m.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                node.inputs["Emission Strength"].default_value = strength


# ---------------------------------------------------------------------------
# BMesh Geometry & UV Helpers
# ---------------------------------------------------------------------------
class MeshBuilder:
    """Builds clean UV-mapped architectural geometry into a single BMesh with 3 material slots."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
        self.uv_off_u = 0.0
        self.uv_off_v = 0.0
        self.locked_faces = set()

    def set_part(self, part_name: str):
        """design note Sec. 1: deterministic hash-derived whole-number UV offset per part.
        Base atlas (REPEAT wrap) samples exact same region; detail mottle (UV0 * UVScale) lands at unique phase!"""
        digest = hashlib.md5(part_name.encode("utf-8")).digest()
        self.uv_off_u = float(digest[0] % 29)
        self.uv_off_v = float(digest[1] % 29)

    def add_quad(self, p0, p1, p2, p3, uv_rect, mat_idx: int, u_span_frac=None, u_off: float = 0.0, rot_uv: int = 0,
                 lock_normal: bool = False):
        """Add a single outward-facing quad (CCW: p0->p1 bottom, p2->p3 top) mapped cleanly to uv_rect."""
        u0, u1, v0, v1 = uv_rect
        if u_span_frac is not None:
            du = (u1 - u0) * min(max(u_span_frac, 0.05), 1.0)
            start = u0 + ((u_off * 0.37) % max(u1 - u0 - du, 1e-4)) if (u1 - u0 - du) > 1e-3 else u0
            u0, u1 = start, start + du
        verts = [self.bm.verts.new(p) for p in (p0, p1, p2, p3)]
        try:
            f = self.bm.faces.new(verts)
        except ValueError:
            return None
        f.material_index = mat_idx
        du_i = self.uv_off_u if mat_idx not in (MAT_GLASS, MAT_CONC_GLASS, MAT_INT_LIT, MAT_SIGN_LIT) else 0.0
        dv_i = self.uv_off_v if mat_idx not in (MAT_GLASS, MAT_CONC_GLASS, MAT_INT_LIT, MAT_SIGN_LIT) else 0.0
        uvs = [(u0 + du_i, v0 + dv_i), (u1 + du_i, v0 + dv_i), (u1 + du_i, v1 + dv_i), (u0 + du_i, v1 + dv_i)]
        if rot_uv:
            r = rot_uv % 4
            uvs = uvs[r:] + uvs[:r]
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv_layer].uv = uv
        if lock_normal:
            self.locked_faces.add(f)
        return f

    def add_tri(self, p0, p1, p2, uv_rect, mat_idx: int):
        u0, u1, v0, v1 = uv_rect
        verts = [self.bm.verts.new(p) for p in (p0, p1, p2)]
        try:
            f = self.bm.faces.new(verts)
        except ValueError:
            return None
        f.material_index = mat_idx
        du_i = self.uv_off_u if mat_idx not in (MAT_GLASS, MAT_CONC_GLASS, MAT_INT_LIT, MAT_SIGN_LIT) else 0.0
        dv_i = self.uv_off_v if mat_idx not in (MAT_GLASS, MAT_CONC_GLASS, MAT_INT_LIT, MAT_SIGN_LIT) else 0.0
        uvs = [(u0 + du_i, v0 + dv_i), (u1 + du_i, v0 + dv_i), (0.5 * (u0 + u1) + du_i, v1 + dv_i)]
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv_layer].uv = uv
        return f

    def add_cladding(self, pts, band, material=MAT_WALLS):
        """Use one metric grid per finish, even on gables and short pieces above windows."""
        direction = Vector(pts[1]) - Vector(pts[0])
        along = (direction.x, direction.y)
        # Brick and sage siding use identical UV bounds on separate atlases.
        if material == MAT_MASONRY:
            # 42 bricks across, 30 courses high. Leave one row at either edge of the atlas.
            rect = (0, 4032 / 4096, 0.25 + 32 / 4096, 0.5 - 32 / 4096)
            self.add_tiled_poly(pts, along, rect, MAT_MASONRY, 42 * 0.2032, 10 * 0.2032, aligned=True)
        elif band == UV_WHITE_ALU:
            self.add_tiled_poly(pts, along, band, MAT_WALLS, 6.0, 3.0, aligned=True)
        else:
            self.add_tiled_poly(pts, along, band, MAT_WALLS, 16.0, 4.0, aligned=True)

    def add_tiled_poly(self, pts, eave_dir, uv_rect, mat_idx: int,
                         tile_u_m: float = 4.48, tile_v_m: float = 8.96, detail: int = 0, aligned=False):
        """Clip a planar surface into atlas tiles using Sutherland-Hodgman clipping.
        Guarantees every roof plane (hip, trapezoid, gable, valley) has courses running 100% horizontally
        along its eave at the exact same 5.5" (0.140m) real exposure (64 courses / 8.96m), zero skew/stretch!"""
        vs = [Vector(p) for p in pts]
        if len(vs) < 3:
            return
        nrm = (vs[1] - vs[0]).cross(vs[2] - vs[0])
        if nrm.length < 1e-6:
            return
        nrm.normalize()
        u_ax = Vector((eave_dir[0], eave_dir[1], 0.0)).normalized()
        v_ax = nrm.cross(u_ax).normalized()
        if v_ax.z < 0.0:
            v_ax = -v_ax
            u_ax = -u_ax

        origin = nrm * vs[0].dot(nrm) if aligned else min(vs, key=lambda p: p.z)
        poly2d = [((p - origin).dot(u_ax), (p - origin).dot(v_ax)) for p in vs]

        def clip_halfplane(poly, axis, val, keep_ge):
            if not poly:
                return []
            out = []
            n_p = len(poly)
            for i in range(n_p):
                a = poly[i]
                b = poly[(i + 1) % n_p]
                va = a[axis] - val if keep_ge else val - a[axis]
                vb = b[axis] - val if keep_ge else val - b[axis]
                if va >= -1e-6:
                    out.append(a)
                    if vb < -1e-6:
                        t = va / max(va - vb, 1e-9)
                        out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
                elif vb >= -1e-6:
                    t = va / min(va - vb, -1e-9)
                    out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            return out

        u0, u1, v0, v1 = uv_rect
        du_i = self.uv_off_u
        dv_i = self.uv_off_v

        if detail >= 2:
            bverts = [self.bm.verts.new(p) for p in vs]
            try:
                f = self.bm.faces.new(bverts)
                f.material_index = mat_idx
                for lp, (su, sv) in zip(f.loops, poly2d):
                    fu = max(0.0, min(1.0, (su % tile_u_m) / tile_u_m))
                    fv = max(0.0, min(1.0, (sv % tile_v_m) / tile_v_m))
                    lp[self.uv_layer].uv = (u0 + fu * (u1 - u0) + du_i, v0 + fv * (v1 - v0) + dv_i)
            except ValueError:
                pass
            return

        su_min = min(p[0] for p in poly2d)
        su_max = max(p[0] for p in poly2d)
        sv_min = min(p[1] for p in poly2d)
        sv_max = max(p[1] for p in poly2d)
        ku0 = int(math.floor(su_min / tile_u_m))
        ku1 = int(math.ceil(su_max / tile_u_m))
        kv0 = int(math.floor(sv_min / tile_v_m))
        kv1 = int(math.ceil(sv_max / tile_v_m))

        for ku in range(ku0, ku1):
            xa, xb = ku * tile_u_m, (ku + 1) * tile_u_m
            px = clip_halfplane(clip_halfplane(poly2d, 0, xa, True), 0, xb, False)
            if len(px) < 3:
                continue
            for kv in range(kv0, kv1):
                ya, yb = kv * tile_v_m, (kv + 1) * tile_v_m
                cell = clip_halfplane(clip_halfplane(px, 1, ya, True), 1, yb, False)
                clean = []
                for c in cell:
                    if not clean or math.hypot(c[0] - clean[-1][0], c[1] - clean[-1][1]) > 1e-4:
                        clean.append(c)
                if len(clean) >= 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) <= 1e-4:
                    clean.pop()
                if len(clean) < 3:
                    continue
                pts3 = [origin + u_ax * c[0] + v_ax * c[1] for c in clean]
                cn = (pts3[1] - pts3[0]).cross(pts3[2] - pts3[0])
                if cn.dot(nrm) < 0.0:
                    pts3.reverse()
                    clean.reverse()
                bverts = [self.bm.verts.new(p3) for p3 in pts3]
                try:
                    f = self.bm.faces.new(bverts)
                except ValueError:
                    continue
                f.material_index = mat_idx
                for lp, (su, sv) in zip(f.loops, clean):
                    fu = max(0.0, min(1.0, (su - xa) / tile_u_m))
                    fv = max(0.0, min(1.0, (sv - ya) / tile_v_m))
                    lp[self.uv_layer].uv = (u0 + fu * (u1 - u0) + du_i, v0 + fv * (v1 - v0) + dv_i)
                self.locked_faces.add(f)

    def add_masonry_side(self, a, b, z0, z1, band, offset=0):
        """Align wall and column courses in metres across the terminal, including narrow returns."""
        # texgen uses 80 x 40 pixels per 16 x 8 inch block. Start on a bed joint
        # and repeat after 50 whole blocks, omitting the partial block at the atlas edge.
        if band == UV_CMU:
            pitch, repeat, base = 0.2032 / 40, 4000, 0.75 - 1000 / 4096
        else:
            # The irregular stone band spans the full height of the entry columns.
            pitch, repeat, base = 5.35 / (4096 * (band[3] - band[2])), 4096, band[2]
        axis = 0 if a[0] != b[0] else 1
        start, end = a[axis], b[axis]
        if start == end:
            return
        def point(t, z):
            return (t, a[1], z) if axis == 0 else (a[0], t, z)

        v0, v1 = base + (z0 + offset) / (4096 * pitch), base + (z1 + offset) / (4096 * pitch)
        period = repeat * pitch
        lo, hi = sorted((start, end))
        for index in range(math.floor(lo / period), math.ceil(hi / period)):
            origin = index * period
            left, right = max(lo, origin), min(hi, origin + period)
            if right - left < 1e-6:
                continue
            if start > end:
                left, right = right, left
            u0, u1 = (left - origin) / (4096 * pitch), (right - origin) / (4096 * pitch)
            self.add_quad(point(left, z0), point(right, z0), point(right, z1), point(left, z1),
                          (u0, u1, v0, v1), MAT_MASONRY, lock_normal=True)

    def add_box(self, x0, x1, y0, y1, z0, z1, uv_side, mat_side, uv_top=None, mat_top=None,
                uv_bot=None, mat_bot=None, tile_m: float = 14.0, skip_bot: bool = True,
                skip_top: bool = False):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        z0, z1 = sorted((z0, z1))
        if uv_top is None:
            uv_top, mat_top = uv_side, mat_side
        if uv_bot is None:
            uv_bot, mat_bot = uv_side, mat_side
        wx = abs(x1 - x0)
        wy = abs(y1 - y0)
        if mat_side == MAT_MASONRY and uv_side in (UV_CMU, UV_STONE) and z0 == 0.0:
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            for a, b in zip(corners, corners[1:] + corners[:1]):
                self.add_masonry_side(a, b, z0, z1, uv_side)
            # Below-grade foundation tolerates terrain mesh changes without shifting courses.
            for a, b in zip(corners, corners[1:] + corners[:1]):
                # Repeat two courses below the datum without sampling the next atlas band.
                self.add_masonry_side(a, b, -.4064, 0, uv_side, offset=.4064)
        elif (uv_side == UV_BRICK and mat_side == MAT_MASONRY) or (
                uv_side in (UV_GREEN_MTL, UV_SAGE_MTL) and mat_side == MAT_WALLS and z1 - z0 > 0.5):
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            for a, b in zip(corners, corners[1:] + corners[:1]):
                self.add_cladding([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], uv_side, mat_side)
        else:
            ux = min(1.0, max(0.08, wx / tile_m))
            uy = min(1.0, max(0.08, wy / tile_m))
            self.add_quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), uv_side, mat_side, ux, x0 * 0.13, lock_normal=True)
            self.add_quad((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), uv_side, mat_side, ux, x1 * 0.17, lock_normal=True)
            self.add_quad((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), uv_side, mat_side, uy, y0 * 0.19, lock_normal=True)
            self.add_quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), uv_side, mat_side, uy, y1 * 0.23, lock_normal=True)
        if not skip_top and uv_top == UV_CONCRETE and max(wx, wy) > 5:
            # Five by seven full paving slabs per repeat, with a 1.5 m joint grid.
            rect = (0.5, 0.5 + 1280 / 4096, 0.5 - 1792 / 4096, 0.5 - 0.0005)
            self.add_tiled_poly([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
                                (1, 0), rect, MAT_ROOF, 7.5, 10.5, aligned=True)
        elif not skip_top:
            self.add_quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), uv_top, mat_top, lock_normal=True)
        if not skip_bot:
            self.add_quad((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), uv_bot, mat_bot, lock_normal=True)

    def add_parapet_roof(self, x0, x1, y0, y1, z_deck, ph=0.55, pw=0.42,
                         uv_outer=UV_WHITE_ALU, mat_outer=MAT_WALLS, uv_roof=UV_TPO,
                         detail: int = 0, rot_uv: int = 0, coping_uv=UV_GALV, skip_sides=()):
        """Flat membrane roof inside a perimeter parapet with real 3D overhanging metal cap flashing, coping joints & drip edge."""
        # Recessed roof membrane deck
        self.add_quad((x0 + pw, y0 + pw, z_deck), (x1 - pw, y0 + pw, z_deck),
                      (x1 - pw, y1 - pw, z_deck), (x0 + pw, y1 - pw, z_deck), uv_roof, MAT_ROOF, rot_uv=rot_uv)
        z_top = z_deck + ph
        # Parapet walls
        if "S" not in skip_sides:
            self.add_box(x0, x1, y0, y0 + pw, z_deck, z_top, uv_outer, mat_outer, coping_uv, MAT_ROOF)
        if "N" not in skip_sides:
            self.add_box(x0, x1, y1 - pw, y1, z_deck, z_top, uv_outer, mat_outer, coping_uv, MAT_ROOF)
        if "W" not in skip_sides:
            self.add_box(x0, x0 + pw, y0 + pw, y1 - pw, z_deck, z_top, uv_outer, mat_outer, coping_uv, MAT_ROOF)
        if "E" not in skip_sides:
            self.add_box(x1 - pw, x1, y0 + pw, y1 - pw, z_deck, z_top, uv_outer, mat_outer, coping_uv, MAT_ROOF)

        if detail <= 1:
            # Real overhanging sheet-metal cap flashing + gravel-stop drip lip!
            ov = 0.08
            ch = 0.09
            if "S" not in skip_sides:
                self.add_box(x0 - ov, x1 + ov, y0 - ov, y0 + pw + ov, z_top, z_top + ch, coping_uv, MAT_ROOF)
            if "N" not in skip_sides:
                self.add_box(x0 - ov, x1 + ov, y1 - pw - ov, y1 + ov, z_top, z_top + ch, coping_uv, MAT_ROOF)
            if "W" not in skip_sides:
                self.add_box(x0 - ov, x0 + pw + ov, y0 + pw, y1 - pw, z_top, z_top + ch, coping_uv, MAT_ROOF)
            if "E" not in skip_sides:
                self.add_box(x1 - pw - ov, x1 + ov, y0 + pw, y1 - pw, z_top, z_top + ch, coping_uv, MAT_ROOF)
        if detail == 0:
            # Crisp dark shadow-line reglet/cant-strip flashing along base of parapet inside roof!
            cs = 0.14
            self.add_box(x0 + pw, x1 - pw, y0 + pw, y0 + pw + cs, z_deck, z_deck + cs, UV_DARK_STEEL, MAT_ROOF)
            self.add_box(x0 + pw, x1 - pw, y1 - pw - cs, y1 - pw, z_deck, z_deck + cs, UV_DARK_STEEL, MAT_ROOF)
            self.add_box(x0 + pw, x0 + pw + cs, y0 + pw, y1 - pw, z_deck, z_deck + cs, UV_DARK_STEEL, MAT_ROOF)
            self.add_box(x1 - pw - cs, x1 - pw, y0 + pw, y1 - pw, z_deck, z_deck + cs, UV_DARK_STEEL, MAT_ROOF)
            # Coping expansion-joint splice plates every ~6 m along perimeter
            for xj in _frange(x0 + 3.0, x1 - 2.0, 6.0):
                if "S" not in skip_sides:
                    self.add_box(xj - 0.06, xj + 0.06, y0 - 0.10, y0 + pw + 0.10, z_top + 0.02, z_top + 0.11, UV_DARK_STEEL, MAT_ROOF)
                if "N" not in skip_sides:
                    self.add_box(xj - 0.06, xj + 0.06, y1 - pw - 0.10, y1 + 0.10, z_top + 0.02, z_top + 0.11, UV_DARK_STEEL, MAT_ROOF)
            for yj in _frange(y0 + 3.0, y1 - 2.0, 6.0):
                if "W" not in skip_sides:
                    self.add_box(x0 - 0.10, x0 + pw + 0.10, yj - 0.06, yj + 0.06, z_top + 0.02, z_top + 0.11, UV_DARK_STEEL, MAT_ROOF)
                if "E" not in skip_sides:
                    self.add_box(x1 - pw - 0.10, x1 + 0.10, yj - 0.06, yj + 0.06, z_top + 0.02, z_top + 0.11, UV_DARK_STEEL, MAT_ROOF)

    def add_diamond_crickets(self, x0, x1, yc, half_w, z_deck, n_diamonds: int, detail: int = 0):
        """Real 3D tapered-insulation diamond drainage crickets with seamless world-planar TPO UV projection
        + recessed circular cast-iron roof drain bowls at every diamond vertex."""
        if detail >= 2:
            return
        span = (x1 - x0) / n_diamonds
        z_hi = z_deck + 0.11  # subtle tapered insulation ridge catching low sun
        z_lo = z_deck + 0.012
        u0, u1, v0, v1 = UV_TPO
        du, dv = u1 - u0, v1 - v0
        du_i, dv_i = self.uv_off_u, self.uv_off_v

        def add_planar_tri(pa, pb, pc):
            verts = [self.bm.verts.new(p) for p in (pa, pb, pc)]
            try:
                f = self.bm.faces.new(verts)
            except ValueError:
                return
            f.material_index = MAT_ROOF
            for lp, p in zip(f.loops, (pa, pb, pc)):
                # World-planar mapping inside [u0,u1]x[v0,v1] so TPO seams stay perfectly aligned!
                fu = (p[0] - x0) / max(x1 - x0, 1.0)
                fv = (p[1] - (yc - half_w)) / max(2.0 * half_w, 1.0)
                lp[self.uv_layer].uv = (u0 + fu * du + du_i, v0 + fv * dv + dv_i)

        for i in range(n_diamonds):
            xa = x0 + i * span
            xb = xa + span
            xm = 0.5 * (xa + xb)
            p_c = (xm, yc, z_hi)
            p_n = (xm, yc + half_w, z_lo)
            p_s = (xm, yc - half_w, z_lo)
            p_w = (xa, yc, z_lo)
            p_e = (xb, yc, z_lo)
            add_planar_tri(p_w, p_s, p_c)
            add_planar_tri(p_s, p_e, p_c)
            add_planar_tri(p_e, p_n, p_c)
            add_planar_tri(p_n, p_w, p_c)
            if detail == 0:
                # Subtle soft gray drainage valley fold crease (0.09m wide, soft concrete tone — never harsh black!)
                for a, b in [(p_w, p_n), (p_n, p_e), (p_e, p_s), (p_s, p_w)]:
                    self._add_flat_strip(a, b, 0.09, 0.010, UV_CONCRETE, MAT_ROOF)
        for i in range(n_diamonds + 1):
            xd = x0 + i * span
            if detail == 0:
                self.add_cylinder((xd, yc, z_deck), (xd, yc, z_deck + 0.04), 0.34, 0.34, 8, UV_DARK_EPDM, MAT_ROOF)
                self.add_cylinder((xd, yc, z_deck + 0.04), (xd, yc, z_deck + 0.11), 0.16, 0.10, 8, UV_DARK_STEEL, MAT_ROOF)

    def _add_flat_strip(self, p0, p1, width: float, z_lift: float, uv, mat_idx: int):
        v0 = Vector((p0[0], p0[1], p0[2] + z_lift))
        v1 = Vector((p1[0], p1[1], p1[2] + z_lift))
        dv = v1 - v0
        L = dv.length
        if L < 0.05:
            return
        u = Vector((dv.x, dv.y, 0.0)).normalized()
        r = Vector((u.y, -u.x, 0.0)) * (width * 0.5)
        self.add_quad(v0 - r, v1 - r, v1 + r, v0 + r, uv, mat_idx)

    def add_walkway_pad(self, pts, z_deck: float, width: float = 0.90, detail: int = 0):
        """Continuous diamond-tread dark rubber roof walkway pad segments resting on roof membrane."""
        if detail >= 2:
            return
        for i in range(len(pts) - 1):
            p0 = Vector((pts[i][0], pts[i][1], 0.0))
            p1 = Vector((pts[i + 1][0], pts[i + 1][1], 0.0))
            _add_oriented_box(self, p0, p1, width, z_deck + 0.01, z_deck + 0.055, UV_WALKPAD, MAT_ROOF, UV_WALKPAD, MAT_ROOF)

    def add_scupper_downpipe(self, x, y, z_roof, z_ground, out_dir, detail: int = 0):
        """Through-wall roof scupper opening, galvanized collector leader head, downpipe & splash elbow."""
        if detail >= 1:
            return
        dx, dy = out_dir
        # Dark scupper throat cutout flush with parapet outer wall
        self.add_box(x - 0.18, x + 0.18, y - 0.18, y + 0.18, z_roof + 0.04, z_roof + 0.30, UV_DARK_STEEL, MAT_ROOF)
        # Galvanized collector box (leader head) protruding outside wall
        lx, ly = x + dx * 0.24, y + dy * 0.24
        self.add_box(lx - 0.22, lx + 0.22, ly - 0.22, ly + 0.22, z_roof - 0.28, z_roof + 0.26, UV_GALV, MAT_ROOF)
        # Vertical galvanized rain downpipe + bottom kick-out elbow
        px, py = x + dx * 0.20, y + dy * 0.20
        self.add_cylinder((px, py, z_ground + 0.22), (px, py, z_roof - 0.26), 0.075, 0.075, 6, UV_GALV, MAT_ROOF)
        self.add_cylinder((px, py, z_ground + 0.22), (px + dx * 0.45, py + dy * 0.45, z_ground + 0.06), 0.075, 0.075, 6, UV_GALV, MAT_ROOF)

    def add_roof_ladder(self, x, y, z_bot, z_top, out_dir, detail: int = 0):
        """Steel caged/rail roof access ladder bridging elevation steps between roofs."""
        if detail >= 1:
            return
        dx, dy = out_dir
        rx, ry = -dy, dx  # side vector along wall
        # Twin vertical steel side rails extending +1.05m above top parapet as safety grab rails!
        for s in (-0.24, 0.24):
            px = x + dx * 0.24 + rx * s
            py = y + dy * 0.24 + ry * s
            self.add_cylinder((px, py, z_bot), (px, py, z_top + 1.05), 0.032, 0.032, 5, UV_DARK_STEEL, MAT_ROOF)
            # Return goose-neck grab rail over parapet
            self.add_cylinder((px, py, z_top + 1.05), (px - dx * 0.55, py - dy * 0.55, z_top + 1.05), 0.030, 0.030, 5, UV_DARK_STEEL, MAT_ROOF)
            self.add_cylinder((px - dx * 0.55, py - dy * 0.55, z_top + 1.05), (px - dx * 0.55, py - dy * 0.55, z_top), 0.030, 0.030, 5, UV_DARK_STEEL, MAT_ROOF)
        # Rungs every 0.35 m
        for zr in _frange(z_bot + 0.30, z_top + 0.10, 0.35):
            a = (x + dx * 0.24 - rx * 0.24, y + dy * 0.24 - ry * 0.24, zr)
            b = (x + dx * 0.24 + rx * 0.24, y + dy * 0.24 + ry * 0.24, zr)
            self.add_cylinder(a, b, 0.018, 0.018, 4, UV_DARK_STEEL, MAT_ROOF)

    def add_pipe_run(self, pts, z_deck: float, radius: float, uv, mat_idx: int, z_clear: float = 0.28, detail: int = 0):
        """Rooftop pipe run (yellow natural gas line or galvanized condensate/conduit) mounted on dark rubber sleepers."""
        if detail >= 1:
            return
        zp = z_deck + z_clear
        for i in range(len(pts) - 1):
            a = Vector((pts[i][0], pts[i][1], zp))
            b = Vector((pts[i + 1][0], pts[i + 1][1], zp))
            self.add_cylinder(a, b, radius, radius, 6, uv, mat_idx)
            L = (b - a).length
            n_sl = max(1, int(L / 2.6))
            for k in range(n_sl + 1):
                p = a.lerp(b, k / max(n_sl, 1))
                self.add_box(p.x - 0.14, p.x + 0.14, p.y - 0.14, p.y + 0.14, z_deck, zp - radius * 0.5, UV_DARK_STEEL, MAT_ROOF)

    def add_cylinder(self, p0, p1, r0: float, r1: float, segs: int, uv_rect, mat_idx: int, cap_ends=True):
        v0 = Vector(p0)
        v1 = Vector(p1)
        axis = v1 - v0
        L = axis.length
        if L < 1e-4:
            return
        z_dir = axis / L
        ref = Vector((0, 0, 1)) if abs(z_dir.z) < 0.92 else Vector((1, 0, 0))
        x_dir = ref.cross(z_dir).normalized()
        y_dir = z_dir.cross(x_dir).normalized()
        ring0, ring1 = [], []
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            ca, sa = math.cos(ang), math.sin(ang)
            d = x_dir * ca + y_dir * sa
            ring0.append(v0 + d * r0)
            ring1.append(v1 + d * r1)
        u0, u1, vv0, vv1 = uv_rect
        for i in range(segs):
            j = (i + 1) % segs
            su0 = u0 + (u1 - u0) * (i / segs)
            su1 = u0 + (u1 - u0) * ((i + 1) / segs)
            self.add_quad(ring0[i], ring0[j], ring1[j], ring1[i], (su0, su1, vv0, vv1), mat_idx)
        if cap_ends and segs >= 3:
            for ring, flip in [(ring0, True), (ring1, False)]:
                verts = [self.bm.verts.new(p) for p in (list(reversed(ring)) if flip else ring)]
                try:
                    f = self.bm.faces.new(verts)
                    f.material_index = mat_idx
                    for lp in f.loops:
                        lp[self.uv_layer].uv = (0.5 * (u0 + u1), 0.5 * (vv0 + vv1))
                except ValueError:
                    pass

    def add_curtain_wall(self, p_start, p_end, z0: float, z1: float, n_cols: int, n_rows: int,
                         glass_uv, mullion_w: float = None, mullion_d: float = None,
                         frame_uv=UV_WHITE_ALU, frame_mat=MAT_WALLS, detail: int = 0, add_sill: bool = False,
                         glass_mat: int = MAT_GLASS, system: str = "curtain_wall", wall_reveal: float = 0.0):
        """Architectural glazing builder implementing design note exact depths & IGU set-backs:
        - curtain_wall: 1" (25.4mm) IGU set 2" (50.8mm) back from mullion face + 6" (152.4mm) mullion behind = 9" (228.6mm) total.
        - punched:      4.5" (114.3mm) frame recessed by wall_reveal (4" masonry / 3" metal panel), 1" IGU set 1" back from frame face.
        - storefront:   2" x 4.5" (50.8 x 114.3mm) frame with 1" IGU centred (1.75" front reveal + 1.75" back).
        LOD0: full 3D depth + double-face 1" IGU on transparent glass; LOD1: single setback reveal; LOD2: flat glazing only."""
        v0 = Vector((p_start[0], p_start[1], 0.0))
        v1 = Vector((p_end[0], p_end[1], 0.0))
        dv = v1 - v0
        L = dv.length
        if L < 0.2:
            return
        t = dv / L
        n = Vector((t.y, -t.x, 0.0))

        # Exact system geometry along outward normal n (s = 0 is the passed exterior plane!)
        igu_t = 0.0254  # 1 in IGU thickness
        if system == "curtain_wall":
            mw = mullion_w if mullion_w is not None else 0.068   # ~2.7 in sightline
            s_front = 0.0
            s_g_out = -0.0508                 # 2 in exterior mullion reveal shadow line
            s_g_in = s_g_out - igu_t          # 1 in IGU thickness (-76.2 mm)
            s_back = s_g_in - 0.1524          # 6 in mullion extending behind glass (-228.6 mm = 9 in total!)
        elif system == "punched":
            mw = mullion_w if mullion_w is not None else 0.060   # 2.35 in window frame sightline
            s_front = -wall_reveal            # frame recessed into wall opening by real wall reveal (4" brick / 3" panel)
            s_g_out = s_front - 0.0254        # 1 in back from frame face
            s_g_in = s_g_out - igu_t          # 1 in IGU thickness
            s_back = s_front - 0.1143         # 4.5 in frame depth
        elif system == "storefront":
            mw = mullion_w if mullion_w is not None else 0.0508  # exact 2 in storefront sightline
            s_front = -wall_reveal
            s_g_out = s_front - 0.04445       # 1.75 in front reveal (1" IGU centred in 4.5" frame!)
            s_g_in = s_g_out - igu_t          # 1 in IGU thickness
            s_back = s_front - 0.1143         # exact 4.5 in storefront depth
        else:
            raise ValueError(f"Unknown glazing system: {system}")

        if detail >= 2:
            # LOD2: flat painted glazing only (no 3D mullions)
            g0 = (v0.x, v0.y, z0)
            g1 = (v1.x, v1.y, z0)
            g2 = (v1.x, v1.y, z1)
            g3 = (v0.x, v0.y, z1)
            self.add_quad(g0, g1, g2, g3, glass_uv, glass_mat)
            return

        # Outer IGU face (normal +n outward) at exact setback s_g_out
        rec_out = n * s_g_out
        g0 = (v0.x + rec_out.x, v0.y + rec_out.y, z0)
        g1 = (v1.x + rec_out.x, v1.y + rec_out.y, z0)
        g2 = (v1.x + rec_out.x, v1.y + rec_out.y, z1)
        g3 = (v0.x + rec_out.x, v0.y + rec_out.y, z1)
        self.add_quad(g0, g1, g2, g3, glass_uv, glass_mat, lock_normal=(glass_mat == MAT_CONC_GLASS))

        # Inner IGU face (normal -n inward, 1 in / 25.4 mm behind outer face) on LOD0 transparent glass!
        if detail == 0 and glass_mat == MAT_CONC_GLASS:
            rec_in = n * s_g_in
            gi0 = (v1.x + rec_in.x, v1.y + rec_in.y, z0)
            gi1 = (v0.x + rec_in.x, v0.y + rec_in.y, z0)
            gi2 = (v0.x + rec_in.x, v0.y + rec_in.y, z1)
            gi3 = (v1.x + rec_in.x, v1.y + rec_in.y, z1)
            self.add_quad(gi0, gi1, gi2, gi3, glass_uv, glass_mat, lock_normal=True)

        # LOD1: single exterior setback reveal only (no interior 6" tail); LOD0: full 9" / 4.5" depth!
        m_back = s_back if detail == 0 else (s_g_out - 0.01)

        hw = mw * 0.5
        col_step = 1 if detail <= 1 else max(1, n_cols // 2)
        for ci in range(0, n_cols + 1, col_step):
            frac = ci / n_cols
            cx = v0 + t * (frac * L)
            is_edge = (ci == 0 or ci == n_cols)
            w_m = hw * (1.20 if is_edge else 1.0)
            self._add_extruded_bar_range(cx - t * w_m, cx + t * w_m, z0, z1, n, s_front, m_back, frame_uv, frame_mat)
            if detail == 0:
                # Crisp stepped exterior aluminum pressure-plate mullion cap (catches raking specular highlights!)
                self._add_extruded_bar_range(cx - t * (w_m * 0.72), cx + t * (w_m * 0.72), z0, z1, n, s_front + 0.014, s_front - 0.002, frame_uv, frame_mat)
        if n_cols % col_step != 0:
            self._add_extruded_bar_range(v1 - t * hw * 1.2, v1 + t * hw * 1.2, z0, z1, n, s_front, m_back, frame_uv, frame_mat)

        row_step = 1 if detail == 0 else n_rows
        for ri in range(0, n_rows + 1, row_step):
            zr = z0 + (z1 - z0) * (ri / n_rows)
            self._add_extruded_bar_range(v0, v1, zr - hw, zr + hw, n, s_front, m_back, frame_uv, frame_mat)
            if detail == 0:
                self._add_extruded_bar_range(v0, v1, zr - hw * 0.72, zr + hw * 0.72, n, s_front + 0.012, s_front - 0.002, frame_uv, frame_mat)
        if n_rows % row_step != 0:
            self._add_extruded_bar_range(v0, v1, z1 - hw, z1 + hw, n, s_front, m_back, frame_uv, frame_mat)
        if detail == 0 and system in ("curtain_wall", "storefront"):
            # Continuous exterior sloped aluminum sill drip flashing beneath curtain wall & storefront!
            self._add_extruded_bar_range(v0 - t * 0.02, v1 + t * 0.02, z0 - 0.048, z0 - hw * 0.5, n, s_front + 0.036, s_front - 0.06, UV_GALV, MAT_ROOF)
        if add_sill and detail == 0:
            # Cast-stone projecting exterior sill beneath punched window opening (proud 65mm past wall face!)
            self._add_extruded_bar_range(v0 - t * 0.08, v1 + t * 0.08, z0 - 0.11, z0 + 0.01, n, 0.065, s_front - 0.04, UV_CONCRETE, MAT_ROOF)

    def _add_extruded_bar_range(self, a: Vector, b: Vector, z0: float, z1: float, n: Vector,
                                s_front: float, s_back: float, uv, mat_idx):
        """Closed 6-face watertight mullion/transom bar spanning [s_back .. s_front] along outward normal n."""
        f_off = n * s_front
        b_off = n * s_back
        p0f = (a.x + f_off.x, a.y + f_off.y, z0)
        p1f = (b.x + f_off.x, b.y + f_off.y, z0)
        p2f = (b.x + f_off.x, b.y + f_off.y, z1)
        p3f = (a.x + f_off.x, a.y + f_off.y, z1)
        p0b = (a.x + b_off.x, a.y + b_off.y, z0)
        p1b = (b.x + b_off.x, b.y + b_off.y, z0)
        p2b = (b.x + b_off.x, b.y + b_off.y, z1)
        p3b = (a.x + b_off.x, a.y + b_off.y, z1)
        self.add_quad(p0f, p1f, p2f, p3f, uv, mat_idx, lock_normal=True)  # exterior face (+n)
        self.add_quad(p1b, p0b, p3b, p2b, uv, mat_idx, lock_normal=True)  # interior face (-n)
        self.add_quad(p0b, p0f, p3f, p3b, uv, mat_idx, lock_normal=True)  # left reveal/tail side
        self.add_quad(p1f, p1b, p2b, p2f, uv, mat_idx, lock_normal=True)  # right reveal/tail side
        self.add_quad(p3f, p2f, p2b, p3b, uv, mat_idx, lock_normal=True)  # top face
        self.add_quad(p0b, p1b, p1f, p0f, uv, mat_idx, lock_normal=True)  # bottom face

    def _add_extruded_bar(self, a: Vector, b: Vector, z0: float, z1: float, n: Vector, depth: float, uv, mat_idx):
        self._add_extruded_bar_range(a, b, z0, z1, n, depth * 0.35, -depth * 0.65, uv, mat_idx)

    def add_personnel_door(self, center, tangent, detail):
        """ASSUMED single leaf, 0.95 m wide by 2.13 m high. Tangent is a unit wall direction."""
        mid = Vector(center)
        offset = Vector(tangent) * (0.95 / 2)
        self.add_recessed_door(mid - offset, mid + offset, 0.0, 2.13, UV_DARK_STEEL,
                               MAT_ROOF, depth=0.11, detail=detail, vision_lite=True)

    def add_recessed_door(self, p_start, p_end, z0: float, z1: float, door_uv, mat_door: int,
                          frame_uv=UV_DARK_STEEL, mat_frame=MAT_ROOF, depth: float = 0.30,
                          detail: int = 0, vision_lite: bool = False):
        """Architectural roll-up baggage door, personnel door (with optional glowing vision lite), or louver inside a deep 3D frame."""
        v0 = Vector((p_start[0], p_start[1], 0.0))
        v1 = Vector((p_end[0], p_end[1], 0.0))
        dv = v1 - v0
        L = dv.length
        t = dv / L
        n = Vector((t.y, -t.x, 0.0))
        proud = n * 0.05
        self.add_quad(
            (v0.x + proud.x, v0.y + proud.y, z0), (v1.x + proud.x, v1.y + proud.y, z0),
            (v1.x + proud.x, v1.y + proud.y, z1), (v0.x + proud.x, v0.y + proud.y, z1),
            door_uv, mat_door, lock_normal=True,
        )
        if detail <= 1:
            fw = 0.075 if vision_lite else 0.20
            inset = 0.0 if vision_lite else 0.05
            hd = depth + 0.12
            self._add_extruded_bar(v0 - t * fw, v0 + t * inset, z0, z1 + fw, n, hd, frame_uv, mat_frame)
            self._add_extruded_bar(v1 - t * inset, v1 + t * fw, z0, z1 + fw, n, hd, frame_uv, mat_frame)
            self._add_extruded_bar(v0 - t * fw, v1 + t * fw, z1, z1 + fw, n, hd + (0.025 if vision_lite else 0.14), frame_uv, mat_frame)
            if detail == 0:
                # Glazed vision lite window in personnel doors OR upper window strip in tug doors w/ 3D glazing stop frame!
                if vision_lite:
                    mid = v0.lerp(v1, 0.5)
                    hw_v = min(0.28, L * 0.22)
                    va_b = mid - t * hw_v
                    vb_b = mid + t * hw_v
                    # 3D perimeter glazing stop trim (0.05..0.095m proud of door face) + recessed glass pane at 0.072m!
                    fw_v = 0.032
                    self._add_extruded_bar_range(va_b - t * fw_v, va_b, z0 + 1.22, z0 + 1.90, n, 0.095, 0.045, UV_DARK_STEEL, MAT_ROOF)
                    self._add_extruded_bar_range(vb_b, vb_b + t * fw_v, z0 + 1.22, z0 + 1.90, n, 0.095, 0.045, UV_DARK_STEEL, MAT_ROOF)
                    self._add_extruded_bar_range(va_b - t * fw_v, vb_b + t * fw_v, z0 + 1.22, z0 + 1.255, n, 0.095, 0.045, UV_DARK_STEEL, MAT_ROOF)
                    self._add_extruded_bar_range(va_b - t * fw_v, vb_b + t * fw_v, z0 + 1.865, z0 + 1.90, n, 0.095, 0.045, UV_DARK_STEEL, MAT_ROOF)
                    p_g = n * 0.072
                    va, vb = va_b + p_g, vb_b + p_g
                    self.add_quad((va.x, va.y, z0 + 1.25), (vb.x, vb.y, z0 + 1.25),
                                  (vb.x, vb.y, z0 + 1.87), (va.x, va.y, z0 + 1.87), UV_DOOR_GLASS, MAT_GLASS)
                    # Real 3D door hardware: stainless pull handle + standoff posts, overhead hydraulic closer & kickplate!
                    ph = v0.lerp(v1, 0.84)
                    self._add_extruded_bar_range(ph - t * 0.018, ph + t * 0.018, z0 + 0.90, z0 + 1.24, n, 0.135, 0.105, UV_GALV, MAT_ROOF)
                    self._add_extruded_bar_range(ph - t * 0.018, ph + t * 0.018, z0 + 0.90, z0 + 0.94, n, 0.110, 0.048, UV_GALV, MAT_ROOF)
                    self._add_extruded_bar_range(ph - t * 0.018, ph + t * 0.018, z0 + 1.20, z0 + 1.24, n, 0.110, 0.048, UV_GALV, MAT_ROOF)
                    # Overhead hydraulic closer box & bottom brushed-aluminum kickplate
                    self._add_extruded_bar_range(v0.lerp(v1, 0.14), v0.lerp(v1, 0.36), z1 - 0.14, z1 - 0.04, n, 0.125, 0.048, UV_GALV, MAT_ROOF)
                    self._add_extruded_bar_range(v0 + t * 0.04, v1 - t * 0.04, z0 + 0.04, z0 + 0.28, n, 0.068, 0.048, UV_GALV, MAT_ROOF)
                elif door_uv == UV_ROLLUP and L > 3.0:
                    # 4 framed upper vision lites across industrial overhead tug door w/ real 3D rubber/steel gasket frames!
                    p_g = n * 0.072
                    fw_v = 0.028
                    for k in range(4):
                        f0 = 0.12 + k * 0.20
                        f1 = f0 + 0.14
                        va_b = v0.lerp(v1, f0)
                        vb_b = v0.lerp(v1, f1)
                        self._add_extruded_bar_range(va_b - t * fw_v, va_b, z1 - 0.90, z1 - 0.46, n, 0.092, 0.045, UV_DARK_STEEL, MAT_ROOF)
                        self._add_extruded_bar_range(vb_b, vb_b + t * fw_v, z1 - 0.90, z1 - 0.46, n, 0.092, 0.045, UV_DARK_STEEL, MAT_ROOF)
                        self._add_extruded_bar_range(va_b - t * fw_v, vb_b + t * fw_v, z1 - 0.90, z1 - 0.87, n, 0.092, 0.045, UV_DARK_STEEL, MAT_ROOF)
                        self._add_extruded_bar_range(va_b - t * fw_v, vb_b + t * fw_v, z1 - 0.49, z1 - 0.46, n, 0.092, 0.045, UV_DARK_STEEL, MAT_ROOF)
                        va, vb = va_b + p_g, vb_b + p_g
                        self.add_quad((va.x, va.y, z1 - 0.88), (vb.x, vb.y, z1 - 0.88),
                                      (vb.x, vb.y, z1 - 0.48), (va.x, va.y, z1 - 0.48), UV_DOOR_GLASS, MAT_GLASS)
                    # Upper weatherseal hood. Round guards are built with the site fixtures.
                    self._add_extruded_bar_range(v0 - t * 0.12, v1 + t * 0.12, z1 - 0.04, z1 + 0.08, n, 0.28, 0.04, UV_GALV, MAT_ROOF)

    def add_sign_cabinet(self, p_left, p_right, z0: float, z1: float, face_uv, depth: float = 0.14,
                         bezel_w: float = 0.048, recess: float = 0.028, bracket_len: float = 0.18,
                         n_brackets: int = 2, top_hang_z: float = None, detail: int = 0,
                         frame_uv=UV_DARK_STEEL, frame_mat=MAT_ROOF, face_mat=MAT_WALLS):
        """Real 3D internally-illuminated architectural sign cabinet (4-6 in deep) w/ returned perimeter frame bezel,
        recessed acrylic face, and visible mounting brackets/hangers off the fascia or soffit (ZERO flat cards at LOD0!)."""
        v0 = Vector((p_left[0], p_left[1], 0.0))
        v1 = Vector((p_right[0], p_right[1], 0.0))
        dv = v1 - v0
        L = dv.length
        if L < 0.2:
            return
        t = dv / L
        n = Vector((t.y, -t.x, 0.0))  # outward facing normal of sign face!

        # 1. Main 3D extruded aluminum/steel cabinet body behind the recessed face (s in [-depth .. -recess])
        self._add_extruded_bar_range(v0, v1, z0, z1, n, -recess, -depth, frame_uv, frame_mat)

        # 2. Recessed internally-illuminated acrylic sign face sitting cleanly inside the returned bezel (s = -recess + 0.002)
        fg = n * (-recess + 0.003)
        a_in = v0 + t * bezel_w + fg
        b_in = v1 - t * bezel_w + fg
        self.add_quad((a_in.x, a_in.y, z0 + bezel_w), (b_in.x, b_in.y, z0 + bezel_w),
                      (b_in.x, b_in.y, z1 - bezel_w), (a_in.x, a_in.y, z1 - bezel_w), face_uv, face_mat, lock_normal=True)

        if detail == 0:
            # 3. Returned perimeter bezel / retaining frame projecting proud from cabinet face (s in [-recess .. 0.0])!
            self._add_extruded_bar_range(v0, v0 + t * bezel_w, z0, z1, n, 0.0, -recess, frame_uv, frame_mat)
            self._add_extruded_bar_range(v1 - t * bezel_w, v1, z0, z1, n, 0.0, -recess, frame_uv, frame_mat)
            self._add_extruded_bar_range(v0, v1, z0, z0 + bezel_w, n, 0.0, -recess, frame_uv, frame_mat)
            self._add_extruded_bar_range(v0, v1, z1 - bezel_w, z1, n, 0.0, -recess, frame_uv, frame_mat)

            # 4. Visible structural steel mounting brackets / standoffs tying cabinet backer cleanly to fascia or soffit!
            for bi in range(n_brackets):
                frac = (bi + 0.5) / n_brackets if n_brackets == 1 else (0.18 + 0.64 * (bi / (n_brackets - 1)))
                bp = v0.lerp(v1, frac)
                # Horizontal standoff arm from cabinet back (-depth) back into fascia (-depth - bracket_len)
                if bracket_len > 0.01:
                    zm = top_hang_z if top_hang_z is not None else 0.5 * (z0 + z1)
                    self._add_extruded_bar_range(bp - t * 0.045, bp + t * 0.045, zm - 0.055, zm + 0.055,
                                                 n, -depth + 0.01, -depth - bracket_len, UV_DARK_STEEL, MAT_ROOF)
                    # Bolted wall/fascia backing plate at rear end of bracket
                    self._add_extruded_bar_range(bp - t * 0.085, bp + t * 0.085, zm - 0.095, zm + 0.095,
                                                 n, -depth - bracket_len + 0.025, -depth - bracket_len - 0.01, UV_DARK_STEEL, MAT_ROOF)
                # Lower angled diagonal brace up into overhanging soffit when hung off a canopy edge!
                if top_hang_z is not None:
                    p_cab = bp + n * (-depth + 0.01)
                    p_sof = bp + n * (-depth - 0.48)
                    self.add_cylinder((p_cab.x, p_cab.y, z0 + 0.16), (p_sof.x, p_sof.y, top_hang_z - 0.08),
                                      0.032, 0.032, 6, UV_DARK_STEEL, MAT_ROOF)
                    self.add_box(p_sof.x - 0.08, p_sof.x + 0.08, p_sof.y - 0.08, p_sof.y + 0.08,
                                 top_hang_z - 0.12, top_hang_z - 0.02, UV_DARK_STEEL, MAT_ROOF)

    def add_recessed_downlight(self, cx: float, cy: float, z_soffit: float, hw: float = 0.20):
        """3D flanged recessed soffit downlight housing & slightly recessed diffuser (zero flat cards at LOD0!)."""
        # Flanged trim bezel ring projecting 22mm below soffit + 3D recessed diffuser lens box inside!
        bt = 0.032
        self.add_box(cx - hw, cx + hw, cy - hw, cy - hw + bt, z_soffit - 0.024, z_soffit + 0.01, UV_DARK_STEEL, MAT_ROOF)
        self.add_box(cx - hw, cx + hw, cy + hw - bt, cy + hw, z_soffit - 0.024, z_soffit + 0.01, UV_DARK_STEEL, MAT_ROOF)
        self.add_box(cx - hw, cx - hw + bt, cy - hw + bt, cy + hw - bt, z_soffit - 0.024, z_soffit + 0.01, UV_DARK_STEEL, MAT_ROOF)
        self.add_box(cx + hw - bt, cx + hw, cy - hw + bt, cy + hw - bt, z_soffit - 0.024, z_soffit + 0.01, UV_DARK_STEEL, MAT_ROOF)
        self.add_box(cx - hw + bt, cx + hw - bt, cy - hw + bt, cy + hw - bt, z_soffit - 0.012, z_soffit + 0.01, UV_LIGHT_WARM, MAT_WALLS)

    def to_object(self, name: str, mats: list, col, triangulate: bool = False):
        # Preserve exact analytical normals on open single-sided interior shell & transparent glass faces (critical for MSFS backface culling!)
        recalc_list = [f for f in self.bm.faces if f not in self.locked_faces]
        if recalc_list:
            bmesh.ops.recalc_face_normals(self.bm, faces=recalc_list)
        if triangulate:
            bmesh.ops.triangulate(self.bm, faces=self.bm.faces[:])
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        obj = bpy.data.objects.new(name, mesh)
        for m in mats:
            obj.data.materials.append(m)
        col.objects.link(obj)
        return obj


def _frange(start: float, stop: float, step: float):
    cur = start
    while cur <= stop + 1e-4:
        yield cur
        cur += step


def _add_oriented_box(mb: MeshBuilder, p0: Vector, p1: Vector, width: float, z0: float, z1: float,
                      uv_side, mat_side, uv_top=None, mat_top=None):
    if uv_top is None:
        uv_top, mat_top = uv_side, mat_side
    dv = p1 - p0
    L = dv.length
    if L < 1e-4:
        return
    u = dv / L
    r = Vector((u.y, -u.x, 0.0)) * (width * 0.5)
    c0, c1, c2, c3 = p0 - r, p1 - r, p1 + r, p0 + r
    mb.add_quad((c0.x, c0.y, z0), (c1.x, c1.y, z0), (c1.x, c1.y, z1), (c0.x, c0.y, z1), uv_side, mat_side)
    mb.add_quad((c1.x, c1.y, z0), (c2.x, c2.y, z0), (c2.x, c2.y, z1), (c1.x, c1.y, z1), uv_side, mat_side)
    mb.add_quad((c2.x, c2.y, z0), (c3.x, c3.y, z0), (c3.x, c3.y, z1), (c2.x, c2.y, z1), uv_side, mat_side)
    mb.add_quad((c3.x, c3.y, z0), (c0.x, c0.y, z0), (c0.x, c0.y, z1), (c3.x, c3.y, z1), uv_side, mat_side)
    mb.add_quad((c0.x, c0.y, z1), (c1.x, c1.y, z1), (c2.x, c2.y, z1), (c3.x, c3.y, z1), uv_top, mat_top)
    mb.add_quad((c3.x, c3.y, z0), (c2.x, c2.y, z0), (c1.x, c1.y, z0), (c0.x, c0.y, z0), uv_top, mat_top)


def _add_sloped_tunnel(mb: MeshBuilder, p0: Vector, p1: Vector, width: float, z0: float, z1: float, height: float,
                       uv, mat_idx, uv_top=UV_TPO, mat_top=MAT_ROOF, uv_bot=UV_DARK_STEEL, mat_bot=MAT_ROOF):
    dv = p1 - p0
    L = dv.length
    if L < 1e-4:
        return
    u = dv / L
    r = Vector((u.y, -u.x, 0.0)) * (width * 0.5)
    a0, b0 = p0 - r, p0 + r
    a1, b1 = p1 - r, p1 + r
    mb.add_quad((a0.x, a0.y, z0), (a1.x, a1.y, z1), (a1.x, a1.y, z1 + height), (a0.x, a0.y, z0 + height), uv, mat_idx)
    mb.add_quad((b1.x, b1.y, z1), (b0.x, b0.y, z0), (b0.x, b0.y, z0 + height), (b1.x, b1.y, z1 + height), uv, mat_idx)
    mb.add_quad((a0.x, a0.y, z0 + height), (a1.x, a1.y, z1 + height), (b1.x, b1.y, z1 + height), (b0.x, b0.y, z0 + height), uv_top, mat_top)
    mb.add_quad((b0.x, b0.y, z0), (b1.x, b1.y, z1), (a1.x, a1.y, z1), (a0.x, a0.y, z0), uv_bot, mat_bot)
    mb.add_quad((b0.x, b0.y, z0), (a0.x, a0.y, z0), (a0.x, a0.y, z0 + height), (b0.x, b0.y, z0 + height), uv, mat_idx)
    mb.add_quad((a1.x, a1.y, z1), (b1.x, b1.y, z1), (b1.x, b1.y, z1 + height), (a1.x, a1.y, z1 + height), uv, mat_idx)


# ---------------------------------------------------------------------------
# Architectural Component Builders (measured 2024 Plan + survey Heights)
# ---------------------------------------------------------------------------
def passenger_entry(mb, cx, y, half, height, detail):
    """North-facing closed sliding pair, fixed sidelights and overhead operator."""
    tall = height > 5
    system = "curtain_wall" if tall else "storefront"
    def glazing(left, right, bottom, top, cols, rows):
        mb.add_curtain_wall((cx + right, y), (cx + left, y), bottom, top, cols, rows,
                            UV_CONC_CENT, detail=detail, system=system)

    mb.add_box(cx - half, cx + half, y - .2, y + .14, -.35, 0, UV_CONCRETE, MAT_ROOF)
    glazing(-half, half, 2.5, height, 6 if tall else 4, 3 if tall else 1)
    for side in (-1, 1):
        glazing(*sorted((side * half, side * 1.2)), 0, 2.5, 3 if tall else 1, 1)

    def trim(a, b, depth, z0, z1, uv=UV_WHITE_ALU, mat=MAT_WALLS):
        mb.add_box(cx + a, cx + b, y + depth, y + depth + .055, z0, z1, uv, mat)

    for left in (-1.2, 0):
        x = cx + left
        mb.add_quad((x + 1.2, y + .09, .02), (x, y + .09, .02),
                    (x, y + .09, 2.3), (x + 1.2, y + .09, 2.3),
                    UV_CONC_CENT, MAT_GLASS, lock_normal=True)
        for jamb in (left, left + 1.14):
            trim(jamb, jamb + .06, .075, .015, 2.3)
        trim(left + .06, left + 1.14, .075, .015, .16)
        trim(left + .06, left + 1.14, .075, 2.22, 2.3)
        if detail < 2:
            trim(left + .06, left + 1.14, .05, .94, .995)
            trim(left + .5, left + .7, .05, 1.37, 1.57, UV_YELLOW, MAT_ROOF)
    trim(-2.45, 2.45, .115, 2.3, 2.51, UV_DARK_STEEL, MAT_ROOF)
    trim(-1.23, 1.23, .09, 0, .015, UV_GALV, MAT_ROOF)
    if detail == 0:
        trim(-.135, .135, .17, 2.31, 2.41, UV_GALV, MAT_ROOF)
        trim(-.095, .095, .225, 2.32, 2.38, UV_DARK_STEEL, MAT_ROOF)


def build_2007_core(mb: MeshBuilder, detail: int = 0):
    """Original 2007 red-brick & Adirondack fieldstone core, cross-hipped shingle roof w/ ridge caps, valley flashing,
    north-slope moss, snow guards, 2 cupolas w/ sheet-metal chimney crickets & stepped flashing."""
    # Main E-W block: lx in [-30.8, 30.8], ly in [-3.0, 24.6] (matches survey core_W/E/N/S_eave!)
    mb.set_part("2007_Core_Stone")
    mb.add_box(-30.8, 30.8, -3.0, 24.6, 0.0, 4.3, UV_STONE, MAT_MASONRY, skip_top=True, tile_m=14.0)
    mb.set_part("2007_Core_Brick")
    # Real 4" (102mm) brick masonry veneer reveal around 10 punched north office windows (z=5.75..6.88)!
    if detail <= 1:
        # Solid backup wall recessed behind the 4" brick veneer + 4.5" punched window frames (y=-3.0..24.36)
        mb.add_box(-30.8, 30.8, -3.0, 24.36, 4.3, 7.4, UV_BRICK, MAT_MASONRY, skip_top=True, tile_m=12.0)
        # Full-depth brick face below sill (4.3..5.75) and above lintel (6.88..7.4), plus side walls
        mb.add_box(-30.8, 30.8, 24.36, 24.60, 4.3, 5.75, UV_BRICK, MAT_MASONRY, skip_top=False, tile_m=12.0)
        mb.add_box(-30.8, 30.8, 24.36, 24.60, 6.88, 7.4, UV_BRICK, MAT_MASONRY, skip_top=True, tile_m=12.0)
        # Vertical 4" brick piers between the 10 punched window openings (real 102mm masonry jamb reveals!)
        win_spans = []
        for side in (-1.0, 1.0):
            for wi in range(5):
                wx = side * (13.4 + wi * 3.65)
                win_spans.append((wx - 1.05, wx + 1.05))
        win_spans.sort()
        cur_x = -30.8
        for w0, w1 in win_spans:
            if w0 > cur_x + 0.05:
                mb.add_box(cur_x, w0, 24.36, 24.60, 5.75, 6.88, UV_BRICK, MAT_MASONRY, skip_top=True, tile_m=6.0)
            cur_x = w1
        if 30.8 > cur_x + 0.05:
            mb.add_box(cur_x, 30.8, 24.36, 24.60, 5.75, 6.88, UV_BRICK, MAT_MASONRY, skip_top=True, tile_m=6.0)
    else:
        mb.add_box(-30.8, 30.8, -3.0, 24.6, 4.3, 7.4, UV_BRICK, MAT_MASONRY, skip_top=True, tile_m=12.0)
    if detail <= 1:
        mb.add_box(-31.0, 31.0, 24.55, 24.85, 4.20, 4.40, UV_CONCRETE, MAT_ROOF)
    # White eave cornice fascia
    mb.add_box(-31.5, 31.5, -3.5, 25.3, 7.12, 7.48, UV_WHITE_ALU, MAT_WALLS, UV_GALV, MAT_ROOF)

    # 5 punched brick office windows on West flank + 5 on East flank (4.5" frame, 1" IGU 1" back, set 4" back in brick!)
    if detail <= 1:
        win_rooms = [UV_OFFICE_SP, UV_OFFICE_DIM, UV_OFFICE_SP, UV_OFFICE_DIM, UV_OFFICE_SP]
        for side in (-1.0, 1.0):
            for wi in range(5):
                wx = side * (13.4 + wi * 3.65)
                w0, w1 = wx - 1.05, wx + 1.05
                g_uv = win_rooms[(wi + (0 if side < 0 else 2)) % len(win_rooms)]
                mb.add_curtain_wall((w1, 24.60), (w0, 24.60), 5.75, 6.88, 2, 1, g_uv,
                                    frame_uv=UV_DARK_STEEL, frame_mat=MAT_ROOF, detail=detail, add_sill=True,
                                    system="punched", wall_reveal=0.1016)

    # Copper half-round gutters & downspouts along north brick eaves
    if detail == 0:
        mb.add_cylinder((-31.4, 25.36, 7.22), (-12.4, 25.36, 7.22), 0.10, 0.10, 8, UV_COPPER, MAT_ROOF)
        mb.add_cylinder((12.4, 25.36, 7.22), (31.4, 25.36, 7.22), 0.10, 0.10, 8, UV_COPPER, MAT_ROOF)
        for dx in (-30.6, -12.6, 12.6, 30.6):
            mb.add_cylinder((dx, 24.88, 0.15), (dx, 24.88, 7.22), 0.08, 0.08, 6, UV_COPPER, MAT_ROOF)

    # Main Steep Cross-Hipped Architectural Asphalt Shingle Roof (eave 7.42m -> ridge 15.0m, survey exact!)
    # Every roof plane uses exact planar eave-to-ridge tiling (5.5" = 0.140m course exposure, horizontal along EVERY eave!)
    x0, x1, y0, y1 = -31.5, 31.5, -3.5, 25.3
    rx0, rx1, ry = -17.8, 17.8, 12.3
    ze, zr = 7.42, 15.0
    mb.set_part("2007_Shingle_NorthHip")
    mb.add_tiled_poly([(x1, y1, ze), (x0, y1, ze), (rx0, ry, zr), (rx1, ry, zr)], (-1, 0), UV_SHINGLE_N, MAT_ROOF, detail=detail)
    mb.set_part("2007_Shingle_SouthHip")
    mb.add_tiled_poly([(x0, y0, ze), (x1, y0, ze), (rx1, ry, zr), (rx0, ry, zr)], (1, 0), UV_SHINGLE_S, MAT_ROOF, detail=detail)
    mb.set_part("2007_Shingle_WestHip")
    mb.add_tiled_poly([(x0, y1, ze), (x0, y0, ze), (rx0, ry, zr)], (0, -1), UV_SHINGLE_N, MAT_ROOF, detail=detail)
    mb.set_part("2007_Shingle_EastHip")
    mb.add_tiled_poly([(x1, y0, ze), (x1, y1, ze), (rx1, ry, zr)], (0, 1), UV_SHINGLE_S, MAT_ROOF, detail=detail)

    # North Entrance Red-Brick Gable Wing (lx in [-12.2, 12.2], ly in [12.3, 25.6], ridge 14.9m!)
    mb.set_part("2007_North_Gable")
    gx0, gx1, gy_n, gy_s = -12.2, 12.2, 25.6, 12.3
    z_g_peak = 14.9
    mb.add_box(gx0, gx1, 24.4, gy_n, 4.2, 7.15, UV_BRICK, MAT_MASONRY, skip_top=True)
    mb.add_cladding([(gx1, gy_n, ze), (gx0, gy_n, ze), (0.0, gy_n, z_g_peak)], UV_BRICK, MAT_MASONRY)
    mb.set_part("2007_North_Gable_WSlope")
    mb.add_tiled_poly([(gx0 - 0.7, gy_s, ze), (gx0 - 0.7, gy_n + 0.7, ze), (0.0, gy_n + 0.7, z_g_peak + 0.25), (0.0, gy_s, z_g_peak + 0.25)],
                        (0, 1), UV_SHINGLE_N, MAT_ROOF, detail=detail)
    mb.set_part("2007_North_Gable_ESlope")
    mb.add_tiled_poly([(gx1 + 0.7, gy_n + 0.7, ze), (gx1 + 0.7, gy_s, ze), (0.0, gy_s, z_g_peak + 0.25), (0.0, gy_n + 0.7, z_g_peak + 0.25)],
                        (0, -1), UV_SHINGLE_S, MAT_ROOF, detail=detail)
    if detail <= 1:
        mb.add_cylinder((gx0 - 0.7, gy_n + 0.72, ze), (0.0, gy_n + 0.72, z_g_peak + 0.25), 0.22, 0.22, 6, UV_WHITE_ALU, MAT_WALLS)
        mb.add_cylinder((gx1 + 0.7, gy_n + 0.72, ze), (0.0, gy_n + 0.72, z_g_peak + 0.25), 0.22, 0.22, 6, UV_WHITE_ALU, MAT_WALLS)

    # Iconic 2007 Semicircular Arched Fanlight Window (lit warmly/coolly at dusk!)
    if detail <= 1:
        n_arc = 14 if detail == 0 else 8
        rad = 5.5
        zc_arc = 7.45
        y_arc = gy_n + 0.08
        for i in range(n_arc):
            a0 = math.pi * (i / n_arc)
            a1 = math.pi * ((i + 1) / n_arc)
            p0 = (rad * math.cos(a0), y_arc, zc_arc + rad * math.sin(a0))
            p1 = (rad * math.cos(a1), y_arc, zc_arc + rad * math.sin(a1))
            pc = (0.0, y_arc, zc_arc)
            mb.add_tri(p0, p1, pc, UV_GLASS_SKY, MAT_GLASS)
            if detail == 0:
                mb.add_cylinder(p0, p1, 0.14, 0.14, 5, UV_WHITE_ALU, MAT_WALLS)
                if i % 2 == 0:
                    mb.add_cylinder(pc, p0, 0.06, 0.06, 5, UV_DARK_STEEL, MAT_ROOF)

    # Long South Security-Connector Gable Wing (exact survey: lx in [-11.2, 11.2], ly in [-23.9, 12.3], ridge 14.85m!)
    mb.set_part("2007_South_Gable_Walls")
    sx0, sx1, sy_s = -11.2, 11.2, -23.9
    mb.add_box(sx0, sx1, sy_s, -3.0, 0.0, 4.2, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(sx0, sx1, sy_s, -3.0, 4.2, 7.4, UV_BRICK, MAT_MASONRY, skip_top=True)
    mb.add_cladding([(sx0, sy_s, ze), (sx1, sy_s, ze), (0.0, sy_s, 14.85)], UV_BRICK, MAT_MASONRY)
    mb.set_part("2007_South_Gable_WSlope")
    mb.add_tiled_poly([(sx0 - 0.6, sy_s - 0.5, ze), (sx0 - 0.6, 12.3, ze), (0.0, 12.3, 14.85), (0.0, sy_s - 0.5, 14.85)],
                        (0, 1), UV_SHINGLE_S, MAT_ROOF, detail=detail)
    mb.set_part("2007_South_Gable_ESlope")
    mb.add_tiled_poly([(sx1 + 0.6, 12.3, ze), (sx1 + 0.6, sy_s - 0.5, ze), (0.0, sy_s - 0.5, 14.85), (0.0, 12.3, 14.85)],
                        (0, -1), UV_SHINGLE_S, MAT_ROOF, detail=detail)

    # 3D Ridge Caps, Hip Caps, Metal Valley Flashings & Tubular Snow Guards on 2007 Shingle Roof!
    if detail <= 1:
        rc_r = 0.18
        # Main E-W ridge cap + North gable ridge + South gable ridge
        mb.add_cylinder((rx0, ry, zr + 0.08), (rx1, ry, zr + 0.08), rc_r, rc_r, 6, UV_DARK_STEEL, MAT_ROOF)
        mb.add_cylinder((0.0, gy_s, z_g_peak + 0.30), (0.0, gy_n + 0.72, z_g_peak + 0.30), rc_r, rc_r, 6, UV_DARK_STEEL, MAT_ROOF)
        mb.add_cylinder((0.0, sy_s - 0.5, 14.92), (0.0, 12.3, 14.92), rc_r, rc_r, 6, UV_DARK_STEEL, MAT_ROOF)
        # 4 Diagonal Hip Caps
        for hx, hy in [(x0, y1), (x0, y0), (x1, y1), (x1, y0)]:
            rx_e = rx0 if hx < 0 else rx1
            mb.add_cylinder((hx, hy, ze + 0.06), (rx_e, ry, zr + 0.08), 0.15, 0.15, 5, UV_DARK_STEEL, MAT_ROOF)
        # 4 Galvanized W-Profile Valley Flashings where North & South cross-gables intersect main roof!
        valley_pts = [
            ((gx0 - 0.7, gy_n + 0.4, ze + 0.06), (0.0, ry, zr + 0.06)),
            ((gx1 + 0.7, gy_n + 0.4, ze + 0.06), (0.0, ry, zr + 0.06)),
            ((sx0 - 0.6, y0, ze + 0.06), (0.0, ry, zr + 0.06)),
            ((sx1 + 0.6, y0, ze + 0.06), (0.0, ry, zr + 0.06)),
        ]
        for va, vb in valley_pts:
            mb._add_flat_strip(va, vb, 0.52, 0.06, UV_GALV, MAT_ROOF)
    if detail == 0:
        # Twin-bar steel snow guards along North & South eaves above entrances/walkways
        for sg_x0, sg_x1, sg_y, sg_z in [
            (-30.5, -13.0, 24.4, 7.95), (13.0, 30.5, 24.4, 7.95),
            (-10.8, -10.8, -23.0, 8.05),
        ]:
            if sg_x0 != sg_x1:
                mb.add_cylinder((sg_x0, sg_y, sg_z), (sg_x1, sg_y, sg_z), 0.035, 0.035, 5, UV_DARK_STEEL, MAT_ROOF)
                mb.add_cylinder((sg_x0, sg_y - 0.25, sg_z + 0.14), (sg_x1, sg_y - 0.25, sg_z + 0.14), 0.035, 0.035, 5, UV_DARK_STEEL, MAT_ROOF)
        # Small white louvered mechanical roof curb on SE shingle hip slope (visible in survey!)
        mb.add_box(20.1, 21.9, 0.0, 1.8, 9.2, 10.75, UV_WHITE_ALU, MAT_WALLS, UV_GALV, MAT_ROOF)
        mb.add_box(19.95, 22.05, -0.15, 1.95, 9.15, 9.50, UV_GALV, MAT_ROOF)


def build_chimneys(mb: MeshBuilder, detail: int = 0):
    """TWO Iconic Red-Brick Rooftop Chimney Cupolas straddling main E-W ridge ry=12.3 (lx=-5.8, +5.8; survey 18.2m & 18.3m!).
    Because BOTH chimneys sit directly on the main ridge (y=10.3..14.3, center=12.3), NEITHER gets a cricket!
    Clean slope-hugging galvanized step flashing on West/East sides + tight downslope apron flashing on North/South faces."""
    y1, ry = 25.3, 12.3
    ze, zr = 7.42, 15.0

    def z_hip_slope(yv: float) -> float:
        return zr - (zr - ze) * (abs(yv - ry) / (y1 - ry))

    for cx, cz_top in [(-5.8, 18.2), (5.8, 18.3)]:
        mb.set_part(f"Cupola_{'W' if cx < 0 else 'E'}")
        mb.add_box(cx - 1.85, cx + 1.85, 10.3, 14.3, 13.0, cz_top - 1.1, UV_BRICK, MAT_MASONRY, skip_top=True)
        mb.add_box(cx - 1.68, cx + 1.68, 10.48, 14.12, cz_top - 1.1, cz_top - 0.26, UV_LOUVER, MAT_WALLS, skip_top=True)
        mb.add_box(cx - 2.02, cx + 2.02, 10.12, 14.48, cz_top - 0.26, cz_top, UV_DARK_STEEL, MAT_ROOF)
        if detail <= 1:
            z_ns = z_hip_slope(14.3)
            z_ns_out = z_hip_slope(14.55)
            # 1) Tight North & South downslope galvanized apron flashing (vertical counter-flashing + sloped apron skirt!)
            mb.add_box(cx - 1.92, cx + 1.92, 14.28, 14.38, z_ns - 0.04, z_ns + 0.26, UV_GALV, MAT_ROOF)
            mb.add_quad((cx + 1.92, 14.55, z_ns_out + 0.03), (cx - 1.92, 14.55, z_ns_out + 0.03),
                        (cx - 1.92, 14.30, z_ns + 0.03), (cx + 1.92, 14.30, z_ns + 0.03), UV_GALV, MAT_ROOF)
            mb.add_box(cx - 1.92, cx + 1.92, 10.22, 10.32, z_ns - 0.04, z_ns + 0.26, UV_GALV, MAT_ROOF)
            mb.add_quad((cx - 1.92, 10.05, z_ns_out + 0.03), (cx + 1.92, 10.05, z_ns_out + 0.03),
                        (cx + 1.92, 10.30, z_ns + 0.03), (cx - 1.92, 10.30, z_ns + 0.03), UV_GALV, MAT_ROOF)
            # 2) Clean pitched step flashing along West & East brick sides hugging the roof slope up to the ridge!
            for sx_c in (cx - 1.88, cx + 1.88):
                n_st = 4 if detail == 0 else 1
                for sy_dir in (-1.0, 1.0):
                    for k in range(n_st):
                        ya = ry + sy_dir * (2.0 * (k / n_st))
                        yb = ry + sy_dir * (2.0 * ((k + 1) / n_st))
                        zm = z_hip_slope(0.5 * (ya + yb))
                        mb.add_box(sx_c - 0.05, sx_c + 0.05, min(ya, yb), max(ya, yb), zm - 0.05, zm + 0.26, UV_GALV, MAT_ROOF)


def build_porte_cochere_and_atrium(mb: MeshBuilder, detail: int = 0):
    """2007 dark-EPDM stone-pier porte-cochere w/ 3 lit pyramid skylights + 2016 curved standing-seam bowstring-truss entry atrium."""
    mb.set_part("Porte_Cochere_Roof")
    # Porte-Cochere roof: lx in [-12.0, 12.4], ly in [31.0, 45.1], z = 5.35..5.92 (skip_top=True prevents coplanar z-fight!)
    mb.add_box(-12.0, 12.4, 31.0, 45.1, 5.35, 5.92, UV_WHITE_ALU, MAT_WALLS, UV_DARK_EPDM, MAT_ROOF, UV_WOOD_SOFF, MAT_MASONRY, skip_bot=False, skip_top=True)
    # Recessed dark EPDM parapet roof deck with metal coping flashing!
    mb.add_parapet_roof(-12.0, 12.4, 31.0, 45.1, 5.92, ph=0.28, pw=0.36,
                        uv_outer=UV_DARK_STEEL, mat_outer=MAT_ROOF, uv_roof=UV_DARK_EPDM, detail=detail, coping_uv=UV_DARK_STEEL)
    if detail <= 1:
        mb.add_box(-12.12, 12.52, 30.88, 45.22, 5.24, 5.42, UV_WHITE_ALU, MAT_WALLS)
    # Scuppers & downpipes on porte-cochere rear corners
    mb.add_scupper_downpipe(-12.0, 32.0, 5.92, 0.15, (-1, 0), detail=detail)
    mb.add_scupper_downpipe(12.4, 32.0, 5.92, 0.15, (1, 0), detail=detail)

    # 8 Square Adirondack Gray Fieldstone Piers (2 rows of 4)
    pier_xs = (-10.8, -3.6, 3.8, 11.2) if detail <= 1 else (-10.8, 11.2)
    for px in pier_xs:
        for py in (32.4, 43.8):
            mb.add_box(px - 0.62, px + 0.62, py - 0.62, py + 0.62, 0.0, 5.35, UV_STONE, MAT_MASONRY, skip_top=True, tile_m=2.4)
            if detail == 0:
                mb.add_box(px - 0.72, px + 0.72, py - 0.72, py + 0.72, -.35, 0.22, UV_CONCRETE, MAT_ROOF)
                mb.add_box(px - 0.70, px + 0.70, py - 0.70, py + 0.70, 5.15, 5.35, UV_CONCRETE, MAT_ROOF)

    # 3 Square Glass Pyramid Skylights on top of Porte-Cochere (survey 6.7m peak, bright UV_GLASS_SKY lit at dusk!)
    if detail <= 1:
        for sx in (-6.2, 0.2, 6.6):
            sy = 38.0
            hs = 1.75
            zb, zp = 5.94, 6.95
            mb.add_box(sx - hs, sx + hs, sy - hs, sy + hs, zb - 0.05, zb + 0.22, UV_DARK_STEEL, MAT_ROOF, skip_top=True)
            # Galvanized curb flashing collar around skylight base
            if detail == 0:
                mb.add_box(sx - hs - 0.14, sx + hs + 0.14, sy - hs - 0.14, sy + hs + 0.14, zb, zb + 0.10, UV_GALV, MAT_ROOF)
            zb2 = zb + 0.22
            c0 = (sx - hs, sy - hs, zb2)
            c1 = (sx + hs, sy - hs, zb2)
            c2 = (sx + hs, sy + hs, zb2)
            c3 = (sx - hs, sy + hs, zb2)
            ap = (sx, sy, zp)
            mb.add_tri(c0, c1, ap, UV_GLASS_SKY, MAT_GLASS)
            mb.add_tri(c1, c2, ap, UV_GLASS_SKY, MAT_GLASS)
            mb.add_tri(c2, c3, ap, UV_GLASS_SKY, MAT_GLASS)
            mb.add_tri(c3, c0, ap, UV_GLASS_SKY, MAT_GLASS)
            if detail == 0:
                for c in (c0, c1, c2, c3):
                    mb.add_cylinder(c, ap, 0.065, 0.065, 5, UV_DARK_STEEL, MAT_ROOF)
                # Mid-rafter glazing bars on each skylight facet
                for ca, cb in [(c0, c1), (c1, c2), (c2, c3), (c3, c0)]:
                    cm = (0.5 * (ca[0] + cb[0]), 0.5 * (ca[1] + cb[1]), zb2)
                    mb.add_cylinder(cm, ap, 0.04, 0.04, 4, UV_DARK_STEEL, MAT_ROOF)

    # Recessed 3D soffit downlights under porte-cochere (flanged bezels, ZERO flat cards!)
    if detail == 0:
        for lx in (-7.5, -3.5, 0.2, 4.0, 8.0):
            for ly in (35.2, 40.8):
                mb.add_recessed_downlight(lx, ly, 5.35, hw=0.22)

    # 2016 Central 2-Story Curved-Roof Glazed Entrance Atrium Projection (lx in [-7.4, 7.4], ly in [24.6, 31.8])
    ax0, ax1, ay_s, ay_n = -7.4, 7.4, 24.6, 31.8
    passenger_entry(mb, 0, ay_n, ax1, 9.6, detail)
    mb.add_curtain_wall((ax0, ay_n), (ax0, ay_s), 0.0, 9.6, 3, 4, UV_CONC_CENT, detail=detail, system="curtain_wall")
    mb.add_curtain_wall((ax1, ay_s), (ax1, ay_n), 0.0, 9.6, 3, 4, UV_CONC_CENT, detail=detail, system="curtain_wall")

    # Curved barrel-vaulted standing-seam white roof canopy over entry atrium + 3D standing-seam ribs & bowstring truss!
    n_seg = 24 if detail == 0 else (10 if detail == 1 else 4)
    vy0, vy1 = 24.4, 33.8
    span_x = 8.8
    z_edge, z_crown = 9.45, 11.55
    z_bot_crown = 10.25
    thick = 0.26
    for i in range(n_seg):
        t0, t1 = i / n_seg, (i + 1) / n_seg
        x_a = -span_x + 2.0 * span_x * t0
        x_b = -span_x + 2.0 * span_x * t1
        z_a = z_edge + (z_crown - z_edge) * math.sin(math.pi * t0)
        z_b = z_edge + (z_crown - z_edge) * math.sin(math.pi * t1)
        zb_a = z_edge + (z_bot_crown - z_edge) * math.sin(math.pi * t0)
        zb_b = z_edge + (z_bot_crown - z_edge) * math.sin(math.pi * t1)
        # Top standing-seam roof curve
        mb.add_quad((x_a, vy0, z_a + thick), (x_b, vy0, z_b + thick),
                    (x_b, vy1, z_b + thick), (x_a, vy1, z_a + thick), UV_STANDSEAM, MAT_ROOF)
        # Underside soffit + front fascia
        mb.add_quad((x_b, vy0, z_b), (x_a, vy0, z_a), (x_a, vy1, z_a), (x_b, vy1, z_b), UV_WHITE_ALU, MAT_WALLS)
        mb.add_quad((x_b, vy1, z_b), (x_a, vy1, z_a), (x_a, vy1, z_a + thick), (x_b, vy1, z_b + thick), UV_WHITE_ALU, MAT_WALLS)
        # 3D raised standing-seam metal ribs running along the barrel vault arc (LOD0)!
        if detail == 0:
            for yr in _frange(vy0 + 0.4, vy1 - 0.3, 1.15):
                mb.add_cylinder((x_a, yr, z_a + thick + 0.045), (x_b, yr, z_b + thick + 0.045), 0.032, 0.032, 4, UV_GALV, MAT_ROOF)
            # Eave drip trim along front/rear edge of arch
            mb.add_cylinder((x_a, vy1 + 0.04, z_a + thick + 0.03), (x_b, vy1 + 0.04, z_b + thick + 0.03), 0.05, 0.05, 4, UV_GALV, MAT_ROOF)
        # Curved bowstring truss
        if detail <= 1:
            mb.add_cylinder((x_a, vy1 - 0.3, zb_a), (x_b, vy1 - 0.3, zb_b), 0.08, 0.08, 5, UV_WHITE_ALU, MAT_WALLS)
        if detail == 0 and 1 <= i <= n_seg - 2:
            mb.add_cylinder((x_a, vy1 - 0.3, zb_a), (x_a, vy1 - 0.3, z_a), 0.055, 0.055, 5, UV_WHITE_ALU, MAT_WALLS)
            mb.add_cylinder((x_a, vy1 - 0.3, zb_a), (x_b, vy1 - 0.3, z_b), 0.050, 0.050, 5, UV_WHITE_ALU, MAT_WALLS)


def build_curbside_canopy(mb: MeshBuilder, detail: int = 0):
    """Continuous 114m sweeping bullnose white curbside canopy w/ flared rounded outer corners, wood-slat soffit & 18 Y-tree columns."""
    z_sof, z_top = 4.65, 5.45
    y_back, y_front = 19.8, 31.0  # survey exact: canopy lip at ly=31.0, building wall at ly=19.8!

    for side_k, (x0, x1) in [("W", (-52.5, -12.0)), ("E", (12.4, 58.2))]:
        mb.set_part(f"Curbside_Canopy_{side_k}")
        # White TPO canopy top with perimeter gravel stop + warm cedar wood-slat soffit underside
        mb.add_box(x0, x1, y_back, y_front, z_sof, z_top, UV_WHITE_ALU, MAT_WALLS,
                   UV_TPO, MAT_ROOF, UV_WOOD_SOFF, MAT_MASONRY, skip_bot=False)
        # Edge gravel-stop metal drip trim along canopy top lip
        if detail <= 1:
            mb.add_box(x0 - 0.06, x1 + 0.06, y_front - 0.16, y_front + 0.06, z_top, z_top + 0.10, UV_GALV, MAT_ROOF)
            # Rounded curved bullnose fascia along front edge (smooth 14-seg curve at LOD0!)
            n_nose = 14 if detail == 0 else 5
            r_nose = (z_top - z_sof) * 0.5
            zc = 0.5 * (z_sof + z_top)
            for i in range(n_nose):
                a0 = -0.5 * math.pi + math.pi * (i / n_nose)
                a1 = -0.5 * math.pi + math.pi * ((i + 1) / n_nose)
                ya, za = y_front + r_nose * math.cos(a0), zc + r_nose * math.sin(a0)
                yb, zb = y_front + r_nose * math.cos(a1), zc + r_nose * math.sin(a1)
                mb.add_quad((x1, ya, za), (x0, ya, za), (x0, yb, zb), (x1, yb, zb), UV_WHITE_ALU, MAT_WALLS, lock_normal=True)

    # Flared/rounded outer corner canopy returns wrapping cleanly around West (-54.5) & East (+60.2) ends!
    for end_x, sign in [(-52.5, -1.0), (58.2, 1.0)]:
        xa, xb = min(end_x, end_x + sign * 2.0), max(end_x, end_x + sign * 2.0)
        mb.add_box(xa, xb, 19.8, y_front - 1.6, z_sof, z_top, UV_WHITE_ALU, MAT_WALLS, UV_TPO, MAT_ROOF, UV_WOOD_SOFF, MAT_MASONRY, skip_bot=False)
        if detail <= 1:
            cx_c = end_x
            cy_c = y_front - 1.6
            r_c = 2.0
            n_c = 20 if detail == 0 else 8
            for i in range(n_c):
                ang0 = (0.5 * math.pi if sign < 0 else 0.0) + 0.5 * math.pi * (i / n_c)
                ang1 = (0.5 * math.pi if sign < 0 else 0.0) + 0.5 * math.pi * ((i + 1) / n_c)
                pa = (cx_c + r_c * math.cos(ang0), cy_c + r_c * math.sin(ang0))
                pb = (cx_c + r_c * math.cos(ang1), cy_c + r_c * math.sin(ang1))
                mb.add_quad((pa[0], pa[1], z_sof), (pb[0], pb[1], z_sof), (pb[0], pb[1], z_top), (pa[0], pa[1], z_top), UV_WHITE_ALU, MAT_WALLS)
                mb.add_tri((cx_c, cy_c, z_top), (pa[0], pa[1], z_top), (pb[0], pb[1], z_top), UV_TPO, MAT_ROOF)
                mb.add_tri((cx_c, cy_c, z_sof), (pb[0], pb[1], z_sof), (pa[0], pa[1], z_sof), UV_WOOD_SOFF, MAT_MASONRY)

    # 18 Sculptural White Steel "Tree / Y-Columns" (9 West + 9 East)
    west_cols = [-15.2, -19.8, -24.4, -29.0, -33.6, -38.4, -43.2, -48.0, -52.2]
    east_cols = [15.6, 20.6, 25.6, 30.6, 35.8, 41.2, 46.6, 52.0, 57.2]
    c_segs = 18 if detail == 0 else 8
    col_list = (west_cols + east_cols) if detail <= 1 else [-50.0, -32.0, -16.0, 16.0, 36.0, 56.0]
    for cx in col_list:
        cy = 29.6
        if detail <= 1:
            mb.add_cylinder((cx, cy, 0.0), (cx, cy, 2.35), 0.19, 0.17, c_segs, UV_WHITE_ALU, MAT_WALLS)
            for bx, by in [(-1.35, 0.35), (1.35, 0.35), (0.0, -1.45)]:
                p0_b = Vector((cx, cy, 2.20))
                p1_b = Vector((cx + bx, cy + by, z_sof + 0.05))
                mb.add_cylinder(p0_b, p1_b, 0.11, 0.10, max(6, c_segs - 4), UV_WHITE_ALU, MAT_WALLS)
                if detail == 0:
                    # Upper soffit mounting flange collar at every Y-tree branch tip!
                    mb.add_cylinder(p0_b.lerp(p1_b, 0.94), p1_b, 0.15, 0.16, 12, UV_DARK_STEEL, MAT_ROOF)
            if detail == 0:
                mb.add_cylinder((cx, cy, -.35), (cx, cy, 0.24), 0.27, 0.24, c_segs, UV_CONCRETE, MAT_ROOF)
                mb.add_cylinder((cx, cy, 0.24), (cx, cy, 0.34), 0.24, 0.21, c_segs, UV_DARK_STEEL, MAT_ROOF)
                mb.add_cylinder((cx, cy, 2.10), (cx, cy, 2.38), 0.21, 0.22, c_segs, UV_DARK_STEEL, MAT_ROOF)
        else:
            mb.add_box(cx - 0.18, cx + 0.18, cy - 0.18, cy + 0.18, 0.0, z_sof, UV_WHITE_ALU, MAT_WALLS, skip_top=True)

    # Bilingual Canopy Fascia Sign Cabinets (4.90m x 0.62m -> inner face 4.816m x 0.536m = 8.99:1 matching 1404x156 px 1:1!)
    # Always-ON 24h internally illuminated acrylic cabinets via MAT_SIGN_LIT!
    if detail <= 1:
        mb.add_sign_cabinet((-37.3, y_front + 0.56), (-42.2, y_front + 0.56), 4.74, 5.36, UV_SIGN_DEP,
                            depth=0.13, bezel_w=0.042, recess=0.025, bracket_len=0.14, n_brackets=3, detail=detail,
                            face_mat=MAT_SIGN_LIT)
        mb.add_sign_cabinet((45.2, y_front + 0.56), (40.3, y_front + 0.56), 4.74, 5.36, UV_SIGN_ARR,
                            depth=0.13, bezel_w=0.042, recess=0.025, bracket_len=0.14, n_brackets=3, detail=detail,
                            face_mat=MAT_SIGN_LIT)

    # Recessed 3D warm LED downlights under curbside canopy wood soffit (flanged bezels, ZERO flat cards!)
    if detail == 0:
        for lx in list(range(-50, -14, 5)) + list(range(16, 56, 5)):
            mb.add_recessed_downlight(lx, 26.62, z_sof, hw=0.18)


def build_wing_2018(mb: MeshBuilder, is_west: bool, detail: int = 0):
    """2018 2-story West Ticketing Wing & East Baggage Claim Wing w/ upswept curved standing-seam airfoil roofs,
    3D standing seams, eave/ridge trim, snow guards, and varied glazing rooms."""
    if is_west:
        x_in, x_out = -28.0, -48.2   # exact survey west_wing_NW (-48.1) to valley (-27)
        x0, x1 = x_out, x_in
        sign = -1.0
        vest_x = -38.5
        # Open Ticketing Hall (L1 & L2 bright & evenly lit matching
        glass_l1 = [UV_CONC_CENT, UV_CONC_SEAT, UV_CONC_CENT]
        glass_l2 = [UV_OFFICE_SP, UV_OFFICE_SP, UV_OFFICE_SP]
    else:
        x_in, x_out = 21.5, 54.6     # exact survey east_wing_NW (+21) to east_wing_SE (+54.6)
        x0, x1 = x_in, x_out
        sign = 1.0
        vest_x = 41.0
        glass_l1 = [UV_CONC_SEAT, UV_CONC_CENT, UV_CONC_SEAT]
        glass_l2 = [UV_OFFICE_SP, UV_OFFICE_SP, UV_OFFICE_SP]

    y_s, y_n = 3.3, 19.8  # exact survey!
    mb.set_part("Wing_2018_West_Walls" if is_west else "Wing_2018_East_Walls")

    # Split outer side wall so the 5.2m north return glazing (L1 storefront + L2 curtain wall) recesses cleanly without clipping!
    mb.add_box(x0, x1, y_s, y_n - 5.2, 0.0, 4.2, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(x0, x1, y_s, y_n - 5.2, 4.2, 9.4, UV_SAGE_MTL, MAT_WALLS, skip_top=True, tile_m=14.0)
    rx0, rx1 = (x0 + 0.28, x1) if is_west else (x0, x1 - 0.28)
    mb.add_box(rx0, rx1, y_n - 5.2, y_n - 0.3, 0.0, 4.2, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(rx0, rx1, y_n - 5.2, y_n - 0.3, 4.2, 9.4, UV_SAGE_MTL, MAT_WALLS, skip_top=True, tile_m=14.0)
    # Solid floor-slab spandrel band on outer corner return (z=4.5..5.55)
    sp_x0, sp_x1 = (x0, x0 + 0.28) if is_west else (x1 - 0.28, x1)
    mb.add_box(sp_x0, sp_x1, y_n - 5.2, y_n - 0.3, 4.5, 5.55, UV_SAGE_MTL, MAT_WALLS, skip_top=True)

    # North Facade Level 1 Storefront (2" x 4.5" frame, 1" IGU centred!) + Projecting Vestibule Storefront
    span_w = (x1 - x0 - 1.0) / 3.0
    for bi in range(3):
        bx0 = x0 + 0.5 + bi * span_w
        bx1 = bx0 + span_w
        mb.add_curtain_wall((bx1, y_n), (bx0, y_n), 0.0, 4.5, 4, 2, glass_l1[bi], detail=detail, system="storefront")
    vx0, vx1 = vest_x - 3.0, vest_x + 3.0
    mb.add_box(vx0, vx1, y_n, y_n + 2.4, 4.2, 4.58, UV_WHITE_ALU, MAT_WALLS)
    passenger_entry(mb, vest_x, y_n + 2.4, 3.0, 4.2, detail)
    mb.add_curtain_wall((vx0, y_n + 2.4), (vx0, y_n), 0.0, 4.2, 1, 2, UV_CONC_CENT, detail=detail, system="storefront")
    mb.add_curtain_wall((vx1, y_n), (vx1, y_n + 2.4), 0.0, 4.2, 1, 2, UV_CONC_CENT, detail=detail, system="storefront")

    # North Facade Level 2 Curtain Wall (9" mullion, 2" reveal, 1" IGU, 6" interior tail): 3 bays x 4 panes = 12 panes!
    bay_w = (x1 - x0 - 2.2) / 3.0
    for bi in range(3):
        bx0 = x0 + 1.1 + bi * bay_w + 0.22
        bx1 = x0 + 1.1 + (bi + 1) * bay_w - 0.22
        mb.add_curtain_wall((bx1, y_n), (bx0, y_n), 5.55, 9.25, 4, 2, glass_l2[bi], detail=detail, system="curtain_wall")
        if bi < 2:
            px = x0 + 1.1 + (bi + 1) * bay_w
            mb.add_box(px - 0.24, px + 0.24, y_n - 0.2, y_n + 0.16, 5.4, 9.5, UV_WHITE_ALU, MAT_WALLS)

    # Outer Side Wall North Corner Return Glazing (L2 curtain wall + L1 storefront)
    if is_west:
        mb.add_curtain_wall((x0, y_n - 0.3), (x0, y_n - 5.2), 5.55, 9.25, 3, 2, UV_OFFICE_SP, detail=detail, system="curtain_wall")
        mb.add_curtain_wall((x0, y_n - 0.3), (x0, y_n - 5.2), 0.0, 4.5, 3, 2, UV_CONC_CENT, detail=detail, system="storefront")
    else:
        mb.add_curtain_wall((x1, y_n - 5.2), (x1, y_n - 0.3), 5.55, 9.25, 3, 2, UV_OFFICE_SP, detail=detail, system="curtain_wall")
        mb.add_curtain_wall((x1, y_n - 5.2), (x1, y_n - 0.3), 0.0, 4.5, 3, 2, UV_CONC_SEAT, detail=detail, system="storefront")

    # Upswept Curved Standing-Seam White Airfoil Wingtip Roof + 3D Standing Seams, Ridge/Eave Trim & Snow Guards!
    mb.set_part("Wing_2018_West_Roof" if is_west else "Wing_2018_East_Roof")
    n_seg = 24 if detail == 0 else (8 if detail == 1 else 2)
    z_in, z_tip = 9.45, 11.45
    y_rf0, y_rf1 = y_s - 0.3, y_n + 1.1
    thick = 0.52
    # Note: slight inner diagonal tuck matching survey where airfoil meets 2007 hip valley!
    x_in_s = x_in + (sign * -2.2)  # inner south corner flares slightly inward along hip valley
    for i in range(n_seg):
        t0, t1 = i / n_seg, (i + 1) / n_seg
        xa_n = x_in + (x_out + sign * 0.8 - x_in) * t0
        xb_n = x_in + (x_out + sign * 0.8 - x_in) * t1
        xa_s = x_in_s + (x_out + sign * 0.8 - x_in_s) * t0
        xb_s = x_in_s + (x_out + sign * 0.8 - x_in_s) * t1
        za = z_in + (z_tip - z_in) * (t0 ** 2.2)
        zb = z_in + (z_tip - z_in) * (t1 ** 2.2)
        if is_west:
            p00, p10, p11, p01 = (xb_s, y_rf0, zb), (xa_s, y_rf0, za), (xa_n, y_rf1, za), (xb_n, y_rf1, zb)
        else:
            p00, p10, p11, p01 = (xa_s, y_rf0, za), (xb_s, y_rf0, zb), (xb_n, y_rf1, zb), (xa_n, y_rf1, za)
        # Preserve outward winding on each segment, including the shaded underside.
        mb.add_quad((p00[0], p00[1], p00[2] + thick), (p10[0], p10[1], p10[2] + thick),
                    (p11[0], p11[1], p11[2] + thick), (p01[0], p01[1], p01[2] + thick),
                    UV_STANDSEAM, MAT_ROOF, lock_normal=True)
        for a, b in ((p11, p01), (p00, p10)):
            mb.add_cladding([a, b, (b[0], b[1], b[2] + thick), (a[0], a[1], a[2] + thick)], UV_WHITE_ALU)
        mb.add_quad(p10, p00, p01, p11, UV_WHITE_ALU, MAT_WALLS, lock_normal=True)
        if t0 > 0.05:
            mb.add_cladding([(p00[0], y_s, 9.4), (p10[0], y_s, 9.4),
                             (p10[0], y_s, p10[2]), (p00[0], y_s, p00[2])], UV_SAGE_MTL)
            mb.add_cladding([(p11[0], y_n - 0.05, 9.25), (p01[0], y_n - 0.05, 9.25),
                             (p01[0], y_n - 0.05, p01[2] + 0.05),
                             (p11[0], y_n - 0.05, p11[2] + 0.05)], UV_WHITE_ALU)
        # 3D raised standing-seam ribs running N-S + eave drip trim + tubular snow guards (LOD0)!
        if detail == 0:
            # 2 ribs per curved segment (~1.1-1.3m real architectural pitch!)
            for rf in (0.25, 0.75):
                rx_s = xa_s + (xb_s - xa_s) * rf
                rx_n = xa_n + (xb_n - xa_n) * rf
                rz = za + (zb - za) * rf + thick + 0.045
                mb.add_cylinder((rx_s, y_rf0, rz), (rx_n, y_rf1, rz), 0.032, 0.032, 4, UV_GALV, MAT_ROOF)
            # Crisp galvanized eave trim along North & South roof lips
            mb.add_cylinder((p01[0], y_rf1 + 0.03, p01[2] + thick + 0.03), (p11[0], y_rf1 + 0.03, p11[2] + thick + 0.03), 0.055, 0.055, 4, UV_GALV, MAT_ROOF)
            mb.add_cylinder((p00[0], y_rf0 - 0.03, p00[2] + thick + 0.03), (p10[0], y_rf0 - 0.03, p10[2] + thick + 0.03), 0.055, 0.055, 4, UV_GALV, MAT_ROOF)
            # Twin-bar tubular snow guards along North & South eaves
            mb.add_cylinder((p01[0], y_rf1 - 0.75, p01[2] + thick + 0.11), (p11[0], y_rf1 - 0.75, p11[2] + thick + 0.11), 0.032, 0.032, 4, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((p00[0], y_rf0 + 0.75, p00[2] + thick + 0.11), (p10[0], y_rf0 + 0.75, p10[2] + thick + 0.11), 0.032, 0.032, 4, UV_DARK_STEEL, MAT_ROOF)

    # Outer wingtip end-cap + galvanized ridge/rake coping + outer sage infill
    x_tip = x_out + sign * 0.8
    a, b = (y_rf1, y_rf0) if is_west else (y_rf0, y_rf1)
    mb.add_cladding([(x_tip, a, z_tip), (x_tip, b, z_tip),
                     (x_tip, b, z_tip + thick), (x_tip, a, z_tip + thick)], UV_WHITE_ALU)
    if detail <= 1:
        mb.add_box(x_tip - 0.14, x_tip + 0.14, y_rf0 - 0.06, y_rf1 + 0.06, z_tip + thick, z_tip + thick + 0.11, UV_GALV, MAT_ROOF)
    a, b = (y_n - 0.3, y_s) if is_west else (y_s, y_n - 0.3)
    mb.add_cladding([(x_out, a, 9.4), (x_out, b, 9.4),
                     (x_out, b, z_tip), (x_out, a, z_tip)], UV_SAGE_MTL)


def build_lower_wings_and_connector(mb: MeshBuilder, detail: int = 0):
    """measured 2024 Asymmetric Lower Wings: 3-part stepped West Operations Wing, Central Security Connector,
    East Condenser Mechanical Platform, East FIS/Baggage Hall w/ diamond crickets, and East Stairwell Tower."""
    # 1. West Lower Operations / Baggage Make-up Wing (exact 3-part stepped survey perimeter, z = 5.8m!)
    # 1a) Upper NW step-out south of West Wing: lx=-47.6..-35.4, ly=-3.5..+3.3
    mb.set_part("WestOps_NW_Stepout")
    mb.add_box(-47.6, -35.4, -3.5, 3.4, 0.0, 4.0, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(-47.6, -35.4, -3.5, 3.4, 4.0, 5.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(-47.6, -35.4, -3.5, 3.4, 5.8, ph=0.55, detail=detail, skip_sides=("E",))

    # 1b) Main West Operations block: lx=-35.4..-11.2, ly=-19.9..+3.3
    mb.set_part("WestOps_Main_Hall")
    mb.add_box(-35.4, -11.2, -19.9, 3.4, 0.0, 4.0, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(-35.4, -11.2, -19.9, 3.4, 4.0, 5.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(-35.4, -11.2, -19.9, 3.4, 5.8, ph=0.55, detail=detail)
    # Diamond tapered-insulation drainage crickets across West Operations roof (visible in zone2 survey!)
    mb.add_diamond_crickets(-34.2, -12.6, -10.8, 3.6, 5.8, n_diamonds=2, detail=detail)
    # Single non-repeating lighter heat-welded TPO repair patch on West Ops roof (design note Sec. 4)
    if detail == 0:
        mb.add_quad((-21.0, -14.8, 5.812), (-17.8, -14.8, 5.812), (-17.8, -12.0, 5.812), (-21.0, -12.0, 5.812), (0.62, 0.72, 0.78, 0.88), MAT_ROOF)
    # Small white covered service dock jutting west off West Ops (visible in zone2 survey!)
    mb.add_box(-38.0, -35.4, -12.0, -4.5, 0.0, 3.8, UV_WHITE_ALU, MAT_WALLS, UV_TPO, MAT_ROOF)

    # 1c) Narrow West Courtyard Service Corridor linking West Ops south to Concourse (lx=-17.0..-11.2, ly=-37.6..-19.9)
    mb.set_part("WestOps_Courtyard_Corridor")
    mb.add_box(-17.0, -11.2, -37.6, -19.9, 0.0, 4.0, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(-17.0, -11.2, -37.6, -19.9, 4.0, 5.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(-17.0, -11.2, -37.6, -19.9, 5.8, ph=0.52, detail=detail, skip_sides=("N", "E"))

    # West Operations Baggage Doors, Louvers, Scuppers & Downpipes
    mb.add_recessed_door((-31.5, -19.92), (-26.8, -19.92), 0.0, 3.5, UV_ROLLUP, MAT_MASONRY, detail=detail)
    mb.add_recessed_door((-23.5, -19.92), (-18.8, -19.92), 0.0, 3.5, UV_ROLLUP, MAT_MASONRY, detail=detail)
    mb.add_recessed_door((-35.42, -13.0), (-35.42, -17.2), 0.0, 3.4, UV_ROLLUP, MAT_MASONRY, detail=detail)
    mb.add_recessed_door((-47.62, 1.5), (-47.62, -1.8), 3.6, 5.2, UV_LOUVER, MAT_WALLS, detail=detail)
    mb.add_scupper_downpipe(-47.6, -2.5, 5.8, 0.05, (-1, 0), detail=detail)
    mb.add_scupper_downpipe(-35.4, -18.6, 5.8, 0.05, (-1, 0), detail=detail)
    mb.add_scupper_downpipe(-17.0, -35.8, 5.8, 0.05, (-1, 0), detail=detail)

    # 2. Central 2-Story Security Checkpoint Connector (exact survey: lx=-11.2..+11.2, ly=-37.6..-23.9, z=9.8m!)
    mb.set_part("Central_Security_Connector")
    mb.add_box(-11.2, 11.2, -37.6, -23.9, 0.0, 4.5, UV_CMU, MAT_MASONRY, skip_top=True)
    # Recessed pocket on west face (ly=-35.5..-25.0, z=5.8..9.0) for plan 3" insulated metal panel reveal + 4.5" punched window!
    if detail <= 1:
        mb.add_box(-10.95, 11.2, -37.6, -23.9, 4.5, 9.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
        mb.add_box(-11.2, -10.95, -37.6, -23.9, 4.5, 5.8, UV_GREEN_MTL, MAT_WALLS, skip_top=False)
        mb.add_box(-11.2, -10.95, -37.6, -23.9, 9.0, 9.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
        mb.add_box(-11.2, -10.95, -37.6, -35.5, 5.8, 9.0, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
        mb.add_box(-11.2, -10.95, -25.0, -23.9, 5.8, 9.0, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    else:
        mb.add_box(-11.2, 11.2, -37.6, -23.9, 4.5, 9.8, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(-11.2, 11.2, -37.6, -23.9, 9.8, ph=0.55, detail=detail)
    # Subtle diagonal X drainage crickets + 2 drains on Central Connector roof
    mb.add_diamond_crickets(-10.0, 10.0, -30.8, 5.2, 9.8, n_diamonds=1, detail=detail)
    # Shadow-line counter-flashing along north edge where 2007 South Shingle Gable rises above connector
    if detail == 0:
        mb.add_box(-11.0, 11.0, -24.3, -23.9, 9.8, 10.25, UV_GALV, MAT_ROOF)
    # West courtyard punched glazing in plan 3" (76mm) insulated metal panel wall + personnel door
    mb.add_curtain_wall((-11.20, -25.0), (-11.20, -35.5), 5.8, 9.0, 4, 2, UV_CONC_CENT, detail=detail,
                        system="punched", wall_reveal=0.0762)
    mb.add_personnel_door((-17.02, -27.45), (0, -1), detail)

    # 3. East Condenser Mechanical Platform (stepped shelf just south of East Wing: lx=+24.0..+54.8, ly=-6.2..+3.4, z=6.6m!)
    mb.set_part("East_Condenser_Platform")
    mb.add_box(24.0, 54.8, -6.2, 3.4, 0.0, 3.2, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(24.0, 54.8, -6.2, 3.4, 3.2, 6.6, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(24.0, 54.8, -6.2, 3.4, 6.6, ph=0.55, detail=detail)

    # 4. Large 1-Story East Baggage Handling / International FIS Hall (exact survey: lx=+11.2..+60.3, ly=-37.6..-6.2, z=6.2m!)
    mb.set_part("East_FIS_Baggage_Hall")
    mb.add_box(11.2, 60.3, -37.6, -6.2, 0.0, 3.0, UV_CMU, MAT_MASONRY, skip_top=True)
    mb.add_box(11.2, 60.3, -37.6, -6.2, 3.0, 6.2, UV_GREEN_MTL, MAT_WALLS, skip_top=True, tile_m=18.0)
    mb.add_parapet_roof(11.2, 60.3, -37.6, -6.2, 6.2, ph=0.55, detail=detail)
    # TWO horizontal rows of 3 diamond tapered-insulation drainage crickets (literally matching survey!)
    mb.add_diamond_crickets(13.0, 58.5, -13.5, 4.4, 6.2, n_diamonds=3, detail=detail)
    mb.add_diamond_crickets(13.0, 40.5, -26.8, 4.4, 6.2, n_diamonds=2, detail=detail)
    # Single non-repeating lighter heat-welded TPO repair patch on East FIS Hall (design note Sec. 4)
    if detail == 0:
        mb.add_quad((31.5, -19.5, 6.212), (36.0, -19.5, 6.212), (36.0, -16.2, 6.212), (31.5, -16.2, 6.212), (0.62, 0.72, 0.78, 0.88), MAT_ROOF)
        mb.add_box(11.6, 54.8, -6.6, -6.2, 6.2, 6.65, UV_GALV, MAT_ROOF)
    # East service facade: 3 overhead cargo/baggage roll-up doors + 2 louvers + 2 glazed personnel doors + scuppers/downpipes
    for dy in (-31.0, -20.5, -10.5):
        mb.add_recessed_door((60.32, dy - 2.2), (60.32, dy + 2.2), 0.0, 3.6, UV_ROLLUP, MAT_MASONRY, detail=detail)
    for ly in (-25.5, -15.5):
        mb.add_recessed_door((60.32, ly - 1.5), (60.32, ly + 1.5), 3.8, 5.4, UV_LOUVER, MAT_WALLS, detail=detail)
    # Leave clearance to the adjacent roll-up jamb and protective bollard.
    for py in (-35.5, -7.25):
        mb.add_personnel_door((60.32, py), (0, 1), detail)
    for sy in (-36.2, -22.5, -8.5):
        mb.add_scupper_downpipe(60.3, sy, 6.2, 0.05, (1, 0), detail=detail)

    # 5. East 2-Story Stairwell / Connector Tower (exact survey: lx=+41.4..+53.9, ly=-37.6..-29.7, z=10.6m!)
    mb.set_part("East_Stairwell_Tower")
    mb.add_box(41.4, 53.9, -37.6, -29.7, 6.2, 10.6, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_parapet_roof(41.4, 53.9, -37.6, -29.7, 10.6, ph=0.55, detail=detail)
    mb.add_scupper_downpipe(53.9, -30.8, 10.6, 6.25, (1, 0), detail=detail)


# Exact plan Concourse Structural Column Grid:
# 11 equal structural bays x 28'-0" (8.5344 m) between Grid 55 (West) and Grid 44 (East) = 308'-0" (93.88 m)!
CONC_BAY_M = 8.5344
CONC_GRID_X = [-46.9392 + i * CONC_BAY_M for i in range(12)]            # Grids 55..44 (12 column lines)
CONC_BAY_CX = [0.5 * (CONC_GRID_X[i] + CONC_GRID_X[i + 1]) for i in range(11)]  # 11 bay centers
CONC_GRID_GG_Y = -62.46                                                  # Grid GG: South pier & perimeter column line
CONC_GRID_EE_Y = -62.46 + 16.764                                         # Grid EE: exact 55'-0" (16.764 m) north of GG (-45.696 m)
GATE1_X = CONC_BAY_CX[0]                                                 # -42.67 m (Bay 55-54 center, plan!)
GATE2_X = CONC_BAY_CX[2]                                                 # -25.60 m (Bay 53-52 center, plan!)
GATE3_X = CONC_BAY_CX[8]                                                 # +25.60 m (Bay 47-46 center, plan!)
TUG_DOOR_XS = [CONC_BAY_CX[i] for i in (1, 3, 4, 5, 6, 9)]               # 6 tug doors strictly centered in bays!
PERS_DOOR_XS = [CONC_BAY_CX[i] for i in (0, 2, 7, 10)]                   # 4 personnel doors strictly centered in bays!


def build_south_concourse(mb: MeshBuilder, detail: int = 0):
    """2018 South Airside Concourse (measured 97m x 25.4m, plan exact 11-bay x 28'-0" structural grid 55..44):
    - Level 1 CMU base w/ continuous structural pilasters under every Grid GG pier (55..44) down to ground z=0
    - 11 equal 28'-0" glazing bays (9" curtain wall: 2" reveal + 1" IGU + 6" interior tail) & aligned clerestories
    - 10 interior V-strut piers (Grids 54..45) + 2 corner strut piers (55 & 44) locked into canopy underside edge beam
      and transverse canopy outrigger ribs back into Grid GG columns."""
    x0, x1 = -48.5, 48.5      # 97.0 m long (exact survey concourse_NW -48.1 .. concourse_NE +48.5!)
    y_s, y_n = -63.0, -37.6   # 25.4 m roof depth (exact survey!)
    y_mech_s = -43.6          # North mechanical/drainage gutter well runs ly in [-43.6, -37.6] (6.0 m wide!)

    # 1. Level 1 Ground Base (z = 0..4.95m, matching plan exact 16'-8" / 5.08m Level 2 Gate floor elevation!)
    mb.set_part("Concourse_Base_CMU")
    mb.add_box(x0, x1, y_s, y_n, 0.0, 4.95, UV_CMU, MAT_MASONRY, skip_top=True)
    # Level 1 exterior structural CMU pilasters directly beneath EVERY Grid GG pier (55..44), carrying load straight to z=0!
    if detail <= 1:
        for px in CONC_GRID_X:
            mb.add_box(px - 0.42, px + 0.42, y_s - 0.24, y_s + 0.05, 0.0, 4.95, UV_CMU, MAT_MASONRY, skip_top=True)

    # 6 Ground-Level Baggage/Tug Overhead Roll-Up Doors + 4 Personnel Doors (ALL strictly centered inside 28'-0" structural bays!)
    for tx in TUG_DOOR_XS:
        mb.add_recessed_door((tx - 2.1, y_s - 0.02), (tx + 2.1, y_s - 0.02), 0.0, 3.4, UV_ROLLUP, MAT_MASONRY, detail=detail)
    for px in PERS_DOOR_XS:
        mb.add_personnel_door((px, y_s - 0.02), (1, 0), detail)

    # design note: LOD0 & LOD1 use real tinted sky-reflective transparent glass (MAT_CONC_GLASS) revealing the 3D interior hall;
    # LOD2 keeps painted emissive glazing (MAT_GLASS) with zero interior geometry.
    cg_mat = MAT_CONC_GLASS if detail <= 1 else MAT_GLASS

    # 2. Level 2 Structural Core, North Wall & End Walls (z = 4.95..10.6m)
    mb.add_box(x0, x1, y_n - 0.5, y_n, 4.95, 10.6, UV_GREEN_MTL, MAT_WALLS, skip_top=True, tile_m=18.0)
    # West end wall (x = x0, 9" curtain wall opening straight into real 3D concourse hall!)
    mb.add_box(x0, x0 + 0.6, y_s, y_s + 3.6, 4.95, 12.6, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_box(x0, x0 + 0.6, y_n - 6.0, y_n, 4.95, 11.2, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_curtain_wall((x0, y_n - 6.0), (x0, y_s + 3.6), 5.05, 9.6, 4, 2, UV_CONC_SEAT,
                        detail=detail, glass_mat=cg_mat, system="curtain_wall")
    mb.add_quad((x0 - 0.01, y_n, 9.6), (x0 - 0.01, y_s, 9.6), (x0 - 0.01, y_s, 12.8), (x0 - 0.01, y_n, 10.6), UV_GREEN_MTL, MAT_WALLS)
    # East end wall (x = x1, 9" curtain wall opening straight into real 3D concourse hall!)
    mb.add_box(x1 - 0.6, x1, y_s, y_s + 3.6, 4.95, 12.6, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_box(x1 - 0.6, x1, y_n - 6.0, y_n, 4.95, 11.2, UV_GREEN_MTL, MAT_WALLS, skip_top=True)
    mb.add_curtain_wall((x1, y_s + 3.6), (x1, y_n - 6.0), 5.05, 9.6, 4, 2, UV_CONC_SEAT,
                        detail=detail, glass_mat=cg_mat, system="curtain_wall")
    mb.add_quad((x1 + 0.01, y_s, 9.6), (x1 + 0.01, y_n, 9.6), (x1 + 0.01, y_n, 10.6), (x1 + 0.01, y_s, 12.8), UV_GREEN_MTL, MAT_WALLS)
    # West end-wall stair exit door & louver on Level 1 + scuppers
    mb.add_personnel_door((x0 - 0.02, -42.45), (0, -1), detail)
    mb.add_recessed_door((x0 - 0.02, -46.0), (x0 - 0.02, -49.6), 2.4, 4.0, UV_LOUVER, MAT_WALLS, detail=detail)
    mb.add_scupper_downpipe(x0, -39.0, 10.6, 0.05, (-1, 0), detail=detail)
    mb.add_scupper_downpipe(x1, -39.0, 10.6, 0.05, (1, 0), detail=detail)

    # 3. South Airside Facade (z = 4.95..11.8m): 11 EQUAL 28'-0" (8.534 m) STRUCTURAL BAYS ON plan GRIDS 55..44!
    n_bays = 11
    bay_rooms = [
        UV_CONC_GATE,   # Bay 0 (55-54): Gate 1 portal & holdroom
        UV_CONC_SEAT,   # Bay 1 (54-53): Open holdroom seating
        UV_CONC_GATE,   # Bay 2 (53-52): Gate 2 portal & holdroom
        UV_CONC_SEAT,   # Bay 3 (52-51): Open holdroom seating
        UV_CONC_CENT,   # Bay 4 (51-50): Central security exit walkway
        UV_CONC_CENT,   # Bay 5 (50-49): Central concourse open hall
        UV_CONC_CAFE,   # Bay 6 (49-48): Rendezvous Bar & Grill
        UV_CONC_CAFE,   # Bay 7 (48-47): Rendezvous dining & seating
        UV_CONC_GATE,   # Bay 8 (47-46): Gate 3 holdroom (unbridged in 2024)
        UV_CONC_SEAT,   # Bay 9 (46-45): East holdroom seating
        UV_CONC_GATE,   # Bay 10 (45-44): East end bay (Gate 4 exits East end wall)
    ]
    clerestory_rooms = [UV_GLASS_SKY] * n_bays
    # Continuous white steel spandrel/sill beam along z = 4.85..5.28m (aligned to plan 16'-8" / 5.08m Level 2 Gate floor!)
    mb.add_box(x0 - 0.1, x1 + 0.1, y_s - 0.35, y_s + 0.25, 4.85, 5.28, UV_WHITE_ALU, MAT_WALLS)

    for bi in range(n_bays):
        bx0 = CONC_GRID_X[bi]
        bx1 = CONC_GRID_X[bi + 1]
        # Main Level 2 curtain wall strictly between adjacent piers (4 equal mullion modules = 1.83m o.c.)!
        mb.add_curtain_wall((bx0 + 0.55, y_s - 0.02), (bx1 - 0.55, y_s - 0.02), 5.28, 9.10,
                            4, 2, bay_rooms[bi], detail=detail, glass_mat=cg_mat, system="curtain_wall")
        # Upper Clerestory Ribbon Window Bay aligned 1:1 to exact same Grid 55..44 bays & 4-module rhythm!
        mb.add_curtain_wall((bx0 + 0.15, y_s - 0.02), (bx1 - 0.15, y_s - 0.02), 9.75, 11.75,
                            4, 2, clerestory_rooms[bi], detail=detail, glass_mat=cg_mat, system="curtain_wall")

    # 12 Structural Pier Lines (Grids 55..44): 10 Interior V-Strut Piers (54..45) + 2 Corner Inward-Strut Piers (55 & 44)!
    # Exact curved sunshade canopy profile (shared by struts, outriggers & canopy so EVERY member meets a load-bearing support!)
    sh_y0, sh_y1 = y_s + 0.1, y_s - 3.35
    y_st_top = y_s - 2.60
    t_st = (y_st_top - sh_y0) / (sh_y1 - sh_y0)
    z_st_can = 9.05 + 0.55 * (t_st ** 1.8)  # exact canopy underside height at y_st_top (~9.405m!)

    strut_segs = 18 if detail == 0 else 8
    for pi, px in enumerate(CONC_GRID_X):
        is_west_end = (pi == 0)
        is_east_end = (pi == len(CONC_GRID_X) - 1)
        bw_bot, bw_top = 0.42, 1.18
        y_pf = y_s - 0.30
        y_pb = y_s + 0.25
        # Angled trapezoidal deep-evergreen pier clad directly over the Grid GG structural column!
        mb.add_quad((px - bw_bot, y_pf, 5.08), (px + bw_bot, y_pf, 5.08),
                    (px + bw_top, y_pf, 9.15), (px - bw_top, y_pf, 9.15), UV_GREEN_MTL, MAT_WALLS, 0.25, pi * 0.4)
        mb.add_quad((px - bw_bot, y_pb, 5.08), (px - bw_bot, y_pf, 5.08),
                    (px - bw_top, y_pf, 9.15), (px - bw_top, y_pb, 9.15), UV_GREEN_MTL, MAT_WALLS, 0.15)
        mb.add_quad((px + bw_bot, y_pf, 5.08), (px + bw_bot, y_pb, 5.08),
                    (px + bw_top, y_pb, 9.15), (px + bw_top, y_pf, 9.15), UV_GREEN_MTL, MAT_WALLS, 0.15)
        if detail <= 1:
            # Bottom bolted steel baseplate directly over the Level 1 CMU pilaster & sill beam!
            mb.add_box(px - 0.36, px + 0.36, y_s - 0.44, y_s - 0.14, 4.96, 5.26, UV_DARK_STEEL, MAT_ROOF)
            # Transverse steel canopy outrigger rib running from pier head (Grid GG) out to the canopy edge beam!
            mb.add_box(px - 0.12, px + 0.12, y_st_top, y_s - 0.05, 9.12, z_st_can + 0.08, UV_WHITE_ALU, MAT_WALLS)
            # Symmetric V-struts on interior Grids 54..45; single inward-leaning strut on West (55) & East (44) corner piers (plan / aptech_hero)!
            sgns = (1.0,) if is_west_end else ((-1.0,) if is_east_end else (-1.0, 1.0))
            for sgn in sgns:
                p_bot = Vector((px + sgn * 0.12, y_s - 0.34, 5.16))
                p_top = Vector((px + sgn * 1.38, y_st_top, z_st_can + 0.02))
                # Diagonal structural steel pipe strut embedded cleanly into BOTH baseplate & canopy underside edge beam!
                mb.add_cylinder(p_bot, p_top, 0.135, 0.12, strut_segs, UV_WHITE_ALU, MAT_WALLS)
                if detail == 0:
                    # Tapered welded clevis forks + concentric sleeves + pinned steel ear brackets at both ends!
                    mb.add_cylinder(p_bot, p_bot.lerp(p_top, 0.06), 0.165, 0.155, strut_segs, UV_DARK_STEEL, MAT_ROOF)
                    mb.add_cylinder(p_bot.lerp(p_top, 0.94), p_top, 0.148, 0.158, strut_segs, UV_DARK_STEEL, MAT_ROOF)
                    # Bolted canopy top flange plate + 4 corner bolt-head bosses
                    mb.add_box(p_top.x - 0.24, p_top.x + 0.24, y_st_top - 0.22, y_st_top + 0.22, z_st_can - 0.06, z_st_can + 0.04, UV_DARK_STEEL, MAT_ROOF)
                    for bdx in (-0.17, 0.17):
                        for bdy in (-0.15, 0.15):
                            mb.add_cylinder((p_top.x + bdx, y_st_top + bdy, z_st_can - 0.09), (p_top.x + bdx, y_st_top + bdy, z_st_can - 0.05), 0.022, 0.022, 6, UV_GALV, MAT_ROOF)

    # 4. Sweeping Curved White Airfoil Mid-Canopy / Sunshade along entire South Facade (smooth 20-seg curve at LOD0!)
    n_sh = 20 if detail == 0 else (6 if detail == 1 else 1)
    for i in range(n_sh):
        t0, t1 = i / n_sh, (i + 1) / n_sh
        ya = sh_y0 + (sh_y1 - sh_y0) * t0
        yb = sh_y0 + (sh_y1 - sh_y0) * t1
        za_b = 9.05 + 0.55 * (t0 ** 1.8)
        zb_b = 9.05 + 0.55 * (t1 ** 1.8)
        za_t = 9.75 - 0.12 * (t0 ** 1.5)
        zb_t = 9.75 - 0.12 * (t1 ** 1.5)
        mb.add_quad((x0 - 0.8, yb, zb_t), (x1 + 0.8, yb, zb_t), (x1 + 0.8, ya, za_t), (x0 - 0.8, ya, za_t), UV_WHITE_ALU, MAT_WALLS)
        mb.add_quad((x0 - 0.8, ya, za_b), (x1 + 0.8, ya, za_b), (x1 + 0.8, yb, zb_b), (x0 - 0.8, yb, zb_b), UV_WHITE_ALU, MAT_WALLS)
    mb.add_quad((x0 - 0.8, sh_y1, 9.60), (x1 + 0.8, sh_y1, 9.60), (x1 + 0.8, sh_y1, 9.68), (x0 - 0.8, sh_y1, 9.68), UV_WHITE_ALU, MAT_WALLS)
    # Continuous structural underside edge beam running along y_st_top carried by all 22 V-struts & 12 pier outriggers!
    if detail <= 1:
        mb.add_box(x0 - 0.72, x1 + 0.72, y_st_top - 0.14, y_st_top + 0.14, z_st_can - 0.05, z_st_can + 0.12, UV_WHITE_ALU, MAT_WALLS)

    # 5. THREE-ZONE CONCOURSE ROOF (EXACT survey ARCHITECTURE!):
    # 5a) North Recessed Flat Mechanical & Drainage Gutter Deck (ly = -43.6..-37.6, z = 10.60m!)
    mb.set_part("Concourse_North_Mech_Deck")
    mb.add_parapet_roof(x0, x1, y_mech_s, y_n, 10.60, ph=0.58, pw=0.42,
                        uv_outer=UV_WHITE_ALU, mat_outer=MAT_WALLS, uv_roof=UV_TPO, detail=detail, skip_sides=("S",))
    # 5 Diamond Tapered-Insulation Drainage Crickets running full length of the North mechanical gutter well!
    mb.add_diamond_crickets(x0 + 1.2, x1 - 1.2, 0.5 * (y_mech_s + y_n), 2.35, 10.60, n_diamonds=5, detail=detail)
    # Shadow-line step wall & metal flashing curb separating North mechanical gutter (10.60m) from Main sloped roof (11.05m)!
    mb.add_box(x0 + 0.3, x1 - 0.3, y_mech_s - 0.32, y_mech_s + 0.12, 10.55, 11.12, UV_GALV, MAT_ROOF)

    # 5b) Main Sloped Aviation-Wing TPO Membrane Roof (ly = -63.0..-43.6, sloping 11.05m north -> 12.70m south!)
    # Each of the 3 roof sections gets its own hash-derived UV offset so detail mottle NEVER aligns twice!
    n_roof_tiles = 3
    tile_dx = (x1 - x0 - 0.8) / n_roof_tiles
    for ti in range(n_roof_tiles):
        mb.set_part(f"Concourse_MainRoof_Tile_{ti}")
        tx0 = x0 + 0.4 + ti * tile_dx
        tx1 = tx0 + tile_dx
        mb.add_quad((tx0, y_s + 0.3, 12.70), (tx1, y_s + 0.3, 12.70),
                    (tx1, y_mech_s - 0.2, 11.05), (tx0, y_mech_s - 0.2, 11.05), UV_TPO, MAT_ROOF)
    # Two unique non-repeating lighter heat-welded TPO repair patches on Concourse main roof (design note Sec. 4!)
    if detail == 0:
        mb.set_part("Concourse_Repair_Patches")
        for rx0, rx1, ry0, ry1 in [(-22.5, -18.2, -54.0, -50.8), (11.0, 15.6, -49.2, -46.4)]:
            def _z_sl(y_val):
                f = (y_val - (y_s + 0.3)) / ((y_mech_s - 0.2) - (y_s + 0.3))
                return 12.70 + (11.05 - 12.70) * f + 0.012
            mb.add_quad((rx0, ry0, _z_sl(ry0)), (rx1, ry0, _z_sl(ry0)),
                        (rx1, ry1, _z_sl(ry1)), (rx0, ry1, _z_sl(ry1)), (0.62, 0.72, 0.78, 0.88), MAT_ROOF)
    mb.set_part("Concourse_Parapets_Overhang")
    # Crisp East & West sloped parapet walls + overhanging galvanized cap flashing + coping joints!
    mb.add_quad((x0 - 0.1, y_mech_s, 11.05), (x0 - 0.1, y_s - 2.0, 12.75), (x0 - 0.1, y_s - 2.0, 13.20), (x0 - 0.1, y_mech_s, 11.55), UV_WHITE_ALU, MAT_WALLS)
    mb.add_quad((x1 + 0.1, y_s - 2.0, 12.75), (x1 + 0.1, y_mech_s, 11.05), (x1 + 0.1, y_mech_s, 11.55), (x1 + 0.1, y_s - 2.0, 13.20), UV_WHITE_ALU, MAT_WALLS)
    if detail <= 1:
        # Overhanging galvanized parapet coping caps along West & East sloped concourse edges
        mb.add_quad((x0 - 0.18, y_mech_s, 11.58), (x0 + 0.45, y_mech_s, 11.58),
                    (x0 + 0.45, y_s - 2.0, 13.24), (x0 - 0.18, y_s - 2.0, 13.24), UV_GALV, MAT_ROOF)
        mb.add_quad((x1 - 0.45, y_mech_s, 11.58), (x1 + 0.18, y_mech_s, 11.58),
                    (x1 + 0.18, y_s - 2.0, 13.24), (x1 - 0.45, y_s - 2.0, 13.24), UV_GALV, MAT_ROOF)

    # 5c) Curved Standing-Seam White Airfoil Overhang along South Clerestory (smooth 18-seg curve at LOD0!)
    n_rc = 18 if detail == 0 else (5 if detail == 1 else 1)
    for i in range(n_rc):
        t0, t1 = i / n_rc, (i + 1) / n_rc
        ya = (y_s + 0.3) - 2.3 * t0
        yb = (y_s + 0.3) - 2.3 * t1
        za_t = 12.70 + 0.35 * math.sin(math.pi * 0.5 * t0)
        zb_t = 12.70 + 0.35 * math.sin(math.pi * 0.5 * t1)
        za_b = 11.75 + 1.12 * (t0 ** 1.4)
        zb_b = 11.75 + 1.12 * (t1 ** 1.4)
        mb.add_quad((x0 - 0.6, yb, zb_t), (x1 + 0.6, yb, zb_t), (x1 + 0.6, ya, za_t), (x0 - 0.6, ya, za_t), UV_STANDSEAM, MAT_ROOF)
        mb.add_quad((x0 - 0.6, ya, za_b), (x1 + 0.6, ya, za_b), (x1 + 0.6, yb, zb_b), (x0 - 0.6, yb, zb_b), UV_WHITE_ALU, MAT_WALLS)
    if detail == 0:
        # Real 3D standing-seam ribs across the curved south airfoil overhang (every 1.4m along 97m!)
        for sx in _frange(x0 + 0.5, x1 - 0.5, 1.45):
            mb.add_cylinder((sx, y_s + 0.3, 12.74), (sx, y_s - 1.95, 13.09), 0.032, 0.032, 4, UV_GALV, MAT_ROOF)
        # Galvanized eave gravel-stop trim & twin-bar tubular snow guards along south roof lip!
        mb.add_cylinder((x0 - 0.6, y_s - 2.02, 13.08), (x1 + 0.6, y_s - 2.02, 13.08), 0.055, 0.055, 5, UV_GALV, MAT_ROOF)
        mb.add_cylinder((x0 + 0.2, y_s - 1.15, 13.10), (x1 - 0.2, y_s - 1.15, 13.10), 0.035, 0.035, 5, UV_DARK_STEEL, MAT_ROOF)
        mb.add_cylinder((x0 + 0.2, y_s - 0.70, 13.04), (x1 - 0.2, y_s - 0.70, 13.04), 0.035, 0.035, 5, UV_DARK_STEEL, MAT_ROOF)

    # 6. Real 3D Internally-Illuminated Airside GATE Sign Cabinets (5.5" deep, returned frame, recessed lit face, steel hanger brackets!)
    #    & 6 Twin-Head Apron Floodlights w/ real recessed visor housings & 3D lens boxes!
    if detail <= 1:
        # 2.68m x 0.86m GATE sign cabinets -> inner face 2.576m x 0.756m = 3.41:1 matching 560x164 px 1:1!
        # Always-ON 24h internally illuminated cabinets via MAT_SIGN_LIT!
        for gx, g_uv in [(GATE1_X, UV_GATE_1), (GATE2_X, UV_GATE_2), (GATE3_X, UV_GATE_3), (CONC_BAY_CX[10], UV_GATE_4)]:
            mb.add_sign_cabinet((gx - 1.34, sh_y1 - 0.18), (gx + 1.34, sh_y1 - 0.18), 8.86, 9.72, g_uv,
                                depth=0.14, bezel_w=0.052, recess=0.030, bracket_len=0.18, n_brackets=2,
                                top_hang_z=9.62, detail=detail, face_mat=MAT_SIGN_LIT)
        for fx in (-43.0, -25.5, -8.0, 10.0, 27.5, 44.0):
            fy, fz = sh_y1 - 0.32, 9.66
            # Vertical steel mounting pedestal + baseplate bolted directly onto curved canopy top deck + crossbar yoke!
            mb.add_box(fx - 0.14, fx + 0.14, fy + 0.24, fy + 0.52, fz - 0.04, fz + 0.04, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((fx, fy + 0.38, fz), (fx, fy + 0.05, fz + 0.36), 0.055, 0.055, 6, UV_DARK_STEEL, MAT_ROOF)
            mb.add_box(fx - 0.52, fx + 0.52, fy, fy + 0.10, fz + 0.30, fz + 0.38, UV_DARK_STEEL, MAT_ROOF)
            for dx in (-0.36, 0.36):
                # 3D floodlight die-cast housing + recessed cutoff visor hood + 3D recessed lens block!
                mb.add_box(fx + dx - 0.25, fx + dx + 0.25, fy - 0.18, fy + 0.14, fz + 0.24, fz + 0.54, UV_DARK_STEEL, MAT_ROOF)
                if detail == 0:
                    # Top & side cutoff visor hood projecting 60mm past recessed lens!
                    mb.add_box(fx + dx - 0.25, fx + dx + 0.25, fy - 0.24, fy - 0.17, fz + 0.50, fz + 0.54, UV_DARK_STEEL, MAT_ROOF)
                    mb.add_box(fx + dx - 0.25, fx + dx + 0.25, fy - 0.24, fy - 0.17, fz + 0.24, fz + 0.28, UV_DARK_STEEL, MAT_ROOF)
                    mb.add_box(fx + dx - 0.25, fx + dx - 0.21, fy - 0.24, fy - 0.17, fz + 0.28, fz + 0.50, UV_DARK_STEEL, MAT_ROOF)
                    mb.add_box(fx + dx + 0.21, fx + dx + 0.25, fy - 0.24, fy - 0.17, fz + 0.28, fz + 0.50, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(fx + dx - 0.21, fx + dx + 0.21, fy - 0.20, fy - 0.16, fz + 0.28, fz + 0.50, UV_LIGHT_COOL, MAT_WALLS)


def build_concourse_interior(mb: MeshBuilder, detail: int = 0):
    """Bare-bones real 3D Level 2 Concourse Open Hall (< 1,000 tris in LOD0, simplified shell in LOD1, none in LOD2).
    Per design note project lead revision: pure architectural depth only (floor, back wall, sloped ceiling w/ staggered emissive
    linear LED slots, curved cedar wood-slat bulkheads, structural columns on plan grid). Zero new textures."""
    if detail >= 2:
        return  # LOD2 keeps painted emissive glazing only

    ix0, ix1 = -48.42, 48.42   # 96.84 m clear open hall length (meets inner face of West/East 1" IGU at +-48.424m!)
    iy_s, iy_n = -62.94, -43.65 # 19.29 m clear depth (meets inner face of South 1" IGU at -62.944m — zero floor/glass gap!)
    zf = 5.08                  # plan exact Level 2 Gate floor elevation (16'-8")
    zc_n, zc_s = 9.45, 11.72   # Sloped white acoustic ceiling (north -> south clerestory head at 11.75m!)

    def z_ceil(yv: float) -> float:
        f = (yv - iy_n) / (iy_s - iy_n)
        return zc_n + (zc_s - zc_n) * f

    mb.set_part("Concourse_Interior_Shell")
    # 1. Floor (terrazzo north walkway + holdroom carpet on MAT_INT_LIT -> 24/7 warm indirect floor bounce in MSFS 2024!)
    mb.add_quad((ix0, -49.5, zf), (ix1, -49.5, zf), (ix1, iy_n, zf), (ix0, iy_n, zf), UV_INT_FLOOR, MAT_INT_LIT, lock_normal=True)
    mb.add_quad((ix0, iy_s, zf), (ix1, iy_s, zf), (ix1, -49.5, zf), (ix0, -49.5, zf), UV_INT_FLOOR, MAT_INT_LIT, lock_normal=True)

    # 2. Back (North) Interior Wall (normal -Y facing south toward glazing -> 24/7 warm wall bounce!)
    mb.add_quad((ix0, iy_n, zf), (ix1, iy_n, zf), (ix1, iy_n, zc_n + 0.15), (ix0, iy_n, zc_n + 0.15), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)
    # West & East interior end-wall returns ONLY behind the solid southern green piers (x=+-47.88, inside 0.6m pier)
    # & above end-wall windows (z=9.6..zc) so the 4-pane West & East end-wall windows remain completely open!
    zc_w = z_ceil(-59.4)
    # West inner wall returns (normal +X into hall)
    mb.add_quad((-47.88, iy_s, zf), (-47.88, -59.4, zf), (-47.88, -59.4, zc_w), (-47.88, iy_s, zc_s), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)
    mb.add_quad((ix0, -59.4, 9.60), (ix0, iy_n, 9.60), (ix0, iy_n, zc_n + 0.15), (ix0, -59.4, zc_w), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)
    # East inner wall returns (normal -X into hall)
    mb.add_quad((47.88, -59.4, zf), (47.88, iy_s, zf), (47.88, iy_s, zc_s), (47.88, -59.4, zc_w), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)
    mb.add_quad((ix1, iy_n, 9.60), (ix1, -59.4, 9.60), (ix1, -59.4, zc_w), (ix1, iy_n, zc_n + 0.15), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)

    # 3. Sloped White Acoustic Ceiling (normal -Z downward & slightly -Y southward -> 24/7 warm ceiling bounce!)
    mb.add_quad((ix0, iy_n, zc_n), (ix1, iy_n, zc_n), (ix1, iy_s, zc_s), (ix0, iy_s, zc_s), UV_INT_CEIL, MAT_INT_LIT, lock_normal=True)

    # 4. Smooth Curved Warm Cedar Wood-Slat Bulkheads (12 smooth curve segments at LOD0, 4 at LOD1 -> 24/7 warm cedar uplight!)
    mb.set_part("Concourse_Interior_Cedar")
    n_cb = 12 if detail == 0 else 4
    # South curved cedar bulkhead above south window head (smooth parametric curve from -62.94 to -59.25)
    s_prof = []
    for k in range(n_cb + 1):
        t = k / n_cb
        yc = -62.94 + (-59.25 - (-62.94)) * t
        zc = 9.10 - 0.10 * math.sin(math.pi * t) + 0.64 * (t ** 1.65)
        s_prof.append((yc, zc))
    for i in range(len(s_prof) - 1):
        y0, z0 = s_prof[i]
        y1, z1 = s_prof[i + 1]
        mb.add_quad((ix0, y1, z1), (ix1, y1, z1), (ix1, y0, z0), (ix0, y0, z0), UV_INT_CEDAR, MAT_INT_LIT, lock_normal=True)
    # North curved cedar bulkhead along back walkway (smooth parametric curve from -43.65 to -48.65)
    n_prof = []
    for k in range(n_cb + 1):
        t = k / n_cb
        yc = -43.65 + (-48.65 - (-43.65)) * t
        zc = 9.05 - 0.42 * math.sin(math.pi * t) + 0.22 * (t ** 1.4)
        n_prof.append((yc, zc))
    for i in range(len(n_prof) - 1):
        y0, z0 = n_prof[i]
        y1, z1 = n_prof[i + 1]
        mb.add_quad((ix0, y0, z0), (ix1, y0, z0), (ix1, y1, z1), (ix0, y1, z1), UV_INT_CEDAR, MAT_INT_LIT, lock_normal=True)

    # 5. Recessed Linear Warm-Neutral LED Ceiling Luminaires (3D recessed troffer housings, 0.32m wide):
    # Two clean longitudinal fixture rows per plan structural bay across ALL 11 bays (66 luminaires total):
    #   - West row (CONC_GRID_X[bi] + 2.13m): ALWAYS ON 24/7 on the ModelLib (UV_LIGHT_WARM, MAT_INT_LIT, 420 cd/m^2!)
    #   - East row (CONC_GRID_X[bi] + 6.40m): SCHEDULED via companion SimObject `Interior_Half` (hidden 02:00-04:00);
    #     ModelLib keeps a DARK charcoal off-state recessed trough (UV_DARK_STEEL, MAT_ROOF) underneath so when
    #     `Interior_Half` hides at 02:00-04:00, every alternate ceiling row goes cleanly and unmistakably DARK!
    mb.set_part("Concourse_Interior_LEDs")
    if detail == 0:
        rows_spec = [
            (-58.6, -55.2),
            (-54.4, -51.0),
            (-50.2, -46.8),
        ]
        for y_a, y_b in rows_spec:
            za, zb = z_ceil(y_a) - 0.060, z_ceil(y_b) - 0.060
            for bi in range(11):
                # West column (ALWAYS ON 24/7)
                bx_on = CONC_GRID_X[bi] + 2.13
                _add_sloped_tunnel(mb, Vector((bx_on, y_a, 0.0)), Vector((bx_on, y_b, 0.0)),
                                   0.32, za, zb, 0.060, UV_WHITE_ALU, MAT_WALLS,
                                   uv_top=UV_WHITE_ALU, mat_top=MAT_WALLS, uv_bot=UV_LIGHT_WARM, mat_bot=MAT_INT_LIT)
                # East column (SCHEDULED off 02:00-04:00: dark unlit housing on ModelLib, lit diffuser in SimObject!)
                bx_sch = CONC_GRID_X[bi] + 6.40
                _add_sloped_tunnel(mb, Vector((bx_sch, y_a, 0.0)), Vector((bx_sch, y_b, 0.0)),
                                   0.32, za, zb, 0.060, UV_WHITE_ALU, MAT_WALLS,
                                   uv_top=UV_WHITE_ALU, mat_top=MAT_WALLS, uv_bot=UV_DARK_STEEL, mat_bot=MAT_ROOF)
    else:
        # LOD1 simplified ceiling strips (West column always lit, East column dark off-state housing)
        za, zb = z_ceil(-57.0) - 0.04, z_ceil(-49.0) - 0.04
        for bi in range(11):
            bx_on = CONC_GRID_X[bi] + 2.13
            mb.add_quad((bx_on - 0.16, -49.0, zb), (bx_on + 0.16, -49.0, zb),
                        (bx_on + 0.16, -57.0, za), (bx_on - 0.16, -57.0, za), UV_LIGHT_WARM, MAT_INT_LIT, lock_normal=True)
            bx_sch = CONC_GRID_X[bi] + 6.40
            mb.add_quad((bx_sch - 0.16, -49.0, zb), (bx_sch + 0.16, -49.0, zb),
                        (bx_sch + 0.16, -57.0, za), (bx_sch - 0.16, -57.0, za), UV_DARK_STEEL, MAT_ROOF, lock_normal=True)

    # 6. TRUE ARCHITECTURAL STRUCTURAL FRAME ON plan GRID (Grids 55..44 x GG & EE!):
    # Every column runs continuously from Level 1 ground (z=0.0m) through Level 2 (z=5.08m) straight up into the
    # longitudinal collector beams & transverse sloped roof girders (ZERO floating props, ZERO stopping short!).
    mb.set_part("Concourse_Interior_Frame")
    c_segs = 20 if detail == 0 else 8
    y_gg = CONC_GRID_GG_Y   # -62.46 m: directly behind exterior evergreen piers on Grid GG!
    y_ee = CONC_GRID_EE_Y   # -45.70 m: exact 55'-0" (16.764 m) north of GG along north terrazzo walkway!
    zc_gg = z_ceil(y_gg)    # ~11.66 m at Grid GG roof girder seat
    zc_ee = z_ceil(y_ee)    # ~9.69 m at Grid EE roof girder seat

    # 6a. Two Continuous Longitudinal Structural Collector / Spandrel Girders (tying all 12 column bays E-W!)
    mb.add_box(CONC_GRID_X[0] - 0.4, CONC_GRID_X[-1] + 0.4, y_gg - 0.30, y_gg + 0.28, 9.10, 9.64, UV_WHITE_ALU, MAT_WALLS)
    mb.add_box(CONC_GRID_X[0] - 0.4, CONC_GRID_X[-1] + 0.4, y_ee - 0.30, y_ee + 0.30, 8.95, zc_ee, UV_WHITE_ALU, MAT_WALLS)

    # 6b. 12 Continuous Vertical Structural Columns on BOTH Grid GG & Grid EE + 12 Transverse Roof Girders + Smooth Arched Clerestory Ribs!
    for pi, px in enumerate(CONC_GRID_X):
        is_end = (pi == 0 or pi == len(CONC_GRID_X) - 1)
        mb.add_cylinder((px, y_gg, 0.0), (px, y_gg, 9.15), 0.36, 0.36, c_segs, UV_WHITE_ALU, MAT_WALLS, cap_ends=False)
        mb.add_cylinder((px, y_gg, 9.15), (px, y_gg, zc_gg), 0.30, 0.30, c_segs if detail == 0 else 8, UV_WHITE_ALU, MAT_WALLS, cap_ends=False)
        if detail == 0:
            # Stainless-steel base kick-rings at Level 2 floor & ceiling capital collars on both GG & EE columns!
            mb.add_cylinder((px, y_gg, zf), (px, y_gg, zf + 0.22), 0.385, 0.385, c_segs, UV_GALV, MAT_ROOF, cap_ends=False)
            mb.add_cylinder((px, y_ee, 0.0), (px, y_ee, zc_ee), 0.33, 0.33, c_segs, UV_WHITE_ALU, MAT_WALLS, cap_ends=False)
            mb.add_cylinder((px, y_ee, zf), (px, y_ee, zf + 0.22), 0.355, 0.355, c_segs, UV_GALV, MAT_ROOF, cap_ends=False)
            # Transverse N-S Sloped Structural Roof Girder spanning Grid EE -> Grid GG directly under the sloped ceiling!
            _add_sloped_tunnel(mb, Vector((px, iy_n, 0.0)), Vector((px, y_gg, 0.0)),
                               0.34, z_ceil(iy_n) - 0.34, zc_gg - 0.34, 0.36, UV_WHITE_ALU, MAT_WALLS,
                               uv_top=UV_WHITE_ALU, mat_top=MAT_WALLS, uv_bot=UV_WHITE_ALU, mat_bot=MAT_WALLS)
            # Smooth 12-segment Sweeping Arched Clerestory Ceiling Rib on interior Grids 54..45
            if not is_end:
                n_arch = 12
                rib_pts = []
                for ak in range(n_arch + 1):
                    t = ak / n_arch
                    ry = -58.20 + (y_gg - (-58.20)) * t
                    rz = z_ceil(ry) - 0.14 - 0.62 * math.sin(math.pi * t) - 0.08 * t
                    rib_pts.append((ry, rz))
                for ri in range(len(rib_pts) - 1):
                    ry0, rz0 = rib_pts[ri]
                    ry1, rz1 = rib_pts[ri + 1]
                    _add_sloped_tunnel(mb, Vector((px, ry0, 0.0)), Vector((px, ry1, 0.0)),
                                       0.24, rz0 - 0.22, rz1 - 0.22, 0.24, UV_WHITE_ALU, MAT_WALLS,
                                       uv_top=UV_WHITE_ALU, mat_top=MAT_WALLS, uv_bot=UV_WHITE_ALU, mat_bot=MAT_WALLS)
        elif detail == 1:
            mb.add_cylinder((px, y_ee, 0.0), (px, y_ee, zc_ee), 0.33, 0.33, 8, UV_WHITE_ALU, MAT_WALLS, cap_ends=False)
            _add_sloped_tunnel(mb, Vector((px, iy_n, 0.0)), Vector((px, y_gg, 0.0)),
                               0.34, z_ceil(iy_n) - 0.34, zc_gg - 0.34, 0.36, UV_WHITE_ALU, MAT_WALLS,
                               uv_top=UV_WHITE_ALU, mat_top=MAT_WALLS, uv_bot=UV_WHITE_ALU, mat_bot=MAT_WALLS)


def _add_rot_box(mb: MeshBuilder, cx, cy, lx0, lx1, ly0, ly1, z0, z1, yaw, uv, mat_idx):
    """Helper: rotated local box around (cx, cy) by yaw_rad."""
    ca, sa = math.cos(yaw), math.sin(yaw)
    def xform(x, y):
        return Vector((cx + x * ca - y * sa, cy + x * sa + y * ca, 0.0))
    p0 = xform(lx0, 0.5 * (ly0 + ly1))
    p1 = xform(lx1, 0.5 * (ly0 + ly1))
    _add_oriented_box(mb, p0, p1, abs(ly1 - ly0), z0, z1, uv, mat_idx)


def build_concourse_furniture(mb: MeshBuilder, detail: int = 0):
    """Reference-matched Level 2 concourse furniture (LOD0 full detail, LOD1 simplified blocks, LOD2 none).

    Photo provenance (logged in the notes):
    - Back-to-back charcoal tandem beam seating w/ cast aluminum loop armrests & V-legs:- Brushed stainless-steel walkway stanchion dividers along carpet/terrazzo border:- Gate boarding podiums, counter risers & wall/stand FIDS displays:, plan
    - Rendezvous Bar & Grill cedar counter, bistro dining tables/chairs & backlit menu boards:, 1/PC102
    - Suspended round copper/warm-lit drum pendant lamps along north walkway:- Cylindrical waste/recycling bins:- Suspended bilingual overhead wayfinding signs, walkway benches & vending kiosks:"""
    if detail >= 2:
        return

    zf = 5.08  # plan exact Level 2 Gate floor elevation

    def add_rot_box(cx, cy, lx0, lx1, ly0, ly1, z0, z1, yaw, uv, mat_idx):
        _add_rot_box(mb, cx, cy, lx0, lx1, ly0, ly1, z0, z1, yaw, uv, mat_idx)

    # 1. BACK-TO-BACK CHARCOAL LEATHER BEAM-MOUNTED TANDEM SEATING
    def add_tandem_seat_bank(cx: float, cy: float, n_seats: int = 5, yaw: float = 0.0, double_sided: bool = True):
        """Yaw=0 runs along Y (seats face +X / -X); yaw=pi/2 runs along X (seats face +Y / -Y)."""
        pitch = 0.62
        total_len = n_seats * pitch
        if detail == 1:
            # LOD1: clean simplified block representation (2 boxes per bank)
            w_tot = 1.28 if double_sided else 0.64
            add_rot_box(cx, cy, -w_tot * 0.5, w_tot * 0.5, -total_len * 0.5, total_len * 0.5,
                        zf + 0.14, zf + 0.48, yaw, UV_DARK_STEEL, MAT_ROOF)
            add_rot_box(cx, cy, -0.18 if double_sided else -0.28, 0.18 if double_sided else -0.10,
                        -total_len * 0.5, total_len * 0.5, zf + 0.48, zf + 0.92, yaw, UV_DARK_STEEL, MAT_ROOF)
            return

        ca, sa = math.cos(yaw), math.sin(yaw)
        def pt(lx, ly, lz):
            return Vector((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, zf + lz))

        # Continuous tubular steel horizontal support beam(s) + sculpted aluminum V-leg frames!
        sides = (-1.0, 1.0) if double_sided else (1.0,)
        for sd in sides:
            bx = sd * 0.28
            mb.add_cylinder(pt(bx, -total_len * 0.47, 0.34), pt(bx, total_len * 0.47, 0.34), 0.036, 0.036, 6, UV_GALV, MAT_ROOF)
        # Cast aluminum inverted-V legs at ends + midpoint
        leg_ys = (-total_len * 0.42, 0.0, total_len * 0.42) if n_seats >= 5 else (-total_len * 0.38, total_len * 0.38)
        for ly in leg_ys:
            if double_sided:
                mb.add_cylinder(pt(-0.52, ly, 0.0), pt(-0.22, ly, 0.36), 0.030, 0.026, 6, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(0.52, ly, 0.0), pt(0.22, ly, 0.36), 0.030, 0.026, 6, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(-0.34, ly, 0.34), pt(0.34, ly, 0.34), 0.028, 0.028, 6, UV_GALV, MAT_ROOF)
            else:
                mb.add_cylinder(pt(-0.14, ly, 0.0), pt(0.20, ly, 0.36), 0.030, 0.026, 6, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(0.54, ly, 0.0), pt(0.32, ly, 0.36), 0.030, 0.026, 6, UV_GALV, MAT_ROOF)

        # Individual ergonomic charcoal leather seat pans, reclining backs & cast-aluminum loop armrests!
        for sd in sides:
            for si in range(n_seats):
                sy = -total_len * 0.5 + (si + 0.5) * pitch
                # Seat pan (angled slightly backward)
                p_sf = pt(sd * 0.56, sy, 0.44)
                p_sb = pt(sd * 0.10, sy, 0.40)
                _add_oriented_box(mb, p_sb, p_sf, 0.52, zf + 0.39, zf + 0.46, UV_DARK_STEEL, MAT_ROOF)
                # Separate sculpted reclining backrest with gap above seat pan!
                p_bl = pt(sd * 0.13, sy, 0.48)
                p_bt = pt(sd * 0.04, sy, 0.90)
                mb.add_cylinder(pt(sd * 0.12, sy - 0.14, 0.42), pt(sd * 0.06, sy - 0.14, 0.78), 0.018, 0.016, 4, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(sd * 0.12, sy + 0.14, 0.42), pt(sd * 0.06, sy + 0.14, 0.78), 0.018, 0.016, 4, UV_GALV, MAT_ROOF)
                _add_oriented_box(mb, p_bl - Vector((ca * sd * 0.04, sa * sd * 0.04, 0.0)),
                                  p_bl + Vector((ca * sd * 0.04, sa * sd * 0.04, 0.0)), 0.50, zf + 0.49, zf + 0.90, UV_DARK_STEEL, MAT_ROOF)
            # Loop armrests between seats & at both ends
            for ai in range(n_seats + 1):
                ay = -total_len * 0.5 + ai * pitch
                mb.add_cylinder(pt(sd * 0.14, ay, 0.42), pt(sd * 0.22, ay, 0.62), 0.016, 0.016, 5, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(sd * 0.22, ay, 0.62), pt(sd * 0.50, ay, 0.60), 0.018, 0.016, 5, UV_GALV, MAT_ROOF)
                mb.add_cylinder(pt(sd * 0.50, ay, 0.60), pt(sd * 0.44, ay, 0.42), 0.016, 0.016, 5, UV_GALV, MAT_ROOF)

    mb.set_part("Concourse_Furniture_Seating")
    # Authentic holdroom tandem seating banks placed cleanly inside plan bays (NEVER colliding with columns or gates!)
    seat_banks = [
        # (cx, cy, n_seats, yaw, double_sided)
        (-44.4, -55.2, 5, 0.0, True),   # Bay 0 (Gate 1 west)
        (-40.4, -54.0, 4, 0.0, True),   # Bay 0 (Gate 1 east)
        (-35.8, -56.2, 6, 0.0, True),   # Bay 1 west
        (-32.2, -56.2, 6, 0.0, True),   # Bay 1 east
        (-27.4, -54.8, 5, 0.0, True),   # Bay 2 (Gate 2 west)
        (-23.2, -53.8, 4, 0.0, True),   # Bay 2 (Gate 2 east)
        (-18.8, -56.2, 6, 0.0, True),   # Bay 3 west
        (-15.2, -56.2, 6, 0.0, True),   # Bay 3 east
        (-10.2, -56.4, 6, 0.0, True),   # Bay 4 west
        (-6.6,  -56.4, 6, 0.0, True),   # Bay 4 east
        (0.0,   -60.2, 6, math.pi * 0.5, False),  # Bay 5 south window-facing bench (facing north)
        (8.6,   -57.4, 6, 0.0, True),   # Bay 6 south holdroom
        (16.6,  -57.4, 6, 0.0, True),   # Bay 7 south holdroom
        (23.8,  -55.6, 5, 0.0, True),   # Bay 8 (Gate 3 west)
        (27.4,  -54.2, 4, 0.0, True),   # Bay 8 (Gate 3 east)
        (32.4,  -56.2, 6, 0.0, True),   # Bay 9 west
        (35.8,  -56.2, 6, 0.0, True),   # Bay 9 east
        (40.4,  -54.0, 4, 0.0, True),   # Bay 10 (Gate 4 west)
        (44.2,  -55.2, 5, 0.0, True),   # Bay 10 (Gate 4 east)
    ]
    for cx, cy, ns, yaw, ds in seat_banks:
        add_tandem_seat_bank(cx, cy, n_seats=ns, yaw=yaw, double_sided=ds)

    # 2. GATE BOARDING PODIUMS + LIT FIDS DISPLAY SCREENS + WASTE BINS
    mb.set_part("Concourse_Furniture_Gates")
    gate_podiums = [
        (GATE1_X + 1.8, -58.8, True),   # Gate 1 (active lit screen!)
        (GATE2_X + 1.8, -58.8, True),   # Gate 2 (active lit screen!)
        (GATE3_X + 1.6, -58.8, False),  # Gate 3 (unbridged — standby screen)
        (CONC_BAY_CX[10] - 1.4, -58.8, True),  # Gate 4 (active lit screen!)
    ]
    for px, py, is_active in gate_podiums:
        # Two-tier laminate gate podium counter (2.1m wide x 0.82m deep x 1.12m tall)
        mb.add_box(px - 1.05, px + 1.05, py - 0.36, py + 0.36, zf, zf + 0.96, UV_WOOD_SOFF, MAT_MASONRY)
        mb.add_box(px - 1.10, px + 1.10, py - 0.42, py + 0.44, zf + 0.96, zf + 1.04, UV_WHITE_ALU, MAT_WALLS)
        mb.add_box(px - 0.72, px + 0.72, py + 0.14, py + 0.44, zf + 1.04, zf + 1.18, UV_DARK_STEEL, MAT_ROOF)
        if detail == 0:
            # Agent desk monitor + dark-steel freestanding FIDS gate departure monitor pillar beside podium!
            mb.add_box(px - 0.24, px + 0.24, py - 0.05, py + 0.02, zf + 1.12, zf + 1.42, UV_DARK_STEEL, MAT_ROOF)
            mb.add_box(px + 1.18, px + 1.56, py - 0.16, py + 0.16, zf, zf + 2.38, UV_DARK_STEEL, MAT_ROOF)
            # Lit FIDS departure display screen (24/7 always ON via MAT_SIGN_LIT at ~65 cd/m^2 on active gates, dark slate on Gate 3!)
            scr_uv = UV_CONC_GATE if is_active else UV_DARK_STEEL
            scr_mat = MAT_SIGN_LIT if is_active else MAT_ROOF
            mb.add_box(px + 1.02, px + 1.72, py + 0.16, py + 0.22, zf + 1.52, zf + 2.30, UV_DARK_STEEL, MAT_ROOF)
            mb.add_quad((px + 1.06, py + 0.225, zf + 1.56), (px + 1.68, py + 0.225, zf + 1.56),
                        (px + 1.68, py + 0.225, zf + 2.26), (px + 1.06, py + 0.225, zf + 2.26), scr_uv, scr_mat)
            mb.add_quad((px + 1.68, py - 0.17, zf + 1.56), (px + 1.06, py - 0.17, zf + 1.56),
                        (px + 1.06, py - 0.17, zf + 2.26), (px + 1.68, py - 0.17, zf + 2.26), scr_uv, scr_mat)
            # Cylindrical brushed/light-tan waste bin beside podium
            mb.add_cylinder((px - 1.48, py + 0.10, zf), (px - 1.48, py + 0.10, zf + 0.86), 0.24, 0.26, 12, UV_CONCRETE, MAT_ROOF)
            mb.add_cylinder((px - 1.48, py + 0.10, zf + 0.84), (px - 1.48, py + 0.10, zf + 0.90), 0.27, 0.27, 12, UV_DARK_STEEL, MAT_ROOF)

    # Wall/pier-mounted dark info TV monitors on alternate interior south piers (seen in
    if detail == 0:
        for pi in (1, 3, 7, 9):
            mx = CONC_GRID_X[pi]
            mb.add_box(mx - 0.42, mx + 0.42, -62.05, -61.96, zf + 2.15, zf + 2.68, UV_DARK_STEEL, MAT_ROOF)
            mb.add_quad((mx - 0.38, -61.95, zf + 2.19), (mx + 0.38, -61.95, zf + 2.19),
                        (mx + 0.38, -61.95, zf + 2.64), (mx - 0.38, -61.95, zf + 2.64), UV_CONC_GATE, MAT_SIGN_LIT)

    # 3. RENDEZVOUS BAR & GRILL / CONCESSIONS COUNTER, BISTRO TABLES & MENU BOARDS, 1/PC102!)
    mb.set_part("Concourse_Furniture_Cafe")
    # Cedar-clad L-shaped concessions/bar counter along north core wall (Bays 6 & 7: lx = +6.5..+17.5, ly = -46.8..-43.8)
    mb.add_box(6.5, 17.5, -46.6, -45.7, zf, zf + 1.08, UV_WOOD_SOFF, MAT_MASONRY)
    mb.add_box(6.4, 17.6, -46.72, -45.55, zf + 1.08, zf + 1.15, UV_DARK_STEEL, MAT_ROOF)
    mb.add_box(6.5, 7.4, -45.7, -43.8, zf, zf + 1.08, UV_WOOD_SOFF, MAT_MASONRY)
    mb.add_box(16.6, 17.5, -45.7, -43.8, zf, zf + 1.08, UV_WOOD_SOFF, MAT_MASONRY)
    # Back-bar espresso/display credenza & illuminated overhead menu boards on north wall!
    mb.add_box(7.6, 16.4, -44.3, -43.7, zf, zf + 0.96, UV_DARK_STEEL, MAT_ROOF)
    if detail == 0:
        for mx_m in (9.2, 11.4, 13.6, 15.6):
            mb.add_box(mx_m - 0.85, mx_m + 0.85, -43.82, -43.70, zf + 2.15, zf + 2.85, UV_DARK_STEEL, MAT_ROOF)
            mb.add_quad((mx_m - 0.80, -43.83, zf + 2.20), (mx_m + 0.80, -43.83, zf + 2.20),
                        (mx_m + 0.80, -43.83, zf + 2.80), (mx_m - 0.80, -43.83, zf + 2.80), UV_LIGHT_WARM, MAT_SIGN_LIT)
        # 5 Round Cafe Bistro Dining Tables + 15 Chairs in the concessions dining zone!
        bistro_pts = [(7.8, -49.2), (10.4, -50.4), (13.0, -49.2), (15.4, -50.6), (17.8, -49.0)]
        for tx, ty in bistro_pts:
            mb.add_cylinder((tx, ty, zf), (tx, ty, zf + 0.04), 0.28, 0.24, 10, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((tx, ty, zf + 0.04), (tx, ty, zf + 0.74), 0.045, 0.045, 8, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((tx, ty, zf + 0.74), (tx, ty, zf + 0.79), 0.44, 0.44, 14, UV_WOOD_SOFF, MAT_MASONRY)
            for ci_c in range(3):
                ang = ci_c * (2.0 * math.pi / 3.0) + 0.4
                cx_c, cy_c = tx + 0.66 * math.cos(ang), ty + 0.66 * math.sin(ang)
                mb.add_box(cx_c - 0.20, cx_c + 0.20, cy_c - 0.20, cy_c + 0.20, zf + 0.43, zf + 0.48, UV_DARK_STEEL, MAT_ROOF)
                # Backrest facing table center
                bx_c, by_c = cx_c + 0.17 * math.cos(ang), cy_c + 0.17 * math.sin(ang)
                mb.add_box(bx_c - 0.16, bx_c + 0.16, by_c - 0.16, by_c + 0.16, zf + 0.48, zf + 0.84, UV_DARK_STEEL, MAT_ROOF)
                mb.add_cylinder((cx_c, cy_c, zf), (cx_c, cy_c, zf + 0.44), 0.03, 0.03, 6, UV_GALV, MAT_ROOF)
        # Additional waste bins near security exit & cafe dining
        for bx_w, by_w in [(-3.4, -49.2), (4.6, -49.2), (19.6, -49.2), (-20.2, -49.2)]:
            mb.add_cylinder((bx_w, by_w, zf), (bx_w, by_w, zf + 0.86), 0.24, 0.26, 12, UV_CONCRETE, MAT_ROOF)
            mb.add_cylinder((bx_w, by_w, zf + 0.84), (bx_w, by_w, zf + 0.90), 0.27, 0.27, 12, UV_DARK_STEEL, MAT_ROOF)

    # 4. BRUSHED STAINLESS WALKWAY STANCHION DIVIDERS + DRUM PENDANTS + WAYFINDING SIGNS
    mb.set_part("Concourse_Furniture_Walkway")
    if detail == 0:
        # Stainless tubular handrail dividers along carpet/terrazzo edge (ly = -49.55), leaving open passages at gates/security/cafe!
        stanchion_runs = [(-44.0, -30.5), (-21.0, -5.0), (20.5, 38.0)]
        for sx0, sx1 in stanchion_runs:
            y_st = -49.55
            n_div = max(2, int((sx1 - sx0) / 1.95))
            dx_d = (sx1 - sx0) / n_div
            for di in range(n_div + 1):
                px_s = sx0 + di * dx_d
                mb.add_cylinder((px_s, y_st, zf), (px_s, y_st, zf + 1.02), 0.028, 0.028, 8, UV_GALV, MAT_ROOF)
                mb.add_cylinder((px_s, y_st, zf), (px_s, y_st, zf + 0.04), 0.085, 0.085, 8, UV_GALV, MAT_ROOF)
            mb.add_cylinder((sx0, y_st, zf + 1.00), (sx1, y_st, zf + 1.00), 0.032, 0.032, 8, UV_GALV, MAT_ROOF)
            mb.add_cylinder((sx0, y_st, zf + 0.22), (sx1, y_st, zf + 0.22), 0.022, 0.022, 6, UV_GALV, MAT_ROOF)

        # 8 Iconic Suspended Circular Copper-Rim Drum Pendant Lamps along North Walkway:
        # Even indices (0, 2, 4, 6) stay ALWAYS ON 24/7 via MAT_INT_LIT; odd indices (1, 3, 5, 7) keep dark
        # unlit off-state diffuser on ModelLib and are overlaid by SimObject `Interior_Half` (off 02:00-04:00)!
        for pi_idx, dx_p in enumerate((-34.0, -24.0, -14.0, -4.5, 6.5, 14.5, 24.5, 34.5)):
            py_p = -47.25
            mb.add_cylinder((dx_p, py_p, zf + 2.65), (dx_p, py_p, zf + 2.92), 0.62, 0.62, 18, UV_COPPER, MAT_ROOF)
            if pi_idx % 2 == 0:
                mb.add_cylinder((dx_p, py_p, zf + 2.62), (dx_p, py_p, zf + 2.66), 0.56, 0.56, 16, UV_LIGHT_WARM, MAT_INT_LIT)
            else:
                mb.add_cylinder((dx_p, py_p, zf + 2.62), (dx_p, py_p, zf + 2.66), 0.56, 0.56, 16, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((dx_p, py_p, zf + 2.92), (dx_p, py_p, 8.95), 0.016, 0.016, 5, UV_GALV, MAT_ROOF)

        # 4 Suspended Overhead Wayfinding Sign Cabinets hung beneath North Cedar Bulkhead (24/7 always ON via MAT_SIGN_LIT!)
        for sx_w, sw_w in [(-36.0, 3.6), (-16.0, 3.6), (0.0, 3.6), (22.0, 3.6)]:
            mb.add_sign_cabinet((sx_w - sw_w * 0.5, -46.85), (sx_w + sw_w * 0.5, -46.85), zf + 2.56, zf + 3.05,
                                UV_SIGN_WAY, depth=0.12, bezel_w=0.035, recess=0.020, bracket_len=0.0,
                                n_brackets=2, detail=0, frame_uv=UV_DARK_STEEL, frame_mat=MAT_ROOF, face_mat=MAT_SIGN_LIT)
            for hx_w in (sx_w - sw_w * 0.35, sx_w + sw_w * 0.35):
                mb.add_cylinder((hx_w, -46.91, zf + 3.04), (hx_w, -46.91, 8.85), 0.018, 0.018, 5, UV_GALV, MAT_ROOF)

        # 2 Curved Walkway Benches near Central Security Exit & 2 North-Wall Vending Kiosks
        for bx_b in (-2.2, 2.2):
            mb.add_box(bx_b - 0.85, bx_b + 0.85, -48.6, -47.95, zf + 0.40, zf + 0.48, UV_WOOD_SOFF, MAT_MASONRY)
            mb.add_box(bx_b - 0.78, bx_b - 0.68, -48.55, -48.0, zf, zf + 0.42, UV_GALV, MAT_ROOF)
            mb.add_box(bx_b + 0.68, bx_b + 0.78, -48.55, -48.0, zf, zf + 0.42, UV_GALV, MAT_ROOF)
        for kx_v in (-18.2, 21.8):
            mb.add_box(kx_v - 0.55, kx_v + 0.55, -44.45, -43.75, zf, zf + 1.92, UV_DARK_STEEL, MAT_ROOF)
            mb.add_quad((kx_v - 0.45, -44.46, zf + 0.55), (kx_v + 0.45, -44.46, zf + 0.55),
                        (kx_v + 0.45, -44.46, zf + 1.78), (kx_v - 0.45, -44.46, zf + 1.78), UV_LIGHT_COOL, MAT_SIGN_LIT)


def build_concourse_people(mb: MeshBuilder, detail: int = 0):
    """Modest number of static low-poly passengers & staff (26 figures, LOD0 ONLY, ~240-310 tris each).
    Generic muted clothing, NO faces/likenesses, NO logos; organically placed near lit active gates & cafe."""
    if detail != 0:
        return

    zf = 5.08  # plan exact Level 2 Gate floor elevation

    def add_rot_box(cx, cy, lx0, lx1, ly0, ly1, z0, z1, yaw, uv, mat_idx):
        _add_rot_box(mb, cx, cy, lx0, lx1, ly0, ly1, z0, z1, yaw, uv, mat_idx)

    mb.set_part("Concourse_People")
    # Muted wardrobe palette reusing existing matte atlas patches (zero new textures!)
    TOPS = [
        (UV_DARK_STEEL, MAT_ROOF),     # charcoal/navy jacket
        (UV_GREEN_MTL, MAT_WALLS),     # muted pine/forest coat
        (UV_SAGE_MTL, MAT_WALLS),      # muted slate-blue shirt/sweater
        (UV_BRICK, MAT_MASONRY),       # muted burgundy/rust sweater
        (UV_CONCRETE, MAT_ROOF),       # warm stone/oatmeal sweater
        (UV_CMU, MAT_MASONRY),         # dark slate blazer
    ]
    PANTS = [
        (UV_DARK_EPDM, MAT_ROOF),      # dark charcoal trousers
        (UV_CMU, MAT_MASONRY),         # dark slate denim
        (UV_DARK_STEEL, MAT_ROOF),     # black slacks
        (UV_STONE, MAT_MASONRY),       # muted khaki/gray pants
    ]
    SKIN_NEUTRAL = (UV_CONCRETE, MAT_ROOF)  # neutral featureless matte mannequin/architectural tone (no faces!)

    def add_person(x: float, y: float, yaw: float, pose: str = "stand", height_m: float = 1.74,
                   top_idx: int = 0, pant_idx: int = 0, has_bag: bool = False):
        """Low-poly static architectural human (~250 tris): faceted oval head (no face), torso, arms, legs, shoes, optional roller bag."""
        sc = height_m / 1.74
        top_uv, top_m = TOPS[top_idx % len(TOPS)]
        pnt_uv, pnt_m = PANTS[pant_idx % len(PANTS)]
        sk_uv, sk_m = SKIN_NEUTRAL
        ca, sa = math.cos(yaw), math.sin(yaw)

        def p(lx, ly, lz):
            return Vector((x + (lx * ca - ly * sa) * sc, y + (lx * sa + ly * ca) * sc, zf + lz * sc))

        if pose == "seated":
            # Seated cleanly on tandem seat pan (hip at zf+0.46, feet at zf+0.0)
            # Torso + shoulders (slight natural recline)
            mb.add_cylinder(p(-0.04, 0.0, 0.48), p(-0.09, 0.0, 0.96), 0.145, 0.175, 7, top_uv, top_m)
            # Neck + featureless oval head
            mb.add_cylinder(p(-0.08, 0.0, 0.96), p(-0.07, 0.0, 1.04), 0.055, 0.052, 6, sk_uv, sk_m)
            mb.add_cylinder(p(-0.06, 0.0, 1.04), p(-0.05, 0.0, 1.24), 0.092, 0.078, 7, sk_uv, sk_m)
            # Thighs forward + shins down to floor + shoes
            for side in (-0.095, 0.095):
                mb.add_cylinder(p(0.02, side, 0.50), p(0.38, side, 0.48), 0.072, 0.060, 6, pnt_uv, pnt_m)
                mb.add_cylinder(p(0.38, side, 0.48), p(0.40, side, 0.05), 0.058, 0.046, 6, pnt_uv, pnt_m)
                mb.add_cylinder(p(0.36, side, 0.04), p(0.52, side, 0.03), 0.048, 0.040, 5, UV_DARK_STEEL, MAT_ROOF)
                # Arms resting in lap / armrests
                mb.add_cylinder(p(-0.08, side * 1.9, 0.90), p(0.04, side * 2.1, 0.64), 0.048, 0.042, 5, top_uv, top_m)
                mb.add_cylinder(p(0.04, side * 2.1, 0.64), p(0.24, side * 1.4, 0.58), 0.040, 0.034, 5, top_uv, top_m)
        else:
            stride = 0.22 if pose == "walk" else 0.03
            arm_sw = 0.18 if pose == "walk" else 0.02
            # Standing / walking legs + shoes
            for sgn, side in [(-1.0, -0.095), (1.0, 0.095)]:
                dx_f = sgn * stride
                mb.add_cylinder(p(0.0, side, 0.88), p(dx_f * 0.5, side, 0.46), 0.072, 0.058, 6, pnt_uv, pnt_m)
                mb.add_cylinder(p(dx_f * 0.5, side, 0.46), p(dx_f, side, 0.05), 0.056, 0.044, 6, pnt_uv, pnt_m)
                mb.add_cylinder(p(dx_f - 0.04, side, 0.04), p(dx_f + 0.14, side, 0.03), 0.048, 0.040, 5, UV_DARK_STEEL, MAT_ROOF)
            # Pelvis + tapered jacket/torso
            mb.add_cylinder(p(0.0, 0.0, 0.84), p(0.0, 0.0, 1.42), 0.140, 0.180, 7, top_uv, top_m)
            # Neck + featureless oval head
            mb.add_cylinder(p(0.0, 0.0, 1.42), p(0.0, 0.0, 1.50), 0.055, 0.052, 6, sk_uv, sk_m)
            mb.add_cylinder(p(0.0, 0.0, 1.50), p(0.0, 0.0, 1.72), 0.092, 0.078, 7, sk_uv, sk_m)
            # Arms
            for sgn, side in [(-1.0, -0.20), (1.0, 0.20)]:
                ax = -sgn * arm_sw
                mb.add_cylinder(p(0.0, side, 1.38), p(ax * 0.5, side * 1.08, 1.08), 0.048, 0.042, 5, top_uv, top_m)
                mb.add_cylinder(p(ax * 0.5, side * 1.08, 1.08), p(ax, side * 1.05, 0.82), 0.040, 0.032, 5, top_uv, top_m)

        # Optional rolling carry-on suitcase beside/behind passenger!
        if has_bag:
            bx_b = -0.34 if pose == "walk" else (0.58 if pose == "seated" else 0.08)
            by_b = 0.34
            add_rot_box(x + (bx_b * ca - by_b * sa) * sc, y + (bx_b * sa + by_b * ca) * sc,
                        -0.12, 0.12, -0.19, 0.19, zf + 0.04, zf + 0.54, yaw, UV_DARK_STEEL, MAT_ROOF)
            # Telescoping handle
            mb.add_cylinder(p(bx_b, by_b - 0.06, 0.54), p(bx_b, by_b - 0.06, 0.90), 0.012, 0.012, 4, UV_GALV, MAT_ROOF)
            mb.add_cylinder(p(bx_b, by_b + 0.06, 0.54), p(bx_b, by_b + 0.06, 0.90), 0.012, 0.012, 4, UV_GALV, MAT_ROOF)

    # 24 Organically Placed Passengers & Airport Staff (heavier near active lit Gates 1, 2, 4 & Rendezvous cafe!)
    people_specs = [
        # --- Gate 1 (Bay 0, active): 1 staff + 2 short queue + 3 seated ---
        (GATE1_X + 1.75, -59.42,  1.57, "stand",  1.70, 0, 2, False),  # Gate 1 agent behind podium
        (GATE1_X + 1.55, -57.75, -1.50, "stand",  1.78, 1, 0, True),   # Queue passenger 1 w/ roller bag
        (GATE1_X + 1.90, -56.85, -1.65, "stand",  1.66, 3, 1, True),   # Queue passenger 2 w/ roller bag
        (-44.10, -56.10,  0.00, "seated", 1.74, 2, 0, True),           # Seated facing east
        (-44.70, -54.85,  3.14, "seated", 1.65, 4, 3, False),          # Seated facing west
        (-40.10, -54.60,  0.00, "seated", 1.80, 5, 1, False),          # Seated facing east
        # --- Bay 1: 1 seated + 1 walking ---
        (-35.50, -57.10,  0.00, "seated", 1.72, 3, 0, False),
        (-33.40, -47.90,  0.12, "walk",   1.76, 0, 1, True),           # Walking east along terrazzo
        # --- Gate 2 (Bay 2, active): 1 staff + 3 short queue + 2 seated ---
        (GATE2_X + 1.75, -59.42,  1.57, "stand",  1.68, 0, 2, False),  # Gate 2 agent behind podium
        (GATE2_X + 1.65, -57.70, -1.55, "stand",  1.81, 2, 0, True),   # Queue passenger 1
        (GATE2_X + 1.40, -56.75, -1.42, "stand",  1.64, 4, 2, False),  # Queue passenger 2
        (GATE2_X + 1.95, -55.90, -1.70, "stand",  1.75, 1, 3, True),   # Queue passenger 3
        (-27.10, -55.75,  0.00, "seated", 1.70, 5, 1, True),
        (-22.90, -53.50,  0.00, "seated", 1.77, 3, 0, False),
        # --- Bays 3–5 (Central / Security Exit): 1 seated + 3 walking ---
        (-15.50, -55.60,  3.14, "seated", 1.67, 1, 2, False),
        (-11.20, -47.30,  3.05, "walk",   1.79, 2, 1, True),           # Walking west toward Gate 2
        (-1.40,  -46.90, -0.35, "walk",   1.73, 0, 3, True),           # Exiting security heading east
        (1.60,   -47.80, -2.85, "walk",   1.66, 4, 0, True),           # Exiting security heading west
        # --- Bays 6–7 (Rendezvous Cafe): 1 staff + 2 diners + 1 seated holdroom ---
        (11.80,  -45.15, -1.57, "stand",  1.69, 5, 2, False),          # Cafe staff behind counter
        (10.80,  -49.90, -2.30, "seated", 1.72, 3, 1, False),          # Seated at bistro table
        (15.20,  -49.95,  0.60, "seated", 1.76, 1, 0, False),          # Seated at bistro table
        (8.90,   -56.80,  0.00, "seated", 1.74, 2, 3, True),           # Seated holdroom
        # --- Bays 8–10 (Gate 3 quiet + Gate 4 active): 2 seated + 1 standing + 1 walking ---
        (24.10,  -56.20,  0.00, "seated", 1.68, 4, 1, False),          # Quiet Gate 3
        (33.80,  -47.60,  0.05, "walk",   1.82, 0, 0, True),           # Walking east toward Gate 4
        (40.70,  -54.30,  0.00, "seated", 1.71, 3, 2, True),           # Gate 4 seated
        (42.20,  -57.65, -1.62, "stand",  1.75, 1, 0, True),           # Gate 4 standing near podium
    ]
    for px, py, yaw, pose, hm, ti, pi_c, bag in people_specs:
        add_person(px, py, yaw, pose=pose, height_m=hm, top_idx=ti, pant_idx=pi_c, has_bag=bag)


def build_gate_fixed_stubs(mb: MeshBuilder, detail: int = 0):
    """Glazed fixed links. ASO_Jetway owns the pivot, its shaft and the travelling cab."""
    # ASSUMED interface dimensions, checked against the stock MSFS 2024 bridge.
    floor = 5.08
    def link(x, start, pivot, bays):
        # Inset the end face inside the round housing, clear of the rotating arm.
        end = pivot + .86
        step = (end - start) / bays
        bottom = 4.64
        def level(t):
            return floor + (bottom - floor) * t
        def skin(width, offset, height, uv, mat):
            _add_sloped_tunnel(mb, Vector((x, start, 0)), Vector((x, end, 0)),
                               width, floor + offset, bottom + offset, height, uv, mat)
        if detail == 2:
            skin(2.55, 0, 2.82, UV_JB_STEEL, MAT_WALLS)
            return
        skin(2.62, 0, .30, UV_JB_STEEL, MAT_WALLS)
        skin(2.64, 2.56, .26, UV_WHITE_ALU, MAT_WALLS)
        for k in range(bays):
            y, z = start + k * step, level(k / bays)
            next_z = level((k + 1) / bays)
            for side in (-1, 1):
                sx = x + side * 1.235
                corners = [(sx, y, z+.28), (sx, y+step, next_z+.28),
                           (sx, y+step, next_z+2.58), (sx, y, z+2.58)]
                mb.add_quad(*(corners if side < 0 else corners[::-1]), UV_DOOR_GLASS, MAT_GLASS)
                frame = x + side * 1.265
                mb.add_box(frame-.055, frame+.055, y-.05, y+.05, z+.27, z+2.59,
                           UV_WHITE_ALU, MAT_WALLS)
                if detail == 0:
                    low, high = (.29, 2.57) if k % 2 else (2.57, .29)
                    mb.add_cylinder((frame, y, z+low), (frame, y+step, next_z+high),
                                    .065, .065, 4, UV_WHITE_ALU, MAT_WALLS, cap_ends=False)
        for y,z in ((start, floor), (end+.38, bottom+.38*(floor-bottom)/(start-end))):
            mb.add_box(x-1.34, x+1.34, y-.095, y+.095, z-.03, z+2.85,
                       UV_WHITE_ALU, MAT_WALLS, skip_bot=False)
        mb.add_box(x-1.25, x+1.25, end-.03, end+.33, bottom+.02, bottom+2.8,
                   UV_DARK_STEEL, MAT_ROOF, skip_bot=False)

    for name, x in (("Gate1_Stub", GATE1_X), ("Gate2_Stub", GATE2_X)):
        mb.set_part(name)
        link(x, -63.02, -67.50, 2)

    mb.set_part("Gate4_Fixed_Walkway")
    mb.add_box(48.32, 51.70, -40.8, -38.2, floor, floor+2.82,
               UV_JB_STEEL, MAT_WALLS, UV_TPO, MAT_ROOF, skip_bot=False)
    link(50.4, -40.81, -70.0, 12)
    if detail <= 1:
        for y, radius in ((-39.5, .35), (-54.3, .32)):
            round_post(mb, 50.4, y, ((-.35, radius), (floor, radius)),
                       48 if detail == 0 else 16, UV_DARK_STEEL)


def build_jet_bridge_moving(mb: MeshBuilder, rot_xy, cab_xy, detail: int = 0):
    """Optional standalone moving Passenger Boarding Bridge (rotunda drum, 3 telescoping tunnels, bogie, cab, stairs).
    Per design note: NOT exported in terminal LODs; built as a separate optional object (terminal/out/gltf-bridges/) & render preview."""
    mb.set_part(f"JetBridge_{rot_xy[0]:.1f}_{rot_xy[1]:.1f}")
    rx, ry = rot_xy
    cx, cy = cab_xy
    z_floor = 5.08
    z_ceil = 7.88

    # 1. Cylindrical Rotunda drum + top collar (sits on top of the fixed pier baked into the terminal!)
    r_segs = 16 if detail == 0 else (10 if detail == 1 else 6)
    mb.add_cylinder((rx, ry, z_floor - 0.1), (rx, ry, z_ceil + 0.15), 2.05, 2.05, r_segs, UV_WHITE_ALU, MAT_WALLS)
    if detail <= 1:
        mb.add_cylinder((rx, ry, z_ceil + 0.15), (rx, ry, z_ceil + 0.30), 2.14, 2.14, r_segs, UV_DARK_STEEL, MAT_ROOF)

    v_rot = Vector((rx, ry, 0.0))
    v_cab = Vector((cx, cy, 0.0))
    dv = v_cab - v_rot
    L = dv.length
    u_dir = dv / L
    u_right = Vector((u_dir.y, -u_dir.x, 0.0))

    # 2. Three Telescoping Corrugated-Steel Tunnel Sections + Overlap Weather-Hoods + Under-Tunnel GPU & PCAir Systems!
    # Slopes gently from plan 5.08m Gate rotunda floor down to narrowbody aircraft door sill (~3.85m)
    sec_specs = [
        (1.6, L * 0.36, 2.45, 2.75, 5.08, 4.66),
        (L * 0.34, L * 0.68, 2.68, 2.95, 4.66, 4.24),
        (L * 0.66, L - 2.3, 2.92, 3.15, 4.24, 3.85),
    ]
    if detail == 2:
        _add_sloped_tunnel(mb, v_rot + u_dir * 1.6, v_cab - u_dir * 2.0, 2.65, 4.65, 3.85, 2.95, UV_JB_STEEL, MAT_WALLS)
    else:
        for si_t, (d0, d1, w, h, zf0, zf1) in enumerate(sec_specs):
            _add_sloped_tunnel(mb, v_rot + u_dir * d0, v_rot + u_dir * d1, w, zf0, zf1, h, UV_JB_STEEL, MAT_WALLS)
            if detail == 0:
                # Dark rubber weather-hood trim collar at telescoping tunnel joints!
                if si_t > 0:
                    pj = v_rot + u_dir * (d0 + 0.15)
                    _add_oriented_box(mb, pj - u_dir * 0.18, pj + u_dir * 0.18, w + 0.14, zf0 - 0.04, zf0 + h + 0.08, UV_DARK_STEEL, MAT_ROOF)
                # Side inspection windows on tunnel C
                if d1 > L * 0.6:
                    pm = v_rot + u_dir * ((d0 + d1) * 0.5)
                    zm = 0.5 * (zf0 + zf1) + 1.45
                    for side in (-1.0, 1.0):
                        w_off = u_right * (side * (w * 0.5 + 0.03))
                        a = pm - u_dir * 0.9 + w_off
                        b = pm + u_dir * 0.9 + w_off
                        if side < 0:
                            a, b = b, a
                        mb.add_quad((a.x, a.y, zm - 0.45), (b.x, b.y, zm - 0.45),
                                    (b.x, b.y, zm + 0.45), (a.x, a.y, zm + 0.45), UV_CONC_SEAT, MAT_GLASS)
        # Under-tunnel 400Hz GPU cable carrier tray + yellow PCAir duct & stowage hose basket (LOD0!)
        if detail == 0:
            p_u0 = v_rot + u_dir * 2.2 - u_right * 0.75
            p_u1 = v_cab - u_dir * 3.0 - u_right * 0.75
            mb.add_cylinder((p_u0.x, p_u0.y, 4.35), (p_u1.x, p_u1.y, 3.55), 0.11, 0.11, 6, UV_DARK_STEEL, MAT_ROOF)
            # PCAir under-bridge blower unit + yellow coiled hose basket near bogie!
            p_pca = v_rot + u_dir * (L * 0.68) + u_right * 0.55
            _add_oriented_box(mb, p_pca - u_dir * 1.1, p_pca + u_dir * 1.1, 1.1, 3.05, 3.92, UV_GALV, MAT_ROOF)
            mb.add_cylinder((p_pca.x + u_dir.x * 0.8, p_pca.y + u_dir.y * 0.8, 3.25),
                            (p_pca.x + u_dir.x * 2.5, p_pca.y + u_dir.y * 2.5, 2.75), 0.18, 0.16, 7, UV_YELLOW, MAT_ROOF)

    # 3. Hydraulic Wheel Bogie + Dual Pneumatic Tires + Drive Motor Housing + Yellow Chocks (z=0.0!)
    pb = v_rot + u_dir * (L * 0.79)
    z_bog_top = 4.00
    if detail <= 1:
        _add_oriented_box(mb, pb - u_right * 1.9, pb + u_right * 1.9, 0.58, z_bog_top - 0.46, z_bog_top, UV_DARK_STEEL, MAT_ROOF)
        t_segs = 10 if detail == 0 else 6
        for side in (-1.0, 1.0):
            col_p = pb + u_right * (side * 1.65)
            mb.add_cylinder((col_p.x, col_p.y, 0.72), (col_p.x, col_p.y, z_bog_top - 0.2), 0.17, 0.19, t_segs, UV_WHITE_ALU, MAT_WALLS)
            w_in = col_p - u_right * 0.24
            w_out = col_p + u_right * 0.24
            mb.add_cylinder((w_in.x, w_in.y, 0.62), (w_out.x, w_out.y, 0.62), 0.62, 0.62, 14 if detail == 0 else 8, UV_RUBBER, MAT_ROOF)
            if detail == 0:
                mb.add_cylinder((w_in.x - u_right.x * 0.03, w_in.y - u_right.y * 0.03, 0.62),
                                (w_out.x + u_right.x * 0.03, w_out.y + u_right.y * 0.03, 0.62), 0.30, 0.30, 8, UV_GALV, MAT_ROOF)
                # Safety yellow wheel chocks resting on apron!
                ch_p = col_p + u_dir * 0.68
                _add_oriented_box(mb, ch_p - u_dir * 0.14, ch_p + u_dir * 0.14, 0.44, 0.0, 0.18, UV_YELLOW, MAT_ROOF)
        mb.add_cylinder((pb.x - u_right.x * 1.65, pb.y - u_right.y * 1.65, 0.62),
                        (pb.x + u_right.x * 1.65, pb.y + u_right.y * 1.65, 0.62), 0.14, 0.14, 6, UV_DARK_STEEL, MAT_ROOF)
        if detail == 0:
            # Central bogie electric drive-motor gearbox & safety yellow bumper frame!
            _add_oriented_box(mb, pb - u_dir * 0.55, pb + u_dir * 0.55, 1.35, 0.42, 1.15, UV_DARK_STEEL, MAT_ROOF)
            _add_oriented_box(mb, pb + u_dir * 0.55, pb + u_dir * 0.72, 2.2, 0.30, 0.52, UV_YELLOW, MAT_ROOF)
    else:
        mb.add_box(pb.x - 0.4, pb.x + 0.4, pb.y - 0.4, pb.y + 0.4, 0.0, z_bog_top, UV_DARK_STEEL, MAT_ROOF, skip_top=True)

    # 4. Pivoting Aircraft Cab + Pleated Accordion Canopy + Roof Beacon & Work Floodlight
    p_cab0 = v_cab - u_dir * 2.5
    p_cab1 = v_cab + u_dir * 0.6
    _add_oriented_box(mb, p_cab0, p_cab1, 3.1, 3.70, 6.85, UV_WHITE_ALU, MAT_WALLS, UV_TPO, MAT_ROOF)
    _add_oriented_box(mb, p_cab1, p_cab1 + u_dir * 1.25, 3.35, 3.55, 7.05, UV_RUBBER, MAT_ROOF, UV_RUBBER, MAT_ROOF)
    if detail == 0:
        _add_oriented_box(mb, p_cab1 + u_dir * 1.18, p_cab1 + u_dir * 1.30, 3.40, 3.50, 3.75, UV_YELLOW, MAT_ROOF)
        wp = p_cab0 + u_dir * 1.6 + u_right * 1.58
        mb.add_quad((wp.x - u_dir.x * 0.7, wp.y - u_dir.y * 0.7, 4.9),
                    (wp.x + u_dir.x * 0.7, wp.y + u_dir.y * 0.7, 4.9),
                    (wp.x + u_dir.x * 0.7, wp.y + u_dir.y * 0.7, 6.1),
                    (wp.x - u_dir.x * 0.7, wp.y - u_dir.y * 0.7, 6.1), UV_CONC_SEAT, MAT_GLASS)
        # Cab roof amber safety beacon & downward ramp worklight
        bc = v_cab - u_dir * 0.8
        mb.add_cylinder((bc.x, bc.y, 6.85), (bc.x, bc.y, 7.12), 0.11, 0.09, 8, UV_LIGHT_WARM, MAT_WALLS)
        wl = v_cab - u_dir * 1.0 - u_right * 1.35
        mb.add_box(wl.x - 0.16, wl.x + 0.16, wl.y - 0.16, wl.y + 0.16, 3.50, 3.70, UV_LIGHT_COOL, MAT_WALLS)

    # 5. Exterior Metal Service Stairs + Landing + Safety Yellow Handrails & Intermediate Stanchions
    if detail <= 1:
        st_top = v_cab - u_dir * 1.5 + u_right * 2.1
        _add_oriented_box(mb, st_top - u_dir * 0.9, st_top + u_dir * 0.9, 1.3, 3.60, 3.75, UV_DARK_STEEL, MAT_ROOF)
        st_bot = st_top - u_dir * 5.2
        _add_sloped_tunnel(mb, st_top - u_dir * 0.7, st_bot, 1.05, 3.55, 0.0, 0.22, UV_DARK_STEEL, MAT_ROOF)
        if detail == 0:
            for hs in (-0.48, 0.48):
                off = u_right * hs
                # Top & mid handrails
                mb.add_cylinder((st_top.x + off.x, st_top.y + off.y, 4.70), (st_bot.x + off.x, st_bot.y + off.y, 1.05), 0.04, 0.04, 5, UV_YELLOW, MAT_ROOF)
                mb.add_cylinder((st_top.x + off.x, st_top.y + off.y, 4.22), (st_bot.x + off.x, st_bot.y + off.y, 0.58), 0.025, 0.025, 4, UV_YELLOW, MAT_ROOF)
                # Vertical stanchions along stair run
                for sf in (0.0, 0.33, 0.67, 1.0):
                    ps = (st_top + off).lerp(st_bot + off, sf)
                    zs = 3.65 * (1.0 - sf)
                    mb.add_cylinder((ps.x, ps.y, zs), (ps.x, ps.y, zs + 1.05), 0.032, 0.032, 4, UV_YELLOW, MAT_ROOF)
            for si in range(12):
                f0 = si / 12.0
                ps = (st_top - u_dir * 0.7).lerp(st_bot, f0)
                zs = 3.65 * (1.0 - f0)
                _add_oriented_box(mb, ps, ps - u_dir * 0.38, 1.0, zs - 0.14, zs, UV_GALV, MAT_ROOF)


def build_roof_equipment(mb: MeshBuilder, detail: int = 0):
    """Exact survey Rooftop Equipment:
    - Concourse North Mechanical Gutter Deck: exact 4 RTU/ERV clusters (C1..C4) on curbs w/ ducts, sleepers,
      condensate lines, yellow gas pipe run, walkway pads, exhaust fans, plumbing vents, hatch & ladder.
    - East Condenser Platform: exact 2x6 (12) round-fan condensers + 1 large 3-fan chiller/RTU + pipe rack + walkway.
    - East FIS Hall: exact 4 units (E1..E4) + walkway pad network + yellow gas pipe + ladder from Stairwell Tower.
    - Central Connector: exact 2 east-edge square exhaust/ERV units + west roof hatch & ladder + walkway pad.
    - West Operations Wing: exact 3 units (W1..W3) + hatch & ladder + walkway pad.
    - Perimeter Lightning Protection System (copper air terminals + perimeter cable) & rooftop comms whip antennas."""
    if detail >= 2:
        return

    def add_rtu(cx, cy, z_base, sx, sy, sz, duct_dir=(0, -1), n_fans=2, cond_to=None, housing_uv=UV_GALV):
        mb.set_part(f"RTU_{cx:.1f}_{cy:.1f}_{z_base:.1f}")
        # Insulated steel roof curb + subtle drainage dirt streak apron trailing toward drainage!
        mb.add_box(cx - sx * 0.46, cx + sx * 0.46, cy - sy * 0.46, cy + sy * 0.46, z_base, z_base + 0.36, UV_DARK_STEEL, MAT_ROOF)
        mb.add_box(cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5, z_base + 0.36, z_base + sz, housing_uv, MAT_ROOF, UV_GALV, MAT_ROOF)
        # Coil intake louver grille on south & north faces
        mb.add_quad((cx - sx * 0.42, cy - sy * 0.51, z_base + 0.48), (cx + sx * 0.42, cy - sy * 0.51, z_base + 0.48),
                    (cx + sx * 0.42, cy - sy * 0.51, z_base + sz - 0.16), (cx - sx * 0.42, cy - sy * 0.51, z_base + sz - 0.16),
                    UV_COIL, MAT_ROOF)
        if detail == 0:
            # Top condenser fan shrouds
            for fi in range(n_fans):
                fx = cx + sx * (-0.30 + 0.60 * fi / max(n_fans - 1, 1)) if n_fans > 1 else cx
                mb.add_cylinder((fx, cy, z_base + sz), (fx, cy, z_base + sz + 0.26),
                                min(sx / max(n_fans, 1), sy) * 0.28, min(sx / max(n_fans, 1), sy) * 0.24, 8, UV_DARK_STEEL, MAT_ROOF)
            # Supply/return galvanized ductwork on grounded dark-steel sleepers
            dx, dy = duct_dir
            if dx != 0 or dy != 0:
                x_d0 = cx + dx * sx * 0.5
                x_d1 = cx + dx * (sx * 0.5 + 2.2) if dx != 0 else cx + 0.65
                y_d0 = cy + dy * sy * 0.5
                y_d1 = cy + dy * (sy * 0.5 + 2.2) if dy != 0 else cy + 0.65
                if x_d0 > x_d1:
                    x_d0, x_d1 = x_d1, x_d0
                if y_d0 > y_d1:
                    y_d0, y_d1 = y_d1, y_d0
                mb.add_box(x_d0, x_d1, y_d0, y_d1, z_base + 0.40, z_base + 0.98, UV_GALV, MAT_ROOF)
                for frac in (0.35, 0.85):
                    sx_c = x_d0 + (x_d1 - x_d0) * frac if dx != 0 else 0.5 * (x_d0 + x_d1)
                    sy_c = y_d0 + (y_d1 - y_d0) * frac if dy != 0 else 0.5 * (y_d0 + y_d1)
                    mb.add_box(sx_c - 0.14, sx_c + 0.14, sy_c - 0.14, sy_c + 0.14, z_base, z_base + 0.42, UV_DARK_STEEL, MAT_ROOF)
            # PVC / copper condensate drain pipe from unit down to nearest roof drain!
            if cond_to is not None:
                mb.add_pipe_run([(cx, cy - sy * 0.5), cond_to], z_base, 0.045, UV_GALV, MAT_ROOF, z_clear=0.14, detail=detail)

    # 1. SOUTH CONCOURSE NORTH MECHANICAL GUTTER DECK (z = 10.60m, ly = -43.6..-37.6)
    # Exact 4 unit clusters measured directly from zone2 & survey!
    add_rtu(-16.2, -39.9, 10.60, 2.8, 2.0, 1.48, duct_dir=(1, 0), n_fans=2, cond_to=(-9.8, -40.6))   # C1 west-center RTU
    add_rtu(23.9,  -40.4, 10.60, 3.6, 2.2, 1.65, duct_dir=(-1, 0), n_fans=2, cond_to=(28.0, -40.6))  # C2 east-center ERV
    add_rtu(29.4,  -40.4, 10.60, 4.2, 2.4, 1.88, duct_dir=(0, 1), n_fans=3, cond_to=(28.0, -40.6))   # C3 east-center large chiller
    add_rtu(36.7,  -40.9, 10.60, 2.5, 1.9, 1.38, duct_dir=(0, 1), n_fans=1, cond_to=(47.3, -40.6))   # C4 far-east white curb/unit
    # Linear exhaust/piping rack right east of C1 (visible in zone2 survey!)
    if detail == 0:
        mb.add_box(-11.8, -8.2, -40.4, -39.5, 10.85, 11.25, UV_GALV, MAT_ROOF)
        for sx in (-11.4, -9.8, -8.6):
            mb.add_box(sx - 0.14, sx + 0.14, -40.4, -39.5, 10.60, 10.88, UV_DARK_STEEL, MAT_ROOF)
    # Continuous dark rubber walkway pad along North Mechanical Gutter linking Stairwell -> C4 -> C3 -> C2 -> Hatch -> C1!
    mb.add_walkway_pad([(42.5, -42.4), (-18.5, -42.4)], 10.60, width=0.88, detail=detail)
    mb.add_walkway_pad([(-16.2, -42.4), (-16.2, -40.9)], 10.60, width=0.80, detail=detail)
    mb.add_walkway_pad([(23.9, -42.4), (23.9, -41.5)], 10.60, width=0.80, detail=detail)
    mb.add_walkway_pad([(29.4, -42.4), (29.4, -41.6)], 10.60, width=0.80, detail=detail)
    # Yellow natural gas supply pipe on sleepers running from East Mechanical riser along Concourse North Deck!
    mb.add_pipe_run([(42.0, -38.4), (36.7, -38.4), (29.4, -38.4), (23.9, -38.4), (-16.2, -38.4)],
                    10.60, 0.065, UV_YELLOW, MAT_ROOF, z_clear=0.30, detail=detail)

    # 2. EAST CONDENSER MECHANICAL PLATFORM (z = 6.60m, exact survey: 2x6 = 12 condensers + 1 large chiller!)
    for row_y in (-0.8, 0.8):
        for ci in range(6):
            cx = 30.8 + ci * 2.18
            mb.add_box(cx - 0.72, cx + 0.72, row_y - 0.54, row_y + 0.54, 6.60, 7.82, UV_COIL, MAT_ROOF, UV_GALV, MAT_ROOF)
            if detail == 0:
                mb.add_cylinder((cx, row_y, 7.82), (cx, row_y, 7.98), 0.42, 0.38, 8, UV_DARK_STEEL, MAT_ROOF)
    # Large 3-fan chiller/RTU east of the 2x6 condenser grid (measured lx=+48.2, ly=-0.2!)
    add_rtu(48.2, -0.2, 6.60, 5.6, 2.9, 1.95, duct_dir=(0, -1), n_fans=3, cond_to=(48.2, -5.2))
    # Refrigerant header rack + yellow gas line + walkway pad servicing all 12 condensers & chiller!
    mb.add_pipe_run([(30.0, 0.0), (43.2, 0.0), (45.2, 0.0)], 6.60, 0.075, UV_GALV, MAT_ROOF, z_clear=0.36, detail=detail)
    mb.add_walkway_pad([(29.5, -2.5), (52.5, -2.5)], 6.60, width=0.88, detail=detail)

    # 3. EAST FIS / BAGGAGE HALL ROOF (z = 6.20m — exact 4 survey units E1..E4 + walkway pads + yellow gas pipe!)
    add_rtu(22.2, -34.7, 6.20, 3.1, 1.8, 1.32, duct_dir=(1, 0), n_fans=2, cond_to=(26.8, -26.8), housing_uv=UV_WHITE_ALU)  # E1 SW unit
    add_rtu(17.7, -21.6, 6.20, 1.7, 1.4, 1.05, duct_dir=(0, -1), n_fans=1, cond_to=(13.0, -26.8), housing_uv=UV_WHITE_ALU) # E2 west unit
    add_rtu(55.4, -13.9, 6.20, 1.9, 1.5, 1.12, duct_dir=(0, -1), n_fans=1, cond_to=(58.5, -13.5), housing_uv=UV_WHITE_ALU) # E3 far-east unit
    add_rtu(37.3, -25.4, 6.20, 1.4, 1.3, 0.92, duct_dir=(0, 0),  n_fans=1, cond_to=(40.5, -26.8), housing_uv=UV_GALV)      # E4 mid-east exhaust
    # Walkway pads from East Stairwell Tower ladder (lx=41.4) to every East Hall unit & north to Condenser Platform!
    mb.add_walkway_pad([(40.6, -32.0), (22.2, -32.0), (17.7, -21.6)], 6.20, width=0.85, detail=detail)
    mb.add_walkway_pad([(40.6, -32.0), (40.6, -7.2)], 6.20, width=0.85, detail=detail)
    mb.add_walkway_pad([(40.6, -16.5), (55.4, -16.5)], 6.20, width=0.80, detail=detail)
    # Yellow gas pipe run feeding East Hall & rising up to Stairwell / Concourse!
    mb.add_pipe_run([(46.0, -6.8), (46.0, -29.2), (41.0, -29.2), (41.0, -35.8), (22.2, -35.8)],
                    6.20, 0.06, UV_YELLOW, MAT_ROOF, z_clear=0.26, detail=detail)

    # 4. CENTRAL SECURITY CONNECTOR ROOF (z = 9.80m — exact 2 east-edge square units + west hatch + walkway!)
    add_rtu(8.7, -31.0, 9.80, 1.65, 1.65, 1.05, duct_dir=(0, 0), n_fans=1, cond_to=(0.0, -30.8), housing_uv=UV_GALV)
    add_rtu(8.7, -34.4, 9.80, 1.65, 1.65, 1.05, duct_dir=(0, 0), n_fans=1, cond_to=(0.0, -30.8), housing_uv=UV_GALV)
    mb.add_walkway_pad([(-9.2, -28.5), (7.2, -28.5), (7.2, -34.4)], 9.80, width=0.82, detail=detail)

    # 5. WEST OPERATIONS WING ROOF (z = 5.80m — exact 3 survey units W1, W2, W3 + walkway pads!)
    add_rtu(-24.2, -5.2,  5.80, 1.85, 1.65, 1.15, duct_dir=(0, -1), n_fans=1, cond_to=(-23.4, -10.8), housing_uv=UV_WHITE_ALU) # W1
    add_rtu(-29.4, -8.4,  5.80, 1.30, 1.25, 0.90, duct_dir=(0, 0),  n_fans=1, cond_to=(-23.4, -10.8), housing_uv=UV_WHITE_ALU) # W2
    add_rtu(-28.4, -14.9, 5.80, 2.25, 1.85, 1.28, duct_dir=(1, 0),  n_fans=2, cond_to=(-23.4, -10.8), housing_uv=UV_WHITE_ALU) # W3
    mb.add_walkway_pad([(-15.5, -18.2), (-28.4, -18.2), (-28.4, -5.2), (-24.2, -5.2)], 5.80, width=0.82, detail=detail)

    # 6. Exhaust Fans, Plumbing Vents, Roof Access Hatches w/ Safety Guardrails, Steel Ladders, Comms & Lightning Protection!
    if detail == 0:
        # Spun-aluminum mushroom exhaust fans
        for fx, fy, fz in [
            (-41.0, -40.2, 10.60), (-27.5, -40.2, 10.60), (-3.0, -40.2, 10.60), (14.5, -40.2, 10.60), (43.5, -40.2, 10.60),
            (48.5, -33.5, 10.60), (26.0, -10.0, 6.20), (50.0, -22.0, 6.20), (-41.0, -0.5, 5.80), (-15.0, -8.0, 5.80),
        ]:
            mb.add_cylinder((fx, fy, fz), (fx, fy, fz + 0.52), 0.24, 0.24, 8, UV_GALV, MAT_ROOF)
            mb.add_cylinder((fx, fy, fz + 0.52), (fx, fy, fz + 0.78), 0.56, 0.38, 8, UV_GALV, MAT_ROOF)

        # Plumbing vent stacks (PVC/cast-iron vertical pipes w/ rubber boot flashing!)
        for vx, vy, vz in [
            (-35.0, -39.2, 10.60), (-21.0, -39.2, 10.60), (6.0, -39.2, 10.60), (33.5, -39.2, 10.60),
            (46.0, -35.0, 10.60), (15.5, -10.5, 6.20), (32.0, -18.0, 6.20), (-21.0, -14.0, 5.80),
        ]:
            mb.add_cylinder((vx, vy, vz), (vx, vy, vz + 0.14), 0.16, 0.08, 6, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((vx, vy, vz + 0.14), (vx, vy, vz + 0.85), 0.065, 0.065, 6, UV_DARK_STEEL, MAT_ROOF)

        # 4 Roof Access Hatches WITH Yellow OSHA Safety Guardrails!
        for hx, hy, hz in [(-3.5, -41.4, 10.60), (48.0, -35.8, 10.60), (-9.4, -28.5, 9.80), (-15.5, -17.5, 5.80)]:
            mb.add_box(hx - 0.75, hx + 0.75, hy - 0.65, hy + 0.65, hz, hz + 0.50, UV_GALV, MAT_ROOF)
            mb.add_box(hx - 0.85, hx + 0.85, hy - 0.75, hy + 0.75, hz + 0.50, hz + 0.62, UV_DARK_STEEL, MAT_ROOF)
            # Yellow safety handrail cage around 3 sides of hatch
            for cx_r, cy_r in [(hx - 1.05, hy - 0.95), (hx + 1.05, hy - 0.95), (hx + 1.05, hy + 0.95), (hx - 1.05, hy + 0.95)]:
                mb.add_cylinder((cx_r, cy_r, hz), (cx_r, cy_r, hz + 1.08), 0.032, 0.032, 5, UV_YELLOW, MAT_ROOF)
            for zr in (hz + 0.58, hz + 1.06):
                mb.add_cylinder((hx - 1.05, hy - 0.95, zr), (hx + 1.05, hy - 0.95, zr), 0.028, 0.028, 4, UV_YELLOW, MAT_ROOF)
                mb.add_cylinder((hx + 1.05, hy - 0.95, zr), (hx + 1.05, hy + 0.95, zr), 0.028, 0.028, 4, UV_YELLOW, MAT_ROOF)
                mb.add_cylinder((hx - 1.05, hy + 0.95, zr), (hx - 1.05, hy - 0.95, zr), 0.028, 0.028, 4, UV_YELLOW, MAT_ROOF)

        # Steel Roof Access Ladders bridging every major roof level step!
        mb.add_roof_ladder(41.4, -32.0, 6.20, 11.15, (-1, 0), detail=detail)  # East Hall -> Stairwell Tower
        mb.add_roof_ladder(-11.2, -28.5, 5.80, 10.35, (-1, 0), detail=detail) # West Corridor -> Central Connector
        mb.add_roof_ladder(40.6, -6.2, 6.20, 7.15, (0, -1), detail=detail)    # East Hall -> Condenser Platform

        # Small Airport Ops VHF / ADS-B Rooftop Whip Antennas & Weather Sensor Mast on Stairwell Tower (ASSUMED detail)
        for ax, ay, az, ah in [(52.6, -30.5, 11.15, 2.4), (51.4, -30.5, 11.15, 1.8), (47.5, -38.0, 11.18, 2.1)]:
            mb.add_cylinder((ax, ay, az), (ax, ay, az + ah), 0.028, 0.012, 5, UV_GALV, MAT_ROOF)
            mb.add_box(ax - 0.14, ax + 0.14, ay - 0.14, ay + 0.14, az, az + 0.16, UV_DARK_STEEL, MAT_ROOF)

        # Lightning Protection System: Copper Air-Terminal Rods (~every 12m) & Perimeter Braided Conductor Cable!
        lp_pts = (
            [(x, -37.8, 11.22) for x in _frange(-47.5, 47.5, 13.5)]
            + [(x, -64.8, 13.10) for x in _frange(-47.5, 47.5, 13.5)]
            + [(-5.8, 12.3, 18.22), (5.8, 12.3, 18.32), (-16.5, 12.3, 15.10), (16.5, 12.3, 15.10), (0.0, -23.5, 14.95)]
            + [(-48.8, 11.5, 12.05), (55.2, 11.5, 12.05)]
        )
        for lx, ly, lz in lp_pts:
            mb.add_cylinder((lx, ly, lz), (lx, ly, lz + 0.58), 0.022, 0.005, 5, UV_COPPER, MAT_ROOF)
        # Perimeter copper conductor cable along North & South concourse roof edges
        mb.add_cylinder((-47.5, -37.8, 11.24), (47.5, -37.8, 11.24), 0.016, 0.016, 4, UV_COPPER, MAT_ROOF)
        mb.add_cylinder((-47.5, -64.8, 13.12), (47.5, -64.8, 13.12), 0.016, 0.016, 4, UV_COPPER, MAT_ROOF)


def build_monument_sign(mb: MeshBuilder, detail: int = 0):
    """Iconic Bilingual Entrance Monument Sign (3D recessed sign cabinet on BOTH faces — ZERO flat cards!)."""
    mb.set_part("Monument_Sign")
    mx, my = -24.5, 45.2
    mb.add_box(mx - 2.9, mx + 2.9, my - 0.52, my + 0.52, 0.0, 1.15, UV_STONE, MAT_MASONRY, tile_m=2.8)
    mb.add_box(mx - 3.05, mx + 3.05, my - 0.62, my + 0.62, 1.15, 1.38, UV_WHITE_ALU, MAT_WALLS)
    mb.add_box(mx - 2.75, mx + 2.75, my - 0.32, my + 0.32, 1.38, 3.45, UV_WHITE_ALU, MAT_WALLS)
    # Recessed framed sign faces on North (+Y) and South (-Y) sides of monument cabinet (always-on 24h MAT_SIGN_LIT)!
    mb.add_sign_cabinet((mx + 2.72, my + 0.39), (mx - 2.72, my + 0.39), 1.40, 3.43, UV_SIGN_MONU,
                        depth=0.08, bezel_w=0.055, recess=0.030, bracket_len=0.0, detail=detail,
                        frame_uv=UV_WHITE_ALU, frame_mat=MAT_WALLS, face_mat=MAT_SIGN_LIT)
    mb.add_sign_cabinet((mx - 2.72, my - 0.39), (mx + 2.72, my - 0.39), 1.40, 3.43, UV_SIGN_MONU,
                        depth=0.08, bezel_w=0.055, recess=0.030, bracket_len=0.0, detail=detail,
                        frame_uv=UV_WHITE_ALU, frame_mat=MAT_WALLS, face_mat=MAT_SIGN_LIT)
    mb.add_box(mx - 2.82, mx + 2.82, my - 0.44, my + 0.44, 3.45, 3.65, UV_WHITE_ALU, MAT_WALLS)
    if detail == 0:
        mb.add_box(mx - 3.6, mx + 3.6, my - 1.5, my + 1.5, 0.0, 0.14, UV_CONCRETE, MAT_ROOF)
        for ux in (mx - 2.0, mx + 2.0):
            # 3D ground floodlight housing + hooded bezel + 3D recessed glass lens block!
            mb.add_box(ux - 0.18, ux + 0.18, my + 0.95, my + 1.25, 0.14, 0.42, UV_DARK_STEEL, MAT_ROOF)
            mb.add_box(ux - 0.14, ux + 0.14, my + 0.91, my + 0.96, 0.20, 0.39, UV_LIGHT_WARM, MAT_WALLS)


def yellow_bollard(mb, x, y):
    profile = ((-.35, .10), (1.075, .10), (1.092, .095), (1.105, .082), (1.11, .065))
    round_post(mb, x, y, profile, 24, UV_YELLOW)


def round_post(mb, x, y, profile, segments, paint_uv):
    """Shared rings give continuous shaft normals, with flat end caps."""
    u0, u1, v0, v1 = paint_uv
    radius = max(r for z, r in profile)
    bottom, top = profile[0][0], profile[-1][0]
    rings = []
    for z, r in profile:
        rings.append([mb.bm.verts.new((x + r * math.cos(math.tau * i / segments),
                                       y + r * math.sin(math.tau * i / segments), z))
                      for i in range(segments)])

    def paint(vertices, smooth):
        face = mb.bm.faces.new(vertices)
        face.material_index = MAT_ROOF
        face.smooth = smooth
        mb.locked_faces.add(face)
        for loop in face.loops:
            v = loop.vert.co
            # Stay clear of the adjacent concrete and charcoal atlas regions.
            loop[mb.uv_layer].uv = (
                (u0 + u1) / 2 + .25 * (u1 - u0) * (v.x - x) / radius,
                v0 + (v1 - v0) * (.25 + .5 * (v.z - bottom) / (top - bottom)))

    for lower, upper in zip(rings, rings[1:]):
        for i in range(segments):
            paint((lower[i-1], lower[i], upper[i], upper[i-1]), True)
    paint(rings[-1], False)
    paint(list(reversed(rings[0])), False)


def build_site_fixtures(mb: MeshBuilder, detail: int = 0):
    """Safety bollards, airside & service wall packs, globe lamps, flagpoles."""
    mb.set_part("Site_Fixtures")

    if detail >= 2:
        return

    if detail == 0:
        # 3. Safety Yellow Steel Bollards flanking every baggage/tug door (aligned to plan bay-centered TUG_DOOR_XS!)
        bollard_pts = []
        for tx in TUG_DOOR_XS:
            bollard_pts.append((tx - 2.55, -63.5))
            bollard_pts.append((tx + 2.55, -63.5))
        bollard_pts += [
            (-31.8, -20.4), (-18.5, -20.4), (60.9, -33.5), (60.9, -18.0), (60.9, -8.0),
            (-42.0, 23.0), (44.6, 23.0),
        ]
        for bx, by in bollard_pts:
            yellow_bollard(mb, bx, by)

        # 4. Exterior Wall-Pack Security Lights mounted over EVERY airside tug/personnel door & service door!
        wall_packs = [(tx, -63.05, 3.92, "S") for tx in TUG_DOOR_XS] + [
            (px, -63.05, 3.05, "S") for px in PERS_DOOR_XS
        ] + [
            # West & East service doors
            (-29.2, -19.95, 3.92, "S"), (-21.2, -19.95, 3.92, "S"),
            (60.38, -31.0, 4.10, "E"), (60.38, -20.5, 4.10, "E"), (60.38, -10.5, 4.10, "E"),
            (-48.58, -42.5, 3.05, "W"),
        ]
        for wx, wy, wz, face in wall_packs:
            # 3D architectural cutoff wall-pack: bolted backplate + hooded housing + recessed 3D diffuser lens block!
            if face == "S":
                mb.add_box(wx - 0.23, wx + 0.23, wy - 0.03, wy + 0.06, wz - 0.02, wz + 0.34, UV_DARK_STEEL, MAT_ROOF)  # wall backplate
                mb.add_box(wx - 0.20, wx + 0.20, wy - 0.20, wy - 0.02, wz + 0.06, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)  # upper hood housing
                mb.add_box(wx - 0.20, wx + 0.20, wy - 0.24, wy - 0.19, wz + 0.26, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)  # top cutoff visor
                mb.add_box(wx - 0.16, wx + 0.16, wy - 0.21, wy - 0.04, wz + 0.02, wz + 0.26, UV_LIGHT_WARM, MAT_WALLS) # 3D recessed diffuser lens
            elif face == "E":
                mb.add_box(wx - 0.06, wx + 0.03, wy - 0.23, wy + 0.23, wz - 0.02, wz + 0.34, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx + 0.02, wx + 0.20, wy - 0.20, wy + 0.20, wz + 0.06, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx + 0.19, wx + 0.24, wy - 0.20, wy + 0.20, wz + 0.26, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx + 0.04, wx + 0.21, wy - 0.16, wy + 0.16, wz + 0.02, wz + 0.26, UV_LIGHT_WARM, MAT_WALLS)
            else:  # W
                mb.add_box(wx - 0.03, wx + 0.06, wy - 0.23, wy + 0.23, wz - 0.02, wz + 0.34, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx - 0.20, wx - 0.02, wy - 0.20, wy + 0.20, wz + 0.06, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx - 0.24, wx - 0.19, wy - 0.20, wy + 0.20, wz + 0.26, wz + 0.32, UV_DARK_STEEL, MAT_ROOF)
                mb.add_box(wx - 0.21, wx - 0.04, wy - 0.16, wy + 0.16, wz + 0.02, wz + 0.26, UV_LIGHT_WARM, MAT_WALLS)

        # 5. Classic Black Pedestrian Globe Lamp Posts along North Curbside
        for lx in (-42.0, -14.0, 14.5, 44.0):
            ly = 33.4
            mb.add_cylinder((lx, ly, 0.0), (lx, ly, 0.65), 0.14, 0.10, 8, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((lx, ly, 0.65), (lx, ly, 4.45), 0.075, 0.055, 8, UV_DARK_STEEL, MAT_ROOF)
            mb.add_cylinder((lx, ly, 4.45), (lx, ly, 5.05), 0.22, 0.16, 10, UV_LIGHT_WARM, MAT_WALLS)
            mb.add_cylinder((lx, ly, 5.05), (lx, ly, 5.20), 0.16, 0.02, 8, UV_DARK_STEEL, MAT_ROOF)

        # 6. Twin White Flagpoles just west of Porte-Cochere
        for fx in (-15.4, -13.6):
            mb.add_cylinder((fx, 44.2, 0.0), (fx, 44.2, 12.2), 0.09, 0.045, 8, UV_WHITE_ALU, MAT_WALLS)
            mb.add_cylinder((fx, 44.2, 12.2), (fx, 44.2, 12.42), 0.09, 0.02, 8, UV_YELLOW, MAT_ROOF)


def _build_both_wings_2018(mb: MeshBuilder, detail: int = 0):
    build_wing_2018(mb, is_west=True, detail=detail)
    build_wing_2018(mb, is_west=False, detail=detail)


# Ordered list of modular generated terminal parts: (base_name, builder_fn, max_detail)
# LOD0 objects use `base_name`; LOD1 use `<base_name>_LOD1`; LOD2 use `<base_name>_LOD2`.
TERMINAL_PART_SPECS = (
    ("KPBG_Core_2007",           build_2007_core,                 2),
    ("KPBG_Chimneys",            build_chimneys,                  2),
    ("KPBG_Porte_Cochere",       build_porte_cochere_and_atrium,  2),
    ("KPBG_Entrance_Canopy",     build_curbside_canopy,           2),
    ("KPBG_Wings_2018",          _build_both_wings_2018,          2),
    ("KPBG_Lower_Connector",     build_lower_wings_and_connector, 2),
    ("KPBG_Concourse_Shell",     build_south_concourse,           2),
    ("KPBG_Concourse_Interior",  build_concourse_interior,        1),
    ("KPBG_Concourse_Furniture", build_concourse_furniture,       1),
    ("KPBG_Concourse_People",    build_concourse_people,          0),
    ("KPBG_Gate_Stubs",          build_gate_fixed_stubs,          2),
    ("KPBG_Rooftop_Units",       build_roof_equipment,            2),
    ("KPBG_Monument_Sign",       build_monument_sign,             2),
    ("KPBG_Site_Fixtures",       build_site_fixtures,             2),
)


def _mesh_tri_count(obj) -> int:
    """Return triangulated polygon count of a mesh object (counting quads as 2 tris, n-gons as n-2)."""
    if obj.type != "MESH" or obj.data is None:
        return 0
    return sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)


def assemble_terminal_lod_parts(detail: int, mats: list, col, triangulate: bool = True):
    """Build the KPBG passenger terminal as modular named Blender objects for one LOD level (0=Hero, 1=Mid, 2=Far).
    Per design note: moving jet bridges are excluded from terminal LODs; fixed gate stubs & Gate 4 walkway are included.
    Returns (dict[obj_name -> obj], total_triangles)."""
    suffix = "" if detail == 0 else f"_LOD{detail}"
    parts = {}
    total_tris = 0
    for base_name, builder_fn, max_detail in TERMINAL_PART_SPECS:
        if detail > max_detail:
            continue
        obj_name = f"{base_name}{suffix}"
        mb = MeshBuilder()
        builder_fn(mb, detail=detail)
        if len(mb.bm.faces) == 0:
            mb.bm.free()
            continue
        obj = mb.to_object(obj_name, mats, col, triangulate=triangulate)
        t_cnt = _mesh_tri_count(obj)
        total_tris += t_cnt
        parts[obj_name] = obj
    print(f"Built Terminal_LOD{detail} ({len(parts)} modular parts): {total_tris:,} triangles")
    return parts, total_tris


def apply_manual_overrides(lod_cols: dict, mats: list, manual_dir: str):
    """Scan terminal/manual/*.blend and replace generated terminal objects of the same name.

    Rules:
      - Objects are matched by exact name against all generated objects in Terminal_LOD0/1/2:
          * `<Name>` replaces the LOD0 object; generated `<Name>_LOD1` and `<Name>_LOD2` stay unless also supplied.
          * `<Name>_LOD1` / `<Name>_LOD2` replace the corresponding lower LOD objects when present.
      - Every material slot on a manual object must match one of the canonical generated material names
        (trailing Blender `.001` library suffixes are stripped and rebound to the canonical datablock).
      - Any manual object with missing or unknown materials is REJECTED with a clear message and the generated part is kept.
    Returns (replaced_records, rejected_records).
    """
    canonical_mats = {m.name: m for m in mats}
    allowed_names_str = ", ".join(sorted(canonical_mats.keys()))

    # Map every generated object name -> (obj, col, lod_idx)
    gen_map = {}
    for lod_idx, col in lod_cols.items():
        for o in list(col.objects):
            if o.type == "MESH":
                gen_map[o.name] = (o, col, lod_idx)

    replaced = []
    rejected = []
    if not os.path.isdir(manual_dir):
        print(f"Manual overrides: directory not found ({manual_dir}); keeping all generated parts.")
        return replaced, rejected

    blend_files = sorted(glob.glob(os.path.join(manual_dir, "*.blend")))
    if not blend_files:
        print(f"Manual overrides: no .blend files in {manual_dir}; keeping all generated parts.")
        return replaced, rejected

    seen_replaced = {}  # obj_name -> source .blend basename
    for bpath in blend_files:
        bname = os.path.basename(bpath)
        existing_mats = set(bpy.data.materials)
        existing_imgs = set(bpy.data.images)
        existing_meshes = set(bpy.data.meshes)

        with bpy.data.libraries.load(bpath, link=False) as (data_from, data_to):
            candidate_names = [n for n in data_from.objects if n in gen_map]
            unmatched_names = [n for n in data_from.objects if n not in gen_map]
            data_to.objects = list(candidate_names)

        if unmatched_names:
            print(f"[MANUAL INFO] {bname}: ignoring non-matching object(s): {', '.join(unmatched_names)}")
        if not candidate_names:
            print(f"[MANUAL WARN] {bname}: no object names matched generated terminal parts; skipped.")
            continue

        for orig_name, man_obj in zip(candidate_names, data_to.objects):
            if man_obj is None:
                continue
            if man_obj.type != "MESH" or man_obj.data is None:
                msg = f"object is type '{man_obj.type}', expected MESH"
                print(f"[MANUAL REJECTED] {bname} :: {orig_name} -> {msg}. Keeping generated part.")
                rejected.append((bname, orig_name, msg))
                bpy.data.objects.remove(man_obj, do_unlink=True)
                continue

            # Validate EVERY material slot against canonical terminal materials
            unknown_mats = []
            rebind_list = []
            if len(man_obj.data.materials) == 0:
                unknown_mats.append("<no material assigned>")
            else:
                for slot_idx, slot_mat in enumerate(man_obj.data.materials):
                    if slot_mat is None:
                        unknown_mats.append(f"<empty slot {slot_idx}>")
                        continue
                    base_mname = re.sub(r"\.\d{3}$", "", slot_mat.name)
                    if base_mname not in canonical_mats:
                        unknown_mats.append(slot_mat.name)
                    else:
                        rebind_list.append((slot_idx, canonical_mats[base_mname]))

            if unknown_mats:
                msg = f"unknown material(s): {', '.join(unknown_mats)} (allowed: {allowed_names_str})"
                print(f"[MANUAL REJECTED] {bname} :: {orig_name} -> {msg}. Keeping generated part.")
                rejected.append((bname, orig_name, msg))
                man_mesh = man_obj.data
                bpy.data.objects.remove(man_obj, do_unlink=True)
                if man_mesh and man_mesh.users == 0:
                    bpy.data.meshes.remove(man_mesh)
                continue

            # Rebind all material slots to the canonical generated material datablocks
            for slot_idx, canon_mat in rebind_list:
                man_obj.data.materials[slot_idx] = canon_mat

            gen_obj, target_col, lod_idx = gen_map[orig_name]
            gen_tris = _mesh_tri_count(gen_obj)
            man_tris = _mesh_tri_count(man_obj)
            hide_vp = gen_obj.hide_viewport
            hide_rn = gen_obj.hide_render

            if orig_name in seen_replaced:
                print(f"[MANUAL WARN] {bname} :: {orig_name} overrides earlier manual file {seen_replaced[orig_name]}.")

            # Delete generated object + mesh, install manual object in the exact same collection & LOD state
            gen_mesh = gen_obj.data
            bpy.data.objects.remove(gen_obj, do_unlink=True)
            if gen_mesh and gen_mesh.users == 0:
                bpy.data.meshes.remove(gen_mesh)

            if man_obj.name not in target_col.objects:
                target_col.objects.link(man_obj)
            man_obj.name = orig_name
            man_obj.data.name = orig_name
            man_obj.hide_viewport = hide_vp
            man_obj.hide_render = hide_rn

            gen_map[orig_name] = (man_obj, target_col, lod_idx)
            seen_replaced[orig_name] = bname
            replaced.append((bname, orig_name, lod_idx, gen_tris, man_tris))

        # Purge any duplicate materials, images, or meshes pulled in from the manual .blend
        for m in list(bpy.data.materials):
            if m not in existing_mats and m.users == 0:
                bpy.data.materials.remove(m)
        for im in list(bpy.data.images):
            if im not in existing_imgs and im.users == 0:
                bpy.data.images.remove(im)
        for me in list(bpy.data.meshes):
            if me not in existing_meshes and me.users == 0:
                bpy.data.meshes.remove(me)

    # Print concise, high-signal build summary
    print("=== Manual Parts Override Summary ===")
    if replaced:
        replaced_names = {r[1] for r in replaced}
        for bname, oname, lod_idx, g_tris, m_tris in replaced:
            base = re.sub(r"_LOD[12]$", "", oname)
            lod_note = ""
            if lod_idx == 0:
                kept = [f"LOD{k}" for k in (1, 2) if f"{base}_LOD{k}" in gen_map and f"{base}_LOD{k}" not in replaced_names]
                if kept:
                    lod_note = f" (generated kept for {', '.join(kept)})"
            delta = m_tris - g_tris
            print(f"  REPLACED [LOD{lod_idx}] {oname} <- manual/{bname} ({g_tris:,} -> {m_tris:,} tris, {delta:+,}){lod_note}")
    else:
        print("  Replaced: 0 parts")
    if rejected:
        for bname, oname, msg in rejected:
            print(f"  REJECTED {oname} <- manual/{bname}: {msg}")
    print("=====================================")
    return replaced, rejected


def make_all_paths_relative(blend_path: str):
    """Rewrite every external filepath datablock to strictly portable forward-slash `//...` paths relative to blend_path."""
    base_dir = os.path.dirname(os.path.abspath(blend_path))
    bpy.context.preferences.filepaths.use_relative_paths = True
    for coll in (bpy.data.images, bpy.data.libraries, bpy.data.fonts, bpy.data.sounds):
        for db in coll:
            fp = getattr(db, "filepath", "")
            if not fp:
                continue
            abs_p = os.path.abspath(bpy.path.abspath(fp))
            rel_p = bpy.path.relpath(abs_p, start=base_dir).replace("\\", "/")
            if not rel_p.startswith("//"):
                raise RuntimeError(f"Failed to make path relative for {db.name}: {fp} -> {rel_p}")
            db.filepath = rel_p


def assemble_interior_half_preview(name: str, mats: list, col):
    """Build Blender-only preview mesh of the companion SimObject's `Interior_Half` emissive lenses
    (33 East-column ceiling LED diffusers + 4 odd drum pendant diffusers). NEVER exported in terminal glTF;
    used only so Blender 22:00 vs 03:00 renders mirror the exact MSFS 2024 SimObject visibility switch!"""
    mb = MeshBuilder()
    mb.set_part("SimObject_Interior_Half_Preview")
    iy_s, iy_n = -62.94, -43.65
    zc_n, zc_s = 9.45, 11.72
    def z_ceil(yv: float) -> float:
        return zc_n + (zc_s - zc_n) * ((yv - iy_n) / (iy_s - iy_n))
    for y_a, y_b in ((-58.6, -55.2), (-54.4, -51.0), (-50.2, -46.8)):
        za, zb = z_ceil(y_a) - 0.068, z_ceil(y_b) - 0.068
        for bi in range(11):
            bx = CONC_GRID_X[bi] + 6.40
            mb.add_quad((bx - 0.16, y_b, zb), (bx + 0.16, y_b, zb),
                        (bx + 0.16, y_a, za), (bx - 0.16, y_a, za), UV_LIGHT_WARM, MAT_INT_LIT, lock_normal=True)
    zf = 5.08
    pendant_xs = (-34.0, -24.0, -14.0, -4.5, 6.5, 14.5, 24.5, 34.5)
    for pi_idx in (1, 3, 5, 7):
        dx_p = pendant_xs[pi_idx]
        mb.add_cylinder((dx_p, -47.25, zf + 2.612), (dx_p, -47.25, zf + 2.648), 0.565, 0.565, 14, UV_LIGHT_WARM, MAT_INT_LIT)
    obj = mb.to_object(name, mats, col, triangulate=True)
    return obj


def assemble_optional_jet_bridges(name: str, detail: int, mats: list, col, triangulate: bool = True):
    """Build the 3 optional moving jet bridges (Gates 1, 2, 4) as a standalone object for preview renders & fallback glTF."""
    mb = MeshBuilder()
    build_jet_bridge_moving(mb, (GATE1_X, -65.5), (-65.0, -87.1), detail=detail)
    build_jet_bridge_moving(mb, (GATE2_X, -65.5), (-26.3, -86.4), detail=detail)
    build_jet_bridge_moving(mb, (50.4, -65.5), (66.0, -90.8), detail=detail)
    obj = mb.to_object(name, mats, col, triangulate=triangulate)
    tri_count = len(obj.data.polygons)
    print(f"Built {name} (optional bridges, detail={detail}): {tri_count:,} triangles, {len(obj.data.vertices):,} verts")
    return obj, tri_count


# ---------------------------------------------------------------------------
# Surrounding Apron / Roadway Site Context (for realistic renders; NOT exported to glTF!)
# ---------------------------------------------------------------------------
def build_render_site_context(col):
    def make_site_mat(name, col_a, col_b, scale, rough, brick_grid=False):
        m = bpy.data.materials.new(name=name)
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        tc = nt.nodes.new("ShaderNodeTexCoord")
        if brick_grid:
            brk = nt.nodes.new("ShaderNodeTexBrick")
            brk.offset = 0.0
            brk.inputs["Scale"].default_value = 0.09
            brk.inputs["Mortar Size"].default_value = 0.006
            brk.inputs["Color1"].default_value = (*col_a, 1.0)
            brk.inputs["Color2"].default_value = (*col_b, 1.0)
            brk.inputs["Mortar"].default_value = (0.18, 0.175, 0.165, 1.0)
            nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])
            n = nt.nodes.new("ShaderNodeTexNoise")
            n.inputs["Scale"].default_value = 0.025
            n.inputs["Detail"].default_value = 6.0
            nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MULTIPLY"
            mx.inputs["Factor"].default_value = 0.25
            nt.links.new(brk.outputs["Color"], mx.inputs[6])
            nt.links.new(n.outputs["Color"], mx.inputs[7])
            nt.links.new(mx.outputs[2], bsdf.inputs["Base Color"])
        else:
            n = nt.nodes.new("ShaderNodeTexNoise")
            n.inputs["Scale"].default_value = scale
            n.inputs["Detail"].default_value = 7.0
            nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.inputs[6].default_value = (*col_a, 1.0)
            mx.inputs[7].default_value = (*col_b, 1.0)
            nt.links.new(n.outputs["Fac"], mx.inputs["Factor"])
            nt.links.new(mx.outputs[2], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = rough
        return m

    m_asph = make_site_mat("Site_Asphalt", (0.048, 0.052, 0.056), (0.088, 0.092, 0.096), 0.06, 0.84)
    m_conc = make_site_mat("Site_Concrete_Apron", (0.34, 0.33, 0.29), (0.28, 0.27, 0.24), 0.05, 0.86, brick_grid=True)
    m_grass = make_site_mat("Site_Grass", (0.06, 0.09, 0.035), (0.11, 0.13, 0.055), 0.015, 0.94)
    m_paint = make_site_mat("Site_Paint_White", (0.78, 0.78, 0.75), (0.85, 0.85, 0.82), 0.2, 0.65)

    def flat_rect(name, x0, x1, y0, y1, z, mat):
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        vs = [bm.verts.new((x0, y0, z)), bm.verts.new((x1, y0, z)), bm.verts.new((x1, y1, z)), bm.verts.new((x0, y1, z))]
        bm.faces.new(vs)
        bm.to_mesh(mesh)
        bm.free()
        o = bpy.data.objects.new(name, mesh)
        o.data.materials.append(mat)
        col.objects.link(o)
        return o

    flat_rect("Site_Grass_Base", -2500, 2500, -2500, 2500, -0.06, m_grass)
    flat_rect("Site_Asphalt_ServiceYard", -130, 140, -100, 130, -0.02, m_asph)
    flat_rect("Site_Concrete_Ramp", -220, 220, -450, -76, -0.005, m_conc)
    flat_rect("Site_Lawn_Median_W", -68, -15, 41.2, 45.2, 0.01, m_grass)
    flat_rect("Site_Lawn_Median_E", 16, 68, 41.2, 45.2, 0.01, m_grass)
    for cx in (-39.0, 0.0, 41.0):
        for k in range(-2, 3):
            flat_rect(f"CW_{cx}_{k}", cx + k * 0.85 - 0.22, cx + k * 0.85 + 0.22, 33.8, 39.6, 0.005, m_paint)


# ---------------------------------------------------------------------------
# Lighting (Day & Dusk Practical Lights) & Cameras
# ---------------------------------------------------------------------------
def configure_cycles(scene, quick: bool):
    addon_utils.enable("cycles")
    scene.render.engine = "CYCLES"
    # Prefer OptiX/CUDA GPU if present for fast high-quality renders, falling back cleanly to CPU.
    scene.cycles.device = "CPU"
    try:
        cprefs = bpy.context.preferences.addons["cycles"].preferences
        for dev_type in ("OPTIX", "CUDA"):
            try:
                cprefs.compute_device_type = dev_type
                cprefs.get_devices()
                gpus = [d for d in cprefs.devices if d.type == dev_type]
                if gpus:
                    for d in cprefs.devices:
                        d.use = (d.type == dev_type)
                    scene.cycles.device = "GPU"
                    break
            except Exception:
                pass
    except Exception:
        pass
    scene.cycles.samples = 28 if quick else 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025 if quick else 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"


def setup_sky(scene, is_dusk: bool):
    if scene.world is None:
        scene.world = bpy.data.worlds.new("KPBG_Sky")
    nt = scene.world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = True
    if not is_dusk:
        bg.inputs["Strength"].default_value = 0.075
        sky.sun_elevation = math.radians(33.0)
        sky.sun_rotation = math.radians(215.0)
        sky.air_density = 1.1
        sky.aerosol_density = 0.85
        scene.view_settings.exposure = -0.10
    else:
        bg.inputs["Strength"].default_value = 0.068
        sky.sun_elevation = math.radians(1.6)
        sky.sun_rotation = math.radians(248.0)
        sky.air_density = 1.6
        sky.aerosol_density = 1.7
        scene.view_settings.exposure = 0.30
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def build_dusk_practical_lights(col):
    """Physical Cycles lights: apron floodlights, dedicated airside ground-floor wall packs, canopy washes,
    lit porte-cochere skylights, globe lamps, monument uplight & service wall packs."""
    lights = []

    def add_spot(name, loc, rot_deg, energy, color, spot_deg=110, radius=0.4):
        ld = bpy.data.lights.new(name, type="SPOT")
        ld.energy = energy
        ld.color = color
        ld.spot_size = math.radians(spot_deg)
        ld.spot_blend = 0.45
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        col.objects.link(lo)
        lights.append(lo)

    def add_point(name, loc, energy, color, radius=0.35):
        ld = bpy.data.lights.new(name, type="POINT")
        ld.energy = energy
        ld.color = color
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        col.objects.link(lo)
        lights.append(lo)

    # 1. 6 Twin-Head Apron Floodlights illuminating the airside ramp & jet bridges
    for fx in (-43.0, -25.5, -8.0, 10.0, 27.5, 44.0):
        add_spot(f"Flood_{fx}", (fx, -66.8, 9.6), (44, 0, 180), 22000.0, (0.94, 0.96, 1.0), spot_deg=88, radius=0.5)

    # 2. Dedicated Airside Ground-Floor Wall-Pack Practical Lights over EVERY bay-centered tug & personnel door!
    for wx, wz in [(tx, 3.80) for tx in TUG_DOOR_XS] + [(px, 2.95) for px in PERS_DOOR_XS]:
        # Downward grazing pool right onto CMU wall + door + threshold
        add_spot(f"AirWP_{wx:.1f}", (wx, -63.65, wz), (16, 0, 180), 3800.0, (1.0, 0.80, 0.50), spot_deg=118, radius=0.32)

    # 3. Landside Curbside Canopy & Porte-Cochere warm soffit washes
    for cx in (-46.0, -34.0, -20.0, 0.0, 22.0, 36.0, 50.0):
        add_spot(f"Canopy_{cx}", (cx, 26.8, 4.55), (0, 0, 0), 9200.0, (1.0, 0.84, 0.60), spot_deg=125, radius=0.8)
    add_spot("Porte_Wash", (0.2, 38.0, 5.25), (0, 0, 0), 14000.0, (1.0, 0.86, 0.65), spot_deg=130, radius=1.0)

    # 4. Upward interior glow lights on Porte-Cochere Skylights so skylights radiate cleanly onto surrounding dark roof at dusk!
    for sx in (-6.2, 0.2, 6.6):
        add_point(f"SkylightGlow_{sx}", (sx, 38.0, 7.15), 850.0, (0.94, 0.96, 1.0), radius=0.65)

    # 5. 4 North Curb Globe Lamps
    for lx in (-42.0, -14.0, 14.5, 44.0):
        add_point(f"Globe_{lx}", (lx, 33.4, 4.9), 2600.0, (1.0, 0.80, 0.52), radius=0.28)

    # 6. Monument sign gentle warm uplight
    add_spot("Monu_Up", (-24.5, 48.0, 0.45), (108, 0, 180), 900.0, (1.0, 0.88, 0.70), spot_deg=105, radius=0.45)

    # 7. West & East service wall packs
    for wx, wy, wz in [
        (-29.2, -20.6, 3.8), (-21.2, -20.6, 3.8),
        (61.0, -31.0, 4.0), (61.0, -20.5, 4.0), (61.0, -10.5, 4.0),
        (-49.2, -42.5, 3.0),
    ]:
        add_point(f"WP_{wx}_{wy}", (wx, wy, wz), 3800.0, (1.0, 0.78, 0.48), radius=0.32)

    # 8. Warm-Neutral Level 2 Concourse Interior Omnidirectional Lights matching MSFS 2024 ModelLib + SimObject split:
    #   - 11 ALWAYS-ON West-row lights (`ConcAlways_00..10`, 1500 W each, 3600K)
    #   - 11 SCHEDULED East-row lights (`ConcHalf_00..10`, 3800 W each, 3600K — hidden 02:00-04:00!)
    for bi in range(11):
        add_point(f"ConcAlways_{bi:02d}", (CONC_GRID_X[bi] + 2.13, -55.0, 8.15), 1500.0, (1.0, 0.90, 0.76), radius=0.85)
        add_point(f"ConcHalf_{bi:02d}",   (CONC_GRID_X[bi] + 6.40, -55.8, 8.25), 3800.0, (1.0, 0.90, 0.76), radius=0.85)

    return lights


def set_lights_enabled(lights, enabled: bool):
    for lo in lights:
        lo.hide_render = not enabled


def add_camera(name: str, loc, target, lens_mm: float, col, ortho=False, ortho_scale=170.0):
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.2
    cd.clip_end = 10000.0
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens_mm
    co = bpy.data.objects.new(name, cd)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    if ortho and abs(direction.x) < 1e-3 and abs(direction.y) < 1e-3:
        co.rotation_euler = (0.0, 0.0, 0.0)
    else:
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


# ---------------------------------------------------------------------------
# MSFS 2024 SDK Lighting Schedule & glTF Extension Helpers
# Verified directly against an absolute path 2024 SDK\Tools\Blender\addons\io_scene_gltf2_msfs_2024\
# (asobo_street_light.py, msfs_light_extensions.py, msfs_lights.py,
#  asobo_material_day_night_switch.py, asobo_material_emissive.py, asobo_material_glass.py)
# ---------------------------------------------------------------------------
def kelvin_to_linear_rgb(temperature: float) -> list:
    """Exact CIE 1960 -> linear RGB formula from Asobo's io_scene_gltf2_msfs_2024/blender/msfs_lights.py."""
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
    # Note: XYZ->sRGB matrix already outputs linear RGB (Asobo's msfs_lights.py erroneously applies **2.2 twice).
    return [round(max(0.0, R / m), 5), round(max(0.0, G / m), 5), round(max(0.0, B / m), 5)]


def _msfs_light_node(name: str, bl_pos, bl_dir, kelvin: float, intensity_cd: float,
                     cone_deg: float, day_night_cycle: bool, daytime_intensity_cd: float = None,
                     flare_enabled: bool = False) -> dict:
    """
    Build one MSFS 2024 glTF node with ASOBO_street_light extension.
    Verified coordinate & orientation transform:
      - Blender (x, y, z) -> glTF (+Y up): translation = [x, z, -y]
      - Blender beam dir (dx, dy, dz) -> glTF dir = (dx, dz, -dy).normalized()
      - Asobo MSFS2024_LightExtension rotates local -Z -> local +Z via Rx(180), so MSFS street light
        cones emit along glTF node local +Z! Quaternion rotates (0, 0, 1) -> dir_gltf.
    """
    bx, by, bz = bl_pos
    dx, dy, dz = bl_dir
    d_gl = Vector((dx, dz, -dy)).normalized()
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(d_gl)

    ext = {
        "color": kelvin_to_linear_rgb(kelvin),
        "intensity": float(intensity_cd),
        "day_night_cycle": bool(day_night_cycle),
        "cone_angle": float(cone_deg),
        "has_symmetry": False,
        "flash_frequency": 0.0,
        "flash_duration": 0.2,
        "flash_phase": 0.0,
        "rotation_phase": 0.0,
        "rotation_speed": 0.0,
        "random_phase": True,
        "flare_enabled": bool(flare_enabled),
        "flare_only": False,
    }
    if not day_night_cycle and daytime_intensity_cd is not None:
        ext["daytime_intensity"] = float(daytime_intensity_cd)

    return {
        "name": name,
        "translation": [round(float(bx), 4), round(float(bz), 4), round(float(-by), 4)],
        "rotation": [round(float(q.x), 6), round(float(q.y), 6), round(float(q.z), 6), round(float(q.w), 6)],
        "extensions": {"ASOBO_street_light": ext},
    }


def build_msfs2024_light_nodes() -> list:
    """
    Author the 11 ALWAYS-ON 24-hour interior concourse ASOBO_street_light nodes on the Terminal ModelLib
    (West fixture column of every bay 0..10; 360-deg omnidirectional 3600K warm-neutral white at 5,500 cd night /
    45,000 cd day so the light grey-beige floor, back wall, ceiling, columns, seating, and mullions read brightly
    and evenly from 15 m, 50 m, and 300 m; present identically on LOD0, LOD1, and LOD2 per SDK 'Light Tools' NOTE).

    All 40 switchable exterior & scheduled overnight interior lights (including the 11 matching East-column
    7,500 cd `LGT_ConcHalf_00..10` lights + 33 alternating ceiling LED rows + 4 drum pendants) live in the
    companion scenery SimObject `kpbg_terminal_lights` (terminal/make_lights_simobject.py) so MSFS 2024 RPN
    <Behaviors> control not-day, rain/snow precipitation, and 02:00-04:00 overnight half-lighting!
    """
    nodes = []
    for bi in range(11):
        lx = CONC_GRID_X[bi] + 2.13
        nodes.append(_msfs_light_node(
            f"LGT_ConcAlways_{bi:02d}", (lx, -55.0, 7.95), (0.0, 0.0, -1.0),
            kelvin=3600.0, intensity_cd=4500.0, cone_deg=360.0,
            day_night_cycle=False, daytime_intensity_cd=35000.0, flare_enabled=False,
        ))
    return nodes


# ---------------------------------------------------------------------------
# glTF 2.0 Export (LOD0, LOD1, LOD2 — external .bin + shared PNG textures)
# ---------------------------------------------------------------------------
def export_gltf_lod(obj, out_gltf_dir: str, filename: str, mats: list,
                    use_1k_textures: bool = False, include_sdk_lights: bool = True):
    """Export glTF 2.0 (+Y up, metres, triangles, external .bin + textures/) WITH verified MSFS 2024 SDK extensions!"""
    set_emissive_strength(mats, 1.0)
    # Temporarily bypass Cycles detail-multiply node so Blender exports pure kpbg_*as baseColorTexture,
    # then inject verified MSFS 2024 ASOBO material & light extensions directly into the exported glTF 2.0 JSON!
    saved_links = []
    for m in mats:
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED" and n.name != "KPBG_CGlass_GLTF"), None)
        mix_ao = nt.nodes.get("KPBG_Mix_AO")
        mix_det = nt.nodes.get("KPBG_Mix_Detail")
        if bsdf and mix_ao and mix_det:
            nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])
            saved_links.append((nt, mix_det.outputs[2], bsdf.inputs["Base Color"]))
        # Temporarily wire clean BLEND Principled BSDF for KPBG_Terminal_Concourse_Glass during glTF export!
        cg_out = nt.nodes.get("KPBG_CGlass_Out")
        cg_final = nt.nodes.get("KPBG_CGlass_Final")
        cg_gltf = nt.nodes.get("KPBG_CGlass_GLTF")
        if cg_out and cg_final and cg_gltf:
            nt.links.new(cg_gltf.outputs["BSDF"], cg_out.inputs["Surface"])
            saved_links.append((nt, cg_final.outputs["Shader"], cg_out.inputs["Surface"]))

    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_viewport = False
    obj.hide_render = False
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    filepath = os.path.join(out_gltf_dir, filename)
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        export_format="GLTF_SEPARATE",
        export_texture_dir="textures",
        export_keep_originals=True,
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )

    # Restore Cycles node links immediately for Cycles rendering!
    for nt, src_sock, dst_sock in saved_links:
        nt.links.new(src_sock, dst_sock)

    # Post-process glTF 2.0 JSON with verified MSFS 2024 SDK material & light extensions!
    with open(filepath, "r", encoding="utf-8") as fh:
        gltf = json.load(fh)
    ext_used = gltf.setdefault("extensionsUsed", [])
    # Remove any Khronos extensions that MSFS 2024 strips (asobo_material_common.py line 337)
    for drop_ext in ("KHR_materials_emissive_strength", "KHR_materials_clearcoat"):
        if drop_ext in ext_used:
            ext_used.remove(drop_ext)

    def _add_ext(ename: str):
        if ename not in ext_used:
            ext_used.append(ename)

    _add_ext("ASOBO_material_detail_map")

    images = gltf.setdefault("images", [])
    textures = gltf.setdefault("textures", [])
    samplers = gltf.setdefault("samplers", [])
    if not samplers:
        samplers.append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
    det_img_idx = len(images)
    images.append({"mimeType": "image/png", "name": "kpbg_detail_mottle", "uri": "textures/kpbg_detail_mottle.png"})
    det_tex_idx = len(textures)
    textures.append({"sampler": 0, "source": det_img_idx})

    detail_scales = {m.name: float(m["kpbg_detail_scale"]) for m in mats if "kpbg_detail_scale" in m}
    for gm in gltf.get("materials", []):
        mname = gm.get("name", "")
        exts = gm.setdefault("extensions", {})
        exts.pop("KHR_materials_emissive_strength", None)
        exts.pop("KHR_materials_clearcoat", None)

        if mname in detail_scales:
            exts["ASOBO_material_detail_map"] = {
                "UVScale": detail_scales[mname],
                "detailColorTexture": {"index": det_tex_idx},
            }

        if mname == "KPBG_Terminal_Walls":
            # Terminal ModelLib stays strictly UNLIT on exterior wall cladding & unlit fixture housings!
            # All switchable exterior lenses (apron floods, wall packs, canopy downlights, curb globes)
            # are driven by RPN <Behaviors> in the companion SimObject kpbg_terminal_lights!
            gm.pop("emissiveTexture", None)
            gm.pop("emissiveFactor", None)

        elif mname == "KPBG_Terminal_Sign_Lit":
            # 24h ALWAYS-ON internally illuminated architectural sign cabinets (GATE 1-4, DEPARTURES/ARRIVALS, Monument):
            # Restrained daytime backlight (0.35) so acrylic faces look crisp in sun; full bright (1.0 -> ~65 cd/m^2) at night!
            gm["emissiveFactor"] = [65.0, 65.0, 65.0]
            exts["ASOBO_material_emissive"] = {
                "emissiveDayMultiplier": 0.35,
                "emissiveNightMultiplier": 1.0,
            }
            _add_ext("ASOBO_material_emissive")

        elif mname == "KPBG_Terminal_Glass":
            # Painted non-concourse windows, LOD2 concourse fallback & dark door vision panels:
            # Reflective dark glass by day, warm evenly lit (~65 cd/m^2) at night!
            gm["emissiveFactor"] = [65.0, 65.0, 65.0]
            exts["ASOBO_material_day_night_switch"] = {"enabled": True}
            exts["ASOBO_material_emissive"] = {
                "emissiveDayMultiplier": 0.0,
                "emissiveNightMultiplier": 1.0,
            }
            _add_ext("ASOBO_material_day_night_switch")
            _add_ext("ASOBO_material_emissive")

        elif mname == "KPBG_Terminal_Interior_Lit":
            # 24/7 ALWAYS-ON glazed concourse interior (SDK 'Exterior Lights': emissiveFactor is in cd/m^2!):
            # 420 cd/m^2 ceiling LED troffers & drum pendants + gamma-calibrated ~26-36 cd/m^2 indirect bounce on
            # floor/back wall/ceiling (plus 22 real 360-deg ASOBO_street_light emitters!).
            # emissiveDayMultiplier=2.0 keeps luminaires & interior clearly readable behind daytime sky reflections!
            gm["emissiveFactor"] = [420.0, 420.0, 420.0]
            exts["ASOBO_material_emissive"] = {
                "emissiveDayMultiplier": 2.0,
                "emissiveNightMultiplier": 1.0,
            }
            _add_ext("ASOBO_material_emissive")

        elif mname == "KPBG_Terminal_Concourse_Glass":
            # Physically normal MSFS 2024 SDK Glass ('Translucent Elements' & asobo_material_glass.py):
            # alphaMode=BLEND, Metallic=0.0, low Roughness (0.02), very low Alpha (0.04), ASOBO_material_glass_v2!
            # Clean neutral-cool tint [0.18, 0.22, 0.24] preserves daytime sky reflection without grey-green cast at night.
            gm["alphaMode"] = "BLEND"
            gm["doubleSided"] = False
            pbr = gm.setdefault("pbrMetallicRoughness", {})
            pbr["baseColorFactor"] = [0.18, 0.22, 0.24, 0.04]
            pbr["metallicFactor"] = 0.0
            pbr["roughnessFactor"] = 0.02
            exts["ASOBO_material_glass_v2"] = {"glassWidth": 0.0}
            _add_ext("ASOBO_material_glass_v2")

        if not exts:
            gm.pop("extensions", None)

    # Inject 40 verified MSFS 2024 ASOBO_street_light nodes onto ALL terminal LODs (LOD0, LOD1, LOD2)
    # per SDK 'Light Tools' NOTE ("Lights should be present on all LODs... otherwise lights pop").
    n_lights = 0
    if include_sdk_lights:
        light_nodes = build_msfs2024_light_nodes()
        gltf_nodes = gltf.setdefault("nodes", [])
        scene_nodes = gltf.setdefault("scenes", [{"nodes": []}])[0].setdefault("nodes", [])
        for ln in light_nodes:
            node_idx = len(gltf_nodes)
            gltf_nodes.append(ln)
            scene_nodes.append(node_idx)
        n_lights = len(light_nodes)
        _add_ext("ASOBO_street_light")

    if use_1k_textures:
        # Keep LOD2 exclusively on dedicated 1024x1024 (1K) copies of the 4K sheets!
        for img in images:
            uri = img.get("uri", "")
            if uri.endswith(".png") and "detail_mottle" not in uri and not uri.endswith("_1k.png"):
                img["uri"] = uri[:-4] + "_1k.png"
                if img.get("name"):
                    img["name"] = img["name"] + "_1k"

    with open(filepath, "w", encoding="utf-8") as fh:
        json.dump(gltf, fh, indent=2)
    print(f"Exported glTF 2.0 + MSFS 2024 SDK extensions ({'1K LOD2' if use_1k_textures else '4K'}, {n_lights} ASOBO_street_light): {filepath}")


def export_gltf_lod_collection(col, merged_name: str, out_gltf_dir: str, filename: str, mats: list,
                               use_1k_textures: bool = False, include_sdk_lights: bool = True):
    """Join evaluated temporary copies of all modular mesh objects in `col` into a single triangulated mesh,
    export glTF 2.0 + MSFS 2024 SDK extensions, then delete the temporary mesh so `terminal.blend` stays modular."""
    src_objs = sorted([o for o in col.objects if o.type == "MESH" and o.data is not None], key=lambda o: o.name)
    if not src_objs:
        raise RuntimeError(f"Collection {col.name} contains no mesh objects to export!")

    # Temporarily ensure source objects are visible for depsgraph evaluation
    saved_vis = [(o, o.hide_viewport, o.hide_render) for o in src_objs]
    for o in src_objs:
        o.hide_viewport = False
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    tmp_objs = []
    tmp_mesh_names = []
    for o in src_objs:
        eval_o = o.evaluated_get(depsgraph)
        me = bpy.data.meshes.new_from_object(eval_o, preserve_all_data_layers=True, depsgraph=depsgraph)
        me.transform(o.matrix_world)
        to = bpy.data.objects.new(f"__tmp_{o.name}", me)
        bpy.context.scene.collection.objects.link(to)
        tmp_objs.append(to)
        tmp_mesh_names.append(me.name)

    for o, hvp, hrn in saved_vis:
        o.hide_viewport = hvp
        o.hide_render = hrn

    bpy.ops.object.select_all(action="DESELECT")
    for to in tmp_objs:
        to.select_set(True)
    bpy.context.view_layer.objects.active = tmp_objs[0]
    if len(tmp_objs) > 1:
        bpy.ops.object.join()

    merged_obj = bpy.context.view_layer.objects.active
    merged_obj.name = merged_name
    merged_obj.data.name = merged_name

    # Ensure strictly triangulated geometry for MSFS 2024 even if a manual part has quads/n-gons
    bm = bmesh.new()
    bm.from_mesh(merged_obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(merged_obj.data)
    bm.free()
    merged_obj.data.update()

    try:
        export_gltf_lod(merged_obj, out_gltf_dir, filename, mats,
                        use_1k_textures=use_1k_textures, include_sdk_lights=include_sdk_lights)
    finally:
        merged_mesh_name = merged_obj.data.name if merged_obj.data else None
        bpy.data.objects.remove(merged_obj, do_unlink=True)
        if merged_mesh_name:
            mm = bpy.data.meshes.get(merged_mesh_name)
            if mm and mm.users == 0:
                bpy.data.meshes.remove(mm)
        for mn in tmp_mesh_names:
            me = bpy.data.meshes.get(mn)
            if me and me.users == 0:
                bpy.data.meshes.remove(me)


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    out_dir, quick, no_gltf, export_bridges, dusk_only, interior_pass, pass_4k, export_only, monument_proof, gate3_night_proof = parse_args()
    gltf_dir = os.path.join(out_dir, "gltf")
    tex_dir = os.path.join(gltf_dir, "textures")
    os.makedirs(tex_dir, exist_ok=True)

    # 1. Generate procedural PBR texture atlases (3x4096px PBR + 4096px Emissive + 1K LOD2 + 512px shared detail mottle)
    subprocess.run(["python", os.path.join(TERM_DIR, "texgen.py"), tex_dir], check=True)

    # 2. Reset scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"

    col_lod0 = bpy.data.collections.new("Terminal_LOD0")
    col_lod1 = bpy.data.collections.new("Terminal_LOD1")
    col_lod2 = bpy.data.collections.new("Terminal_LOD2")
    col_bridges = bpy.data.collections.new("Optional_JetBridges_Preview")
    col_sim_prev = bpy.data.collections.new("SimObject_Lights_Preview")
    col_site = bpy.data.collections.new("Site_Context")
    col_cam = bpy.data.collections.new("Cameras_And_Lights")
    for c in (col_lod0, col_lod1, col_lod2, col_bridges, col_sim_prev, col_site, col_cam):
        scene.collection.children.link(c)

    mats = build_pbr_materials(tex_dir)

    # 3. Build Modular Terminal LOD0, LOD1, LOD2 objects (NO moving jet bridges per design note!) + Separate Optional Bridges object
    assemble_terminal_lod_parts(detail=0, mats=mats, col=col_lod0, triangulate=True)
    assemble_terminal_lod_parts(detail=1, mats=mats, col=col_lod1, triangulate=True)
    assemble_terminal_lod_parts(detail=2, mats=mats, col=col_lod2, triangulate=True)
    obj_bridges, tris_br = assemble_optional_jet_bridges("KPBG_JetBridges_Optional", detail=0, mats=mats, col=col_bridges, triangulate=True)
    obj_int_half_prev = assemble_interior_half_preview("KPBG_SimObj_Interior_Half_Preview", mats=mats, col=col_sim_prev)

    # Hide LOD1 & LOD2 objects by default in Blender scene (applied before manual override so overrides inherit visibility)
    for col_hi in (col_lod1, col_lod2):
        for o in col_hi.objects:
            o.hide_viewport = True
            o.hide_render = True
    # Keep obj_bridges visible in Blender review renders (clearly labelled in the notes as preview-only, NOT in terminal glTF!)
    obj_bridges.hide_viewport = False
    obj_bridges.hide_render = False

    # 3b. Apply any hand-made part overrides from terminal/manual/*.blend!
    manual_dir = os.path.join(TERM_DIR, "manual")
    apply_manual_overrides({0: col_lod0, 1: col_lod1, 2: col_lod2}, mats, manual_dir)

    tris_0 = sum(_mesh_tri_count(o) for o in col_lod0.objects)
    tris_1 = sum(_mesh_tri_count(o) for o in col_lod1.objects)
    tris_2 = sum(_mesh_tri_count(o) for o in col_lod2.objects)
    print(f"Final Terminal Totals (post-manual): LOD0={tris_0:,} tris, LOD1={tris_1:,} tris, LOD2={tris_2:,} tris")

    # Export glTF 2.0 Terminal LODs (LOD0 & LOD1 on 4K native sheets; LOD2 on dedicated 1K copies; 6 always-on SDK lights on ALL LODs!)
    if not no_gltf:
        export_gltf_lod_collection(col_lod0, "KPBG_Terminal_LOD0", gltf_dir, "kpbg_terminal_LOD0.gltf", mats, use_1k_textures=False, include_sdk_lights=True)
        export_gltf_lod_collection(col_lod1, "KPBG_Terminal_LOD1", gltf_dir, "kpbg_terminal_LOD1.gltf", mats, use_1k_textures=False, include_sdk_lights=True)
        export_gltf_lod_collection(col_lod2, "KPBG_Terminal_LOD2", gltf_dir, "kpbg_terminal_LOD2.gltf", mats, use_1k_textures=True, include_sdk_lights=True)
        # Export companion SimObject kpbg_terminal_lights (all 34 switchable exterior & scheduled interior lights!)
        sim_script = os.path.join(TERM_DIR, "make_lights_simobject.py")
        if os.path.exists(sim_script):
            subprocess.run(["python", sim_script, os.path.join(out_dir, "simobject", "kpbg_terminal_lights")], check=True)
        # Separate optional bridges export behind --export-bridges flag (design note!)
        if export_bridges:
            br_dir = os.path.join(out_dir, "gltf-bridges")
            br_tex = os.path.join(br_dir, "textures")
            os.makedirs(br_tex, exist_ok=True)
            export_gltf_lod(obj_bridges, br_dir, "kpbg_jetbridges_optional.gltf", mats, include_sdk_lights=False)
            # Copy detail mottle + MSFS XML sidecar alongside gltf-bridges textures
            import shutil
            for fn in ("kpbg_detail_mottle.png", "kpbg_detail_mottle.png.xml"):
                shutil.copy2(os.path.join(tex_dir, fn), os.path.join(br_tex, fn))

    # 4. Build surrounding apron/curb site context & practical dusk lights
    build_render_site_context(col_site)
    dusk_lights = build_dusk_practical_lights(col_cam)
    configure_cycles(scene, quick=quick)

    # 5. Setup Cameras (4 sides Day + 4 sides Dusk + High Oblique + Roof Plan + 6 Close-ups = 16 renders!)
    cam_specs = [
        # Four apron/eye-height exterior sides
        ("Cam_North_Landside", (-34, 114, 5.2),  (2, 18, 6.4),    24.0, False, 0),
        ("Cam_South_Airside",  (-16, -162, 6.0), (2, -54, 6.5),   24.0, False, 0),
        ("Cam_West_Side",      (-118, -18, 5.0), (-34, -18, 6.2), 28.0, False, 0),
        ("Cam_East_Side",      (124, -22, 5.2),  (42, -20, 6.2),  28.0, False, 0),
        # High oblique (~300m distance/altitude daylight check) & Roof Plan (exact 1:1 framing matching survey!)
        ("Cam_High_Oblique",   (-160, -215, 182), (2, -16, 5),    35.0, False, 0),
        ("Cam_Roof_Plan",      (2, -22, 260),     (2, -22, 0),    50.0, True, 245.0),
        # Four original Close-ups
        ("Cam_Close_Entrance", (-30, 68, 3.2),   (-6, 31, 5.6),   30.0, False, 0),
        ("Cam_Close_JetBridge", (-44, -104, 3.0), (-26, -78, 3.8), 34.0, False, 0),
        ("Cam_Close_WallBase", (-54, 34, 1.9),   (-36, 20, 2.8),  38.0, False, 0),
        ("Cam_Close_RoofEquip", (56, -42, 21.0), (26, -16, 7.5),  34.0, False, 0),
        # TWO NEW ROOF CLOSE-UPS required by design note!
        ("Cam_Close_Roof_Concourse", (52, -52, 22.5), (14, -44, 11.2), 36.0, False, 0),
        ("Cam_Close_Roof_2007",      (-28, 48, 25.0), (6, 12, 12.2),   36.0, False, 0),
        # FOUR OBLIQUE AIRSIDE DUSK GLAZING PARALLAX CLOSE-UPS (15m off south wall y=-63 -> y=-78, ~42 deg oblique, z=1.7m & 6.0m, bridge-free!)
        ("Cam_Close_Glazing_1", (-14.0, -78.0, 1.7), (2.5, -63.0, 6.8),  38.0, False, 0),
        ("Cam_Close_Glazing_2", (-14.0, -78.0, 6.0), (2.5, -63.0, 7.2),  38.0, False, 0),
        ("Cam_Close_Glazing_3", (32.0,  -78.0, 1.7), (15.5, -63.0, 6.8), 38.0, False, 0),
        ("Cam_Close_Glazing_4", (32.0,  -78.0, 6.0), (15.5, -63.0, 7.2), 38.0, False, 0),
        # FOUR STRAIGHT-ON SIGN ASPECT-RATIO VERIFICATION CAMERAS!
        ("Cam_Sign_Monument",   (-24.5, 54.0, 2.25),  (-24.5, 45.2, 2.15),  38.0, False, 0),
        ("Cam_Sign_Departures", (-39.75, 39.2, 5.05), (-39.75, 31.6, 5.05), 45.0, False, 0),
        ("Cam_Sign_Arrivals",   (42.75, 39.2, 5.05),  (42.75, 31.6, 5.05),  45.0, False, 0),
        ("Cam_Sign_Gate3",      (GATE3_X, -72.0, 9.28), (GATE3_X, -66.5, 9.28), 48.0, False, 0),
        # GATE 3 NIGHT COMPARISON CAMERA (matches in-sim close-sheet / 0deff657 view showing Bays 7-9 + doors below!)
        ("Cam_Gate3_Night",     (GATE3_X, -82.5, 5.1),  (GATE3_X, -62.5, 6.2),  35.0, False, 0),
    ]
    cams = {}
    for cname, loc, tgt, lens, ortho, oscale in cam_specs:
        cams[cname] = add_camera(cname, loc, tgt, lens, col_cam, ortho=ortho, ortho_scale=oscale)

    # Save .blend with daylight state, South Airside camera active, and strictly relative (//) paths!
    setup_sky(scene, is_dusk=False)
    set_emissive_strength(mats, 0.0)
    set_lights_enabled(dusk_lights, False)
    scene.camera = cams["Cam_South_Airside"]
    blend_path = os.path.join(out_dir, "terminal.blend")
    make_all_paths_relative(blend_path)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, relative_remap=False)
    print(f"Saved {blend_path} (all paths relative)")

    if export_only:
        print(f"EXPORT-ONLY DONE. Terminal LOD0={tris_0:,} tris, LOD1={tris_1:,} tris, LOD2={tris_2:,} tris; Optional Bridges={tris_br:,} tris.")
        return

    # 6. Render Pass Schedule (16 total renders at 1920x1080 64spp!)
    rx, ry = (1280, 720) if quick else (1920, 1080)
    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.resolution_percentage = 100

    day_jobs = [
        ("Cam_North_Landside",       "kpbg-terminal-north-day.png"),
        ("Cam_South_Airside",        "kpbg-terminal-south-day.png"),
        ("Cam_West_Side",            "kpbg-terminal-west-day.png"),
        ("Cam_East_Side",            "kpbg-terminal-east-day.png"),
        ("Cam_High_Oblique",         "kpbg-terminal-oblique-day.png"),
        ("Cam_Roof_Plan",            "kpbg-terminal-roof-plan.png"),
        ("Cam_Close_Entrance",       "kpbg-terminal-close-entrance.png"),
        ("Cam_Close_JetBridge",      "kpbg-terminal-close-jetbridge.png"),
        ("Cam_Close_WallBase",       "kpbg-terminal-close-wallbase.png"),
        ("Cam_Close_RoofEquip",      "kpbg-terminal-close-roofequip.png"),
        ("Cam_Close_Roof_Concourse", "kpbg-terminal-close-roof-concourse.png"),
        ("Cam_Close_Roof_2007",      "kpbg-terminal-close-roof-2007.png"),
    ]
    dusk_jobs = [
        ("Cam_North_Landside",  "kpbg-terminal-north-dusk.png"),
        ("Cam_South_Airside",   "kpbg-terminal-south-dusk.png"),
        ("Cam_West_Side",       "kpbg-terminal-west-dusk.png"),
        ("Cam_East_Side",       "kpbg-terminal-east-dusk.png"),
    ]
    glazing_dusk_jobs = [
        ("Cam_Close_Glazing_1", "kpbg-terminal-close-glazing-interior-1.png"),
        ("Cam_Close_Glazing_2", "kpbg-terminal-close-glazing-interior-2.png"),
        ("Cam_Close_Glazing_3", "kpbg-terminal-close-glazing-interior-3.png"),
        ("Cam_Close_Glazing_4", "kpbg-terminal-close-glazing-interior-4.png"),
    ]

    if quick:
        day_jobs = [j for j in day_jobs if j[0] in (
            "Cam_Roof_Plan", "Cam_Close_Roof_Concourse", "Cam_Close_Roof_2007",
            "Cam_Close_RoofEquip", "Cam_High_Oblique", "Cam_North_Landside", "Cam_South_Airside"
        )]
        dusk_jobs = [j for j in dusk_jobs if j[0] in ("Cam_North_Landside", "Cam_South_Airside")]
    if dusk_only:
        day_jobs = []
    if interior_pass:
        # design note fast verification pass: 1 daylight airside check + 1 dusk airside check + all 4 AFTER interior glazing close-ups!
        day_jobs = [("Cam_South_Airside", "kpbg-terminal-south-day.png")]
        dusk_jobs = [
            ("Cam_South_Airside", "kpbg-terminal-south-dusk.png"),
            ("Cam_West_Side",     "kpbg-terminal-west-dusk.png"),
            ("Cam_East_Side",     "kpbg-terminal-east-dusk.png"),
        ]
    if pass_4k:
        # 4K + Furniture + People + Sign Aspect-Ratio + Shingle Roof verification pass!
        day_jobs = [
            ("Cam_Close_Entrance",       "kpbg-terminal-close-entrance.png"),
            ("Cam_Close_Roof_2007",      "kpbg-terminal-close-roof-2007.png"),
            ("Cam_Sign_Monument",        "kpbg-terminal-sign-monument.png"),
            ("Cam_Sign_Departures",      "kpbg-terminal-sign-departures.png"),
            ("Cam_Sign_Arrivals",        "kpbg-terminal-sign-arrivals.png"),
            ("Cam_South_Airside",        "kpbg-terminal-south-day.png"),
            ("Cam_Close_WallBase",       "kpbg-terminal-close-wallbase.png"),
            ("Cam_Close_Roof_Concourse", "kpbg-terminal-close-roof-concourse.png"),
        ]
        dusk_jobs = [
            ("Cam_Sign_Gate3",    "kpbg-terminal-sign-gate3.png"),
            ("Cam_South_Airside", "kpbg-terminal-south-dusk.png"),
        ]
    if monument_proof:
        # Fast targeted daylight verification of manual monument sign override (straight-on + entrance context)
        day_jobs = [
            ("Cam_Sign_Monument",  "kpbg-terminal-sign-monument.png"),
            ("Cam_Close_Entrance", "kpbg-terminal-close-entrance.png"),
        ]
        dusk_jobs = []
        glazing_dusk_jobs = []

    if gate3_night_proof:
        # Targeted night comparison of Gate 3 at 22:00 (full interior ON) vs 03:00 (Interior_Half OFF!)
        nt_w = scene.world.node_tree
        nt_w.nodes.clear()
        w_out = nt_w.nodes.new("ShaderNodeOutputWorld")
        w_bg = nt_w.nodes.new("ShaderNodeBackground")
        w_bg.inputs["Color"].default_value = (0.012, 0.018, 0.032, 1.0)
        w_bg.inputs["Strength"].default_value = 0.025
        nt_w.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])
        scene.view_settings.exposure = 0.25
        scene.camera = cams["Cam_Gate3_Night"]
        obj_bridges.hide_render = True

        # Calibrate Cycles emissives so 420 cd/m^2 LED strips read bright and ~14-18 cd/m^2 floor/wall indirect bounce
        # lets the 22 real omnidirectional point lights drive the ~1/3 overall brightness drop from 22:00 -> 03:00!
        set_emissive_strength(mats, 2.8)
        for m in mats:
            if m.name == "KPBG_Terminal_Interior_Lit":
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    bsdf.inputs["Emission Strength"].default_value = 2.4
            elif m.name == "KPBG_Terminal_Sign_Lit":
                bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf:
                    bsdf.inputs["Emission Strength"].default_value = 2.4

        # 1) 22:00 Full Interior Lighting (ALL 22 interior lights + ALL 66 ceiling LED bars + 8 drum pendants ON!)
        set_lights_enabled(dusk_lights, True)
        obj_int_half_prev.hide_render = False
        scene.render.filepath = os.path.join(out_dir, "kpbg-terminal-gate3-2200.png")
        print(f"Rendering NIGHT 22:00 Gate 3 comparison ({rx}x{ry})...")
        bpy.ops.render.render(write_still=True)

        # 2) 03:00 Half-Interior Overnight Rule (`Interior_Half` hidden: 33 East-row LED bars + 4 odd pendants + 11 ConcHalf lights OFF!)
        for lo in dusk_lights:
            if lo.name.startswith("ConcHalf_"):
                lo.hide_render = True
        obj_int_half_prev.hide_render = True
        scene.render.filepath = os.path.join(out_dir, "kpbg-terminal-gate3-0300.png")
        print(f"Rendering NIGHT 03:00 Gate 3 comparison ({rx}x{ry})...")
        bpy.ops.render.render(write_still=True)

        obj_int_half_prev.hide_render = False
        obj_bridges.hide_render = False
        print(f"GATE3 NIGHT PROOF DONE. Terminal LOD0={tris_0:,} tris, LOD1={tris_1:,} tris, LOD2={tris_2:,} tris.")
        return

    # Day renders
    if day_jobs:
        setup_sky(scene, is_dusk=False)
        set_emissive_strength(mats, 0.0)
        set_lights_enabled(dusk_lights, False)
        for cname, fname in day_jobs:
            scene.camera = cams[cname]
            scene.render.filepath = os.path.join(out_dir, fname)
            print(f"Rendering DAY {fname} ({rx}x{ry})...")
            bpy.ops.render.render(write_still=True)

    # Dusk renders (4 exterior sides w/ preview bridges, then 4 oblique airside glazing close-ups w/ bridges hidden!)
    if dusk_jobs or glazing_dusk_jobs:
        setup_sky(scene, is_dusk=True)
        set_emissive_strength(mats, 2.8)
        set_lights_enabled(dusk_lights, True)
        for cname, fname in dusk_jobs:
            scene.camera = cams[cname]
            scene.render.filepath = os.path.join(out_dir, fname)
            print(f"Rendering DUSK {fname} ({rx}x{ry})...")
            bpy.ops.render.render(write_still=True)

        if glazing_dusk_jobs:
            obj_bridges.hide_render = True
            for cname, fname in glazing_dusk_jobs:
                scene.camera = cams[cname]
                scene.render.filepath = os.path.join(out_dir, fname)
                print(f"Rendering DUSK GLAZING CLOSEUP {fname} ({rx}x{ry})...")
                bpy.ops.render.render(write_still=True)
            obj_bridges.hide_render = False

    print(f"DONE. Terminal LOD0={tris_0:,} tris, LOD1={tris_1:,} tris, LOD2={tris_2:,} tris; Optional Bridges={tris_br:,} tris.")


if __name__ == "__main__":
    main()
