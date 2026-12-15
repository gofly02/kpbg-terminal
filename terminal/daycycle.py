"""
KPBG Terminal — 24-Hour Solar Day-Cycle Animation Renderer & Assembler (Blender 5.1)

Renders a perfectly looping 144-frame (10 min/frame) 24-hour cycle starting at
10:00 EST on December 14 at Plattsburgh International Airport (44.669 N, 73.472 W),
with true NOAA solar ephemeris, terminal orientation from GATES.md (landside +Y
faces 337.472 deg True), physical Nishita/Multiple-Scattering sky blended smoothly
into dark-blue night ambient, civil-twilight building light fade curves, and gentle
auto-exposure.

Usage:
  # 1. Print solar ephemeris table & render 7 diagnostic key frames:
  blender --background terminal/out/terminal.blend --python terminal/daycycle.py -- --test-frames

  # 2. Render all 144 frames and assemble MP4 + GIF:
  blender --background terminal/out/terminal.blend --python terminal/daycycle.py -- --render-all

  # 3. Re-assemble MP4 + GIF from existing PNG frames without re-rendering:
  blender --background --python terminal/daycycle.py -- --assemble-only
"""

import math
import os
import sys
import time
import bpy
from mathutils import Vector


# ---------------------------------------------------------------------------
# Constants: KPBG Site, Orientation & Loop Spec
# ---------------------------------------------------------------------------
LAT_DEG = 44.669         # 44.669 N (Plattsburgh International Airport)
LON_DEG = -73.472        # 73.472 W
TZ_OFFSET = -5.0         # US Eastern Standard Time (UTC-5)
DOY_DEC14 = 348          # December 14 (non-leap year: 31+28+31+30+31+30+31+31+30+31+30+14)

# From terminal/GATES.md: Blender local +Y (landside) faces 337.472 deg True.
# Empirically verified in Blender 5.1 ShaderNodeTexSky (MULTIPLE_SCATTERING):
#   sun_rotation = 0 deg -> sun at +Y; sun_rotation = +90 deg -> sun at +X (CW from +Y).
# Therefore: sun_rotation_deg = (az_true_deg - 337.472) % 360 = (az_true_deg + 22.528) % 360.
LANDSIDE_HEADING_TRUE = 337.472

N_FRAMES = 144           # 10 minutes per frame = exactly 24 hours; frame N == frame 0 (not duplicated)
START_MINUTE = 10 * 60   # 10:00 EST
STEP_MINUTES = 10
FPS = 18                 # 144 / 18 = 8.0 s seamless loop (within 15-20 fps spec)
RES_X = 960
RES_Y = 540

# Fixed 3/4 Airside Hero Camera (SE-Airside elevated view):
# Shows full airside south concourse facade (Gates 1-4, V-struts, curved airfoil canopy,
# backlit GATE cabinets, interior furniture/people), Gate 4 walkway & preview jet bridges,
# concourse roof, 2007 shingle roofs & brick cupolas, apron shadows, and wide sky.
# Looking WNW (~295 deg T): morning sun front-lights the facade from behind-left,
# noon sun rakes diagonally across the facade & roofs, and winter sunset glows
# warm amber/gold in the left horizon sky behind the west wing!
CAM_LOC = (104.0, -142.0, 22.5)
CAM_TGT = (-4.0, -28.0, 7.2)
CAM_LENS_MM = 27.0

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(SCRIPT_DIR, "out")
FRAMES_DIR = os.path.join(OUT_DIR, "_daycycle_frames")
TEST_DIR = os.path.join(OUT_DIR, "_daycycle_test")
OUT_MP4 = os.path.join(OUT_DIR, "kpbg-terminal-daycycle.mp4")
OUT_GIF = os.path.join(OUT_DIR, "kpbg-terminal-daycycle.gif")


# ---------------------------------------------------------------------------
# NOAA General Solar Position Equations
# ---------------------------------------------------------------------------
def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 0.0 if x < edge0 else 1.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def solar_position_noaa(hour_local: float, doy: int = DOY_DEC14,
                        lat_deg: float = LAT_DEG, lon_deg: float = LON_DEG,
                        tz: float = TZ_OFFSET):
    """Return (azimuth_true_deg, elevation_geom_deg, elevation_apparent_deg) via NOAA formulas."""
    gamma = (2.0 * math.pi / 365.0) * (doy - 1 + (hour_local - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2.0 * gamma)
        - 0.040849 * math.sin(2.0 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2.0 * gamma)
        + 0.000907 * math.sin(2.0 * gamma)
        - 0.002697 * math.cos(3.0 * gamma)
        + 0.001480 * math.sin(3.0 * gamma)
    )
    time_offset = eqtime + 4.0 * lon_deg - 60.0 * tz
    tst = hour_local * 60.0 + time_offset
    ha_deg = tst / 4.0 - 180.0
    ha = math.radians(ha_deg)
    lat = math.radians(lat_deg)

    sin_el = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    sin_el = max(-1.0, min(1.0, sin_el))
    el_geom = math.degrees(math.asin(sin_el))

    # Standard NOAA atmospheric refraction near and above horizon
    if el_geom > 85.0:
        refr = 0.0
    elif el_geom > 5.0:
        te = math.tan(math.radians(el_geom))
        refr = (58.1 / te - 0.07 / (te ** 3) + 0.000086 / (te ** 5)) / 3600.0
    elif el_geom > -0.575:
        refr = (1735.0 + el_geom * (-518.2 + el_geom * (103.4 + el_geom * (-12.79 + el_geom * 0.711)))) / 3600.0
    elif el_geom > -1.5:
        # Smooth taper to 0 below -0.575 deg
        r0 = (1735.0 - 0.575 * (-518.2 - 0.575 * (103.4 - 0.575 * (-12.79 - 0.575 * 0.711)))) / 3600.0
        refr = r0 * smoothstep(-1.5, -0.575, el_geom)
    else:
        refr = 0.0

    el_app = el_geom + refr

    # Unambiguous atan2 True Azimuth (CW from True North: 0=N, 90=E, 180=S, 270=W)
    east = -math.cos(decl) * math.sin(ha)
    north = math.sin(decl) * math.cos(lat) - math.cos(decl) * math.sin(lat) * math.cos(ha)
    az_true = (math.degrees(math.atan2(east, north)) + 360.0) % 360.0
    return az_true, el_geom, el_app


def building_light_factor(local_minutes: int, el_geom: float) -> float:
    """
    Photocell-driven smooth 0..1 intensity factor for building practical lights & emissives:
    - Dusk (afternoon, local_minutes >= 720): fade ON smoothly from sun elev +0.5 deg -> -4.0 deg
      (around 16:05..16:35 EST, right at sunset into civil twilight — zero dark-unlit frames!).
    - All night: stay ON at 1.0.
    - Dawn (morning, local_minutes < 720): fade OFF smoothly from sun elev -1.5 deg -> +3.5 deg
      (around 07:18..07:52 EST, after morning daylight is bright!).
    """
    m = local_minutes % 1440
    if m >= 720:
        # Afternoon/evening: sun descending -> turns ON as el drops from +0.5 down to -4.0 deg
        return 1.0 - smoothstep(-4.0, 0.5, el_geom)
    # Night/morning: sun rising -> turns OFF as el rises from -1.5 up to +3.5 deg
    return 1.0 - smoothstep(-1.5, 3.5, el_geom)


def auto_exposure_ev(el_geom: float) -> float:
    """
    Gentle auto-exposure curve (EV) driven smoothly by solar elevation:
    - Solar noon (+22 deg):      -0.22 EV (crisp daylight, no blown-out white roofs)
    - Low sun (+6.5 deg):        +0.12 EV (seamless match to daytime frames)
    - Golden hour (+2 deg):      +0.44 EV
    - Horizon (0 deg):           +0.64 EV (luminous sunset/sunrise)
    - Mid civil twilight (-3):   +0.82 EV (keeps building & roofs readable in soft twilight blue)
    - Full night (<= -9 deg):    +0.68 EV (seamless match to deep-night frames)
    """
    if el_geom >= 6.5:
        t = smoothstep(6.5, 22.0, el_geom)
        return 0.12 - 0.34 * t
    if el_geom >= -2.5:
        t = smoothstep(-2.5, 6.5, el_geom)
        return 0.82 - 0.70 * t
    t = smoothstep(-9.0, -2.5, el_geom)
    return 0.68 + 0.14 * t


def compute_schedule():
    """Build full 144-frame schedule and verify sunrise/noon/sunset milestones."""
    sched = []
    for idx in range(N_FRAMES):
        mins = (START_MINUTE + idx * STEP_MINUTES) % 1440
        h = mins / 60.0
        az_true, el_geom, el_app = solar_position_noaa(h)
        sun_rot_deg = (az_true - LANDSIDE_HEADING_TRUE) % 360.0
        lgt = building_light_factor(mins, el_geom)
        ev = auto_exposure_ev(el_geom)
        sched.append({
            "frame": idx,
            "mins": mins,
            "time_str": f"{mins // 60:02d}:{mins % 60:02d}",
            "az_true": az_true,
            "el_geom": el_geom,
            "el_app": el_app,
            "sun_rot_deg": sun_rot_deg,
            "lights": lgt,
            "exposure": ev,
        })
    return sched


def print_solar_table(sched):
    # Check exact minute-level sunrise, noon, sunset
    noon_el, noon_m = max((solar_position_noaa(m / 60.0)[1], m) for m in range(1440))
    noon_az = solar_position_noaa(noon_m / 60.0)[0]
    sr_m = next(m for m in range(300, 600) if solar_position_noaa(m / 60.0)[1] >= -0.833)
    ss_m = next(m for m in range(800, 1200) if solar_position_noaa(m / 60.0)[1] <= -0.833)
    print("=== KPBG Solar Ephemeris Check (Dec 14, 44.669 N, 73.472 W, EST/UTC-5) ===")
    print(f"  Sunrise (-0.833 deg): {sr_m // 60:02d}:{sr_m % 60:02d} EST  (az={solar_position_noaa(sr_m / 60.0)[0]:.2f} deg T)")
    print(f"  Solar Noon:           {noon_m // 60:02d}:{noon_m % 60:02d} EST  (el={noon_el:.2f} deg, az={noon_az:.2f} deg T)")
    print(f"  Sunset  (-0.833 deg): {ss_m // 60:02d}:{ss_m % 60:02d} EST  (az={solar_position_noaa(ss_m / 60.0)[0]:.2f} deg T)")
    print(f"  Model +Y (landside):  {LANDSIDE_HEADING_TRUE:.3f} deg True -> sun_rot = (az_true + 22.528) % 360")
    print("")
    print(f"{'Frame':>5} | {'Local Time':>10} | {'Azimuth (deg T)':>15} | {'Elevation (deg)':>15} | {'Lights':>7} | {'Exp EV':>7}")
    print("-" * 74)
    for row in sched[::8]:
        print(
            f"{row['frame']:5d} | {row['time_str']} EST  | {row['az_true']:15.2f} | "
            f"{row['el_geom']:15.2f} | {row['lights'] * 100:6.0f}% | {row['exposure']:+7.2f}"
        )


# ---------------------------------------------------------------------------
# Blender Scene Configuration (GPU OPTIX Cycles, Sky + Night World, Camera)
# ---------------------------------------------------------------------------
def configure_render_engine(scene, samples: int = 36):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    use_gpu = False
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.get_devices()
            gpu_devs = [d for d in prefs.devices if d.type == dev_type]
            if gpu_devs:
                for d in prefs.devices:
                    d.use = (d.type == dev_type)
                scene.cycles.device = "GPU"
                use_gpu = True
                print(f"Cycles GPU enabled: {dev_type} ({[d.name for d in gpu_devs]})")
                break
        except Exception:
            pass
    if not use_gpu:
        scene.cycles.device = "CPU"
        print("Cycles fallback: CPU")

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 6
    scene.cycles.sample_clamp_indirect = 8.0

    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"


def setup_daycycle_camera(scene):
    cd = bpy.data.cameras.new("Cam_DayCycle_Hero")
    cd.type = "PERSP"
    cd.lens = CAM_LENS_MM
    cd.clip_start = 0.3
    cd.clip_end = 10000.0
    co = bpy.data.objects.new("Cam_DayCycle_Hero", cd)
    co.location = Vector(CAM_LOC)
    direction = Vector(CAM_TGT) - Vector(CAM_LOC)
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(co)
    scene.camera = co
    return co


def build_daycycle_world(scene):
    """
    Build a smooth physical world shader combining:
    1. ShaderNodeTexSky (MULTIPLE_SCATTERING) driven by exact NOAA sun_elevation & sun_rotation.
    2. Dark-blue night sky vertical gradient (for Camera Rays) + gentle cool-blue moonlight
       ambient fill (for Diffuse/Glossy non-camera rays) added seamlessly below civil twilight,
       so night frames stay rich dark blue and architectural forms remain clearly readable.
    """
    if scene.world is None:
        scene.world = bpy.data.worlds.new("KPBG_DayCycle_World")
    nt = scene.world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    add_sh = nt.nodes.new("ShaderNodeAddShader")

    # Branch 1: Physical Multiple-Scattering Sun + Sky
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = True
    sky.sun_size = math.radians(0.545)
    sky.sun_intensity = 1.0
    sky.air_density = 1.15
    sky.aerosol_density = 1.0
    sky.ozone_density = 1.8
    bg_day = nt.nodes.new("ShaderNodeBackground")
    bg_day.inputs["Strength"].default_value = 0.075
    nt.links.new(sky.outputs["Color"], bg_day.inputs["Color"])

    # Branch 2: Readable Dark-Blue Night Sky (Camera) + Subtle Cool Moonlight Bounce (Illumination)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Smooth vertical gradient from horizon (Z=0) to upper sky (Z=0.42)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 0.42
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    # Horizon deep indigo-blue -> Zenith dark midnight blue
    mix_night_col = nt.nodes.new("ShaderNodeMix")
    mix_night_col.data_type = "RGBA"
    mix_night_col.inputs[6].default_value = (0.015, 0.032, 0.075, 1.0)  # horizon
    mix_night_col.inputs[7].default_value = (0.004, 0.010, 0.030, 1.0)  # zenith
    nt.links.new(mr.outputs["Result"], mix_night_col.inputs["Factor"])

    bg_night_cam = nt.nodes.new("ShaderNodeBackground")
    bg_night_cam.inputs["Strength"].default_value = 0.0
    nt.links.new(mix_night_col.outputs[2], bg_night_cam.inputs["Color"])

    bg_night_amb = nt.nodes.new("ShaderNodeBackground")
    bg_night_amb.inputs["Color"].default_value = (0.045, 0.078, 0.165, 1.0)
    bg_night_amb.inputs["Strength"].default_value = 0.0

    lp = nt.nodes.new("ShaderNodeLightPath")
    mix_night_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix_night_sh.inputs["Fac"])
    nt.links.new(bg_night_amb.outputs["Background"], mix_night_sh.inputs[1])
    nt.links.new(bg_night_cam.outputs["Background"], mix_night_sh.inputs[2])

    nt.links.new(bg_day.outputs["Background"], add_sh.inputs[0])
    nt.links.new(mix_night_sh.outputs["Shader"], add_sh.inputs[1])
    nt.links.new(add_sh.outputs["Shader"], out.inputs["Surface"])

    return {
        "sky": sky,
        "bg_day": bg_day,
        "bg_night_cam": bg_night_cam,
        "bg_night_amb": bg_night_amb,
    }


def collect_practical_lights_and_emissives():
    """Capture baseline light energies and emissive Principled BSDF nodes."""
    base_lights = []
    for obj in bpy.data.objects:
        if obj.type == "LIGHT":
            base_lights.append((obj, float(obj.data.energy)))
            obj.hide_viewport = False

    emissive_bsdfs = []
    for mat_name in ("KPBG_Terminal_Walls", "KPBG_Terminal_Glass"):
        m = bpy.data.materials.get(mat_name)
        if m and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    emissive_bsdfs.append(n)
    return base_lights, emissive_bsdfs


def apply_frame_state(scene, world_nodes, base_lights, emissive_bsdfs, row):
    el_geom = row["el_geom"]
    el_app = row["el_app"]
    sun_rot_deg = row["sun_rot_deg"]
    lgt = row["lights"]

    sky = world_nodes["sky"]
    bg_day = world_nodes["bg_day"]
    bg_night_cam = world_nodes["bg_night_cam"]
    bg_night_amb = world_nodes["bg_night_amb"]

    # 1. Solar Sky (Multiple Scattering)
    # Clamp sky elevation smoothly at -12 deg to keep shader well-behaved in deep night
    sky.sun_elevation = math.radians(max(-12.0, el_app))
    sky.sun_rotation = math.radians(sun_rot_deg)

    # Slightly warmer/hazier atmosphere near golden hour & twilight, crisper at winter noon
    t_low = 1.0 - smoothstep(0.0, 12.0, el_geom)
    sky.air_density = 1.10 + 0.45 * t_low
    sky.aerosol_density = 0.85 + 0.65 * t_low
    sky.ozone_density = 1.6 + 0.6 * t_low

    # Smoothly compensate physical TexSky's steep radiance drop across civil twilight (+3 -> -6 deg)
    # so the building and sky transition smoothly through soft blue civil twilight (~30 min after sunset)
    # with zero abrupt dark drop before settling into the night sky below -9 deg!
    day_vis = smoothstep(-9.5, -5.5, el_geom)
    # Smooth twilight radiance lift peaking near -2.5 deg (civil twilight), zero above +6.5 deg!
    t_twi_in = 1.0 - smoothstep(-2.5, 6.5, el_geom)
    t_twi_out = smoothstep(-8.0, -2.5, el_geom)
    twi_bell = t_twi_in * t_twi_out
    bg_day.inputs["Strength"].default_value = (0.075 + 0.24 * twi_bell) * day_vis

    # 2. Soft Twilight-Blue -> Deep Night-Blue Sky & Moonlight Ambient
    # Ramps in starting at +1.5 deg with a soft twilight-blue bell around -2..-4 deg so civil
    # twilight keeps the roofs & facade clearly readable in soft blue light through ~16:50,
    # then settles smoothly to exact night values (0.90 cam / 0.28 amb) by -9.0 deg!
    night_fac = 1.0 - smoothstep(-9.0, 1.5, el_geom)
    twi_blue_fill = (1.0 - smoothstep(-2.0, 2.0, el_geom)) * smoothstep(-8.5, -3.0, el_geom)
    bg_night_cam.inputs["Strength"].default_value = 0.90 * night_fac + 0.95 * twi_blue_fill
    bg_night_amb.inputs["Strength"].default_value = 0.28 * night_fac + 0.55 * twi_blue_fill

    # 3. Building Practical Lights & Emissive Materials (smooth 20-min twilight ramps)
    em_strength = 2.8 * lgt
    for bsdf in emissive_bsdfs:
        bsdf.inputs["Emission Strength"].default_value = em_strength

    lgt_enabled = (lgt > 0.002)
    for obj, base_e in base_lights:
        obj.hide_render = not lgt_enabled
        obj.data.energy = base_e * lgt

    # 4. Gentle Auto-Exposure Curve
    scene.view_settings.exposure = row["exposure"]


# ---------------------------------------------------------------------------
# MP4 (Blender Built-in VSE FFmpeg H.264) & GIF (Pillow Adaptive Dithered)
# ---------------------------------------------------------------------------
def assemble_mp4_blender_vse(frames_dir: str, out_mp4: str, n_frames: int = N_FRAMES, fps: int = FPS):
    """Assemble PNG frame sequence into H.264 MP4 using Blender's built-in FFmpeg encoder."""
    vse_scene = bpy.data.scenes.new("DayCycle_VSE_Encode")
    vse_scene.render.resolution_x = RES_X
    vse_scene.render.resolution_y = RES_Y
    vse_scene.render.resolution_percentage = 100
    vse_scene.render.fps = fps
    vse_scene.render.fps_base = 1.0
    vse_scene.frame_start = 1
    vse_scene.frame_end = n_frames

    # Preserve exact rendered sRGB pixel values through VSE (Standard view transform, 0 exposure)
    vse_scene.view_settings.view_transform = "Standard"
    vse_scene.view_settings.look = "None"
    vse_scene.view_settings.exposure = 0.0
    vse_scene.view_settings.gamma = 1.0

    vse_scene.sequence_editor_create()
    se = vse_scene.sequence_editor
    first_frame = os.path.join(frames_dir, "frame_000.png")
    # Blender 5.x uses se.strips (fallback se.sequences for older APIs)
    strips_api = se.strips if hasattr(se, "strips") else se.sequences
    strip = strips_api.new_image(name="DayCycleSeq", filepath=first_frame, channel=1, frame_start=1)
    for i in range(1, n_frames):
        strip.elements.append(f"frame_{i:03d}.png")

    if hasattr(vse_scene.render.image_settings, "media_type"):
        vse_scene.render.image_settings.media_type = "VIDEO"
    else:
        vse_scene.render.image_settings.file_format = "FFMPEG"
    vse_scene.render.ffmpeg.format = "MPEG4"
    vse_scene.render.ffmpeg.codec = "H264"
    vse_scene.render.ffmpeg.constant_rate_factor = "HIGH"
    vse_scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    vse_scene.render.ffmpeg.gopsize = 18
    vse_scene.render.ffmpeg.audio_codec = "NONE"
    vse_scene.render.filepath = out_mp4

    old_scene = bpy.context.window.scene if bpy.context.window else None
    bpy.context.scene.render.use_sequencer = True
    vse_scene.render.use_sequencer = True
    bpy.ops.render.render(animation=True, scene=vse_scene.name)
    bpy.data.scenes.remove(vse_scene)
    if old_scene and old_scene.name in bpy.data.scenes:
        bpy.context.window.scene = old_scene

    sz_mb = os.path.getsize(out_mp4) / (1024.0 * 1024.0)
    print(f"Assembled MP4: {out_mp4} ({sz_mb:.2f} MB, {n_frames} frames @ {fps} fps)")


def assemble_gif_pillow(frames_dir: str, out_gif: str, n_frames: int = N_FRAMES, fps: int = FPS,
                        max_mb: float = 24.5):
    """
    Assemble high-quality looping GIF via system Python Pillow with adaptive 256-color
    per-frame palettes (Floyd-Steinberg dithering) so every sky phase retains smooth
    gradients with zero cross-day palette starvation, keeping file size strictly < 25 MB.
    """
    import subprocess
    helper = r"""
import os, sys
from PIL import Image
frames_dir, out_gif, n_frames, fps, max_mb = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
duration_ms = int(round(1000.0 / fps))
rgb_frames = []
for i in range(n_frames):
    with Image.open(os.path.join(frames_dir, f"frame_{i:03d}.png")) as im:
        rgb_frames.append(im.convert("RGB"))
for n_colors in (256, 192, 160):
    pal_frames = []
    for im in rgb_frames:
        # Two-step quantize: Pillow only applies Floyd-Steinberg dithering when a palette image is supplied!
        pal = im.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pal_frames.append(im.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG))
    pal_frames[0].save(
        out_gif,
        save_all=True,
        append_images=pal_frames[1:],
        optimize=True,
        duration=duration_ms,
        loop=0,
        disposal=1,
    )
    sz_mb = os.path.getsize(out_gif) / (1024.0 * 1024.0)
    print(f"Assembled GIF ({n_colors} colors/frame, FS-dithered): {out_gif} ({sz_mb:.2f} MB, {n_frames} frames @ {fps} fps)")
    if sz_mb <= max_mb:
        break
    print(f"  GIF {sz_mb:.2f} MB > {max_mb:.1f} MB target; retrying with fewer colors...")
"""
    subprocess.run(
        ["python", "-c", helper, frames_dir, out_gif, str(n_frames), str(fps), str(max_mb)],
        check=True,
    )
    return os.path.getsize(out_gif) / (1024.0 * 1024.0)


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------
def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    test_frames = "--test-frames" in argv
    render_all = "--render-all" in argv
    assemble_only = "--assemble-only" in argv
    samples = 36
    frame_subset = None
    for i, a in enumerate(argv):
        if a == "--samples" and i + 1 < len(argv):
            samples = int(argv[i + 1])
        elif a == "--frames" and i + 1 < len(argv):
            frame_subset = []
            for part in argv[i + 1].split(","):
                if "-" in part:
                    a0, a1 = part.split("-", 1)
                    frame_subset.extend(range(int(a0), int(a1) + 1))
                else:
                    frame_subset.append(int(part))
            frame_subset = sorted(set(i for i in frame_subset if 0 <= i < N_FRAMES))
    if not (test_frames or render_all or assemble_only or frame_subset):
        render_all = True
    return test_frames, render_all, assemble_only, samples, frame_subset


def main():
    test_frames, render_all, assemble_only, samples, frame_subset = parse_args()
    sched = compute_schedule()
    print_solar_table(sched)

    if assemble_only:
        assemble_mp4_blender_vse(FRAMES_DIR, OUT_MP4)
        assemble_gif_pillow(FRAMES_DIR, OUT_GIF)
        return

    scene = bpy.context.scene
    configure_render_engine(scene, samples=samples)
    setup_daycycle_camera(scene)
    world_nodes = build_daycycle_world(scene)
    base_lights, emissive_bsdfs = collect_practical_lights_and_emissives()

    # Ensure LOD0 & preview jet bridges are visible, LOD1/LOD2 hidden (works with both modular & legacy scenes)
    for col_name, hide in (
        ("Terminal_LOD0", False),
        ("Optional_JetBridges_Preview", False),
        ("Terminal_LOD1", True),
        ("Terminal_LOD2", True),
        ("Terminal_LOD1_LOD2", True),
    ):
        col = bpy.data.collections.get(col_name)
        if col:
            for o in col.objects:
                o.hide_render = hide
                o.hide_viewport = hide
    for name, hide in (
        ("KPBG_Terminal_LOD0", False),
        ("KPBG_JetBridges_Optional", False),
        ("KPBG_Terminal_LOD1", True),
        ("KPBG_Terminal_LOD2", True),
    ):
        o = bpy.data.objects.get(name)
        if o:
            o.hide_render = hide
            o.hide_viewport = hide

    if test_frames:
        os.makedirs(TEST_DIR, exist_ok=True)
        diag_indices = [0, 11, 37, 40, 90, 129, 131]
        t0 = time.time()
        for idx in diag_indices:
            row = sched[idx]
            apply_frame_state(scene, world_nodes, base_lights, emissive_bsdfs, row)
            out_fp = os.path.join(TEST_DIR, f"test_f{idx:03d}_{row['time_str'].replace(':', '')}.png")
            scene.render.filepath = out_fp
            ft = time.time()
            bpy.ops.render.render(write_still=True)
            print(
                f"  [TEST] frame {idx:03d} ({row['time_str']} EST, az={row['az_true']:.1f}, "
                f"el={row['el_geom']:.2f}, lgt={row['lights']*100:.0f}%, ev={row['exposure']:+.2f}) "
                f"-> {os.path.basename(out_fp)} ({time.time() - ft:.2f}s)"
            )
        print(f"Test frames complete in {time.time() - t0:.1f}s -> {TEST_DIR}")
        return

    if frame_subset:
        os.makedirs(FRAMES_DIR, exist_ok=True)
        t0 = time.time()
        for k, idx in enumerate(frame_subset):
            row = sched[idx]
            apply_frame_state(scene, world_nodes, base_lights, emissive_bsdfs, row)
            out_fp = os.path.join(FRAMES_DIR, f"frame_{idx:03d}.png")
            scene.render.filepath = out_fp
            ft = time.time()
            bpy.ops.render.render(write_still=True)
            print(
                f"  [{k + 1:2d}/{len(frame_subset)}] frame_{idx:03d} ({row['time_str']} EST | "
                f"az={row['az_true']:6.1f} el={row['el_geom']:+6.2f} | lgt={row['lights']*100:3.0f}% "
                f"ev={row['exposure']:+.2f}) {time.time() - ft:.2f}s"
            )
        print(f"Re-rendered {len(frame_subset)} frames in {time.time() - t0:.1f}s.")
        return

    if render_all:
        os.makedirs(FRAMES_DIR, exist_ok=True)
        t0 = time.time()
        for row in sched:
            idx = row["frame"]
            apply_frame_state(scene, world_nodes, base_lights, emissive_bsdfs, row)
            out_fp = os.path.join(FRAMES_DIR, f"frame_{idx:03d}.png")
            scene.render.filepath = out_fp
            ft = time.time()
            bpy.ops.render.render(write_still=True)
            if idx % 12 == 0 or idx in (39, 40, 41, 130, 131, 132, N_FRAMES - 1):
                elapsed = time.time() - t0
                eta = (elapsed / (idx + 1)) * (N_FRAMES - idx - 1)
                print(
                    f"  [{idx + 1:3d}/{N_FRAMES}] {row['time_str']} EST | az={row['az_true']:6.1f} "
                    f"el={row['el_geom']:+6.2f} | lgt={row['lights']*100:3.0f}% ev={row['exposure']:+.2f} "
                    f"| {time.time() - ft:.2f}s (ETA {eta:.0f}s)"
                )
        print(f"Rendered all {N_FRAMES} frames in {time.time() - t0:.1f}s.")
        assemble_mp4_blender_vse(FRAMES_DIR, OUT_MP4)
        assemble_gif_pillow(FRAMES_DIR, OUT_GIF)


if __name__ == "__main__":
    main()
