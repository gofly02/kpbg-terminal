"""Procedural 4K PBR texture atlas generator for the KPBG Passenger Terminal.

Author: Repro
Generates 3 x 4096px native procedural PBR texture sets (Albedo, Normal, ORM)
+ 1 x 4096px Night Emissive + 1 x 512px shared FFT detail mottle (+ MSFS XML sidecar)
+ dedicated 1024px (1K) copies for LOD2:
  - Set 1 (Masonry / Wood / Tug Doors): kpbg_masonry_{albedo,normal,orm}(4096x4096)
  - Set 2 (Metal Panels / Signage / Glazing): kpbg_walls_{albedo,normal,orm}+(4096x4096)
  - Set 3 (Roofs / Equipment / Concrete): kpbg_roof_{albedo,normal,orm}(4096x4096)
  - Shared Detail Mottle:(512x512) +.xml
  - LOD2 1K Copies: kpbg_*(1024x1024)

Zero external textures or copied pixels; 100% deterministic native 4K NumPy/SciPy/Pillow synthesis.
"""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

SIZE = 4096
LOD2_SIZE = 1024


# ---------------------------------------------------------------------------
# Procedural noise, weathering & export helpers
# ---------------------------------------------------------------------------
def fbm_2d(h: int, w: int, scales=(8, 24, 64, 192), weights=(0.45, 0.30, 0.15, 0.10), seed=42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    for sc, wt in zip(scales, weights):
        gh = max(2, h // sc)
        gw = max(2, w // sc)
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
        out += (np.asarray(im, dtype=np.float32) / 255.0) * wt
    lo, hi = float(out.min()), float(out.max())
    out = (out - lo) / max(hi - lo, 1e-5)
    return out


def vertical_streaks(h: int, w: int, seed=77, density=0.35) -> np.ndarray:
    """Create realistic vertical parapet/joint rain runoff streaks (strongest at top, fading downward)."""
    rng = np.random.default_rng(seed)
    col_noise = rng.random(w).astype(np.float32)
    col_noise = ndimage.gaussian_filter1d(col_noise, sigma=5.0)
    col_noise = np.clip((col_noise - (1.0 - density)) / max(density, 0.05), 0.0, 1.0)
    lengths = 0.12 + 0.48 * rng.random(w).astype(np.float32)
    lengths = ndimage.gaussian_filter1d(lengths, sigma=10.0)
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    decay = np.clip(1.0 - y / np.maximum(lengths[None, :], 0.05), 0.0, 1.0) ** 1.6
    fine = fbm_2d(h, w, scales=(12, 48), weights=(0.6, 0.4), seed=seed + 1)
    return np.clip(col_noise[None, :] * decay * (0.6 + 0.7 * fine), 0.0, 1.0)


def band_limited_noise_2d(h: int, w: int, f_min: float, f_max: float, seed: int = 42) -> np.ndarray:
    """Seamless toroidal 2D band-limited noise via FFT (computed at <=1024px & bicubic-upsampled when purely low-freq)."""
    # For low-frequency blotches (f_max <= 36), computing FFT at <=1024px is mathematically identical & 16x faster!
    if f_max <= 40.0 and max(h, w) > 1024:
        sh = min(h, 512 if h <= 1024 else 1024)
        sw = min(w, 1024)
        small = band_limited_noise_2d(sh, sw, f_min, f_max, seed=seed)
        # Convert normalized float via PIL bicubic (preserve full signed range)
        lo, hi = float(small.min()), float(small.max())
        norm = ((small - lo) / max(hi - lo, 1e-6) * 255.0).clip(0, 255).astype(np.uint8)
        up = np.asarray(Image.fromarray(norm).resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        field = up * (hi - lo) + lo
        std = float(field.std())
        return (field - float(field.mean())) / max(std, 1e-6)

    rng = np.random.default_rng(seed)
    white = rng.standard_normal((h, w)).astype(np.float32)
    spec = np.fft.fft2(white)
    fy = np.fft.fftfreq(h)[:, None] * h
    fx = np.fft.fftfreq(w)[None, :] * w
    fr = np.sqrt(fx * fx + fy * fy)
    lo_ramp = np.clip((fr - f_min * 0.65) / max(f_min * 0.7, 1e-4), 0.0, 1.0)
    hi_ramp = np.clip((f_max * 1.35 - fr) / max(f_max * 0.7, 1e-4), 0.0, 1.0)
    bp = (0.5 - 0.5 * np.cos(math.pi * lo_ramp)) * (0.5 - 0.5 * np.cos(math.pi * hi_ramp))
    bp[0, 0] = 0.0
    field = np.fft.ifft2(spec * bp).real.astype(np.float32)
    std = float(field.std())
    if std > 1e-6:
        field = (field - float(field.mean())) / std
    return field


def clipped_blotch_mask(h: int, w: int, f_min: float = 2.0, f_max: float = 16.0,
                        gain: float = 0.70, seed: int = 101) -> np.ndarray:
    """design note Sec. 2: fractal band-limited noise normalized and clipped for irregular soft-edged stains."""
    f = (0.55 * band_limited_noise_2d(h, w, f_min, f_max * 0.45, seed=seed)
         + 0.30 * band_limited_noise_2d(h, w, f_max * 0.35, f_max, seed=seed + 17)
         + 0.15 * band_limited_noise_2d(h, w, f_max * 0.8, f_max * 2.2, seed=seed + 31))
    std = float(f.std())
    z = (f - float(f.mean())) / max(std, 1e-6)
    return np.clip(z * gain, 0.0, 1.0).astype(np.float32)


def build_detail_mottle(out_dir: str):
    """Generate one shared 512px seamless LOW-FREQUENCY band-limited detail mottle (neutral 0.5) + MSFS XML sidecar."""
    M = 512
    light_z = band_limited_noise_2d(M, M, f_min=1.5, f_max=5.5, seed=4001)
    light = np.clip(light_z * 0.60, 0.0, 1.0)
    dark_z = (0.65 * band_limited_noise_2d(M, M, f_min=1.5, f_max=4.5, seed=4002)
              + 0.35 * band_limited_noise_2d(M, M, f_min=3.5, f_max=7.5, seed=4019))
    dark_z = (dark_z - float(dark_z.mean())) / max(float(dark_z.std()), 1e-6)
    dark = np.clip(dark_z * 0.70, 0.0, 1.0)
    rgb = np.full((M, M, 3), 0.5, dtype=np.float32)
    rgb += 0.035 * light[..., None]
    rgb -= dark[..., None] * np.array([0.050, 0.060, 0.085], dtype=np.float32)
    rgb = np.clip(rgb, 0.0, 1.0)
    png_path = os.path.join(out_dir, "kpbg_detail_mottle.png")
    Image.fromarray((rgb * 255.0).round().astype(np.uint8)).save(png_path)
    with open(png_path + ".xml", "w", encoding="utf-8") as fh:
        fh.write("<BitmapConfiguration>\n  <BitmapSlot>MTL_BITMAP_ADD_DECAL0</BitmapSlot>\n</BitmapConfiguration>\n")
    print("Generated shared 512px low-frequency band-limited detail mottle + MSFS XML sidecar")


def apply_wall_weathering(rgb: np.ndarray, rough: np.ndarray, ao: np.ndarray, seed: int,
                          bottom_dirt: float = 0.16, top_streak: float = 0.12):
    """Apply restrained viewing-distance wall weathering: base splashback + parapet/sill streaks."""
    h, w, _ = rgb.shape
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    blotch = clipped_blotch_mask(h, w, f_min=2.0, f_max=14.0, gain=0.70, seed=seed)

    bot_mask = (np.clip((y - 0.84) / 0.16, 0.0, 1.0) ** 1.6) * (0.45 + 0.75 * blotch)
    dirt_col = np.array([0.18, 0.165, 0.145], dtype=np.float32)
    rgb = rgb * (1.0 - bottom_dirt * bot_mask[..., None]) + dirt_col * (bottom_dirt * bot_mask[..., None])
    rough = np.clip(rough + 0.10 * bot_mask, 0.05, 0.98)
    ao = np.clip(ao * (1.0 - 0.16 * bot_mask), 0.35, 1.0)

    streaks = vertical_streaks(h, w, seed=seed + 11, density=0.28) * top_streak
    streak_col = np.array([0.16, 0.155, 0.14], dtype=np.float32)
    rgb = rgb * (1.0 - streaks[..., None]) + streak_col * streaks[..., None]
    rough = np.clip(rough + 0.06 * streaks, 0.05, 0.98)
    ao = np.clip(ao * (1.0 - 0.12 * streaks), 0.4, 1.0)

    macro = fbm_2d(h, w, scales=(128, 384), weights=(0.55, 0.45), seed=seed + 3)
    rgb = np.clip(rgb * (0.96 + 0.08 * macro[..., None]), 0.0, 1.0)
    return rgb, rough, ao


def height_to_normal(height: np.ndarray, strength: float = 4.0) -> np.ndarray:
    """Convert float32 heightfield [0..1] to OpenGL tangent-space RGB normal map [0..255]."""
    gx = ndimage.sobel(height, axis=1, mode="nearest") * strength
    gy = ndimage.sobel(height, axis=0, mode="nearest") * strength
    nx = -gx
    ny = gy
    nz = np.ones_like(height)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    r = ((nx / norm) * 0.5 + 0.5) * 255.0
    g = ((ny / norm) * 0.5 + 0.5) * 255.0
    b = ((nz / norm) * 0.5 + 0.5) * 255.0
    return np.stack([r, g, b], axis=-1).clip(0, 255).astype(np.uint8)


def save_pbr_and_1k(out_dir: str, stem: str, albedo: np.ndarray, height: np.ndarray,
                    ao: np.ndarray, rough: np.ndarray, metal: np.ndarray, normal_strength: float = 3.8):
    """Save 4096px PBR set (albedo, normal, ORM) + dedicated 1024px (1K) copies for LOD2."""
    im_alb = Image.fromarray((np.clip(albedo, 0.0, 1.0) * 255.0).astype(np.uint8))
    im_nrm = Image.fromarray(height_to_normal(height, strength=normal_strength))
    orm = np.stack([np.clip(ao, 0.0, 1.0), np.clip(rough, 0.0, 1.0), np.clip(metal, 0.0, 1.0)], axis=-1)
    im_orm = Image.fromarray((orm * 255.0).astype(np.uint8))

    for suffix, im in [("albedo", im_alb), ("normal", im_nrm), ("orm", im_orm)]:
        im.save(os.path.join(out_dir, f"{stem}_{suffix}.png"), compress_level=4)
        im.resize((LOD2_SIZE, LOD2_SIZE), Image.Resampling.LANCZOS).save(
            os.path.join(out_dir, f"{stem}_{suffix}_1k.png"), compress_level=6
        )


def load_font(size: int, bold: bool = True):
    candidates = (
        ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeui.ttf"]
        if bold
        else ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"]
    )
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Atlas Set 1 (4096 x 4096): Masonry, Cedar Wood Soffit & Overhead Tug Doors
# 4 horizontal bands of 1024px tall x 4096px wide (4x vertical & 2x horizontal vs 2K!)
# Band k covers V in [k/4, (k+1)/4] -> image rows [(3-k)*1024 : (4-k)*1024].
# ---------------------------------------------------------------------------
def build_masonry_atlas(out_dir: str):
    H = W = SIZE
    BH = SIZE // 4  # 1024 px tall per band!
    albedo = np.zeros((H, W, 3), dtype=np.float32)
    height = np.full((H, W), 0.5, dtype=np.float32)
    rough = np.full((H, W), 0.78, dtype=np.float32)
    metal = np.zeros((H, W), dtype=np.float32)
    ao = np.ones((H, W), dtype=np.float32)

    def band_slice(k: int):
        r0 = (3 - k) * BH
        return slice(r0, r0 + BH)

    # --- Band 0 (V 0.00..0.25, 4096x1024): Adirondack Gray Fieldstone Veneer (quarried ashlar w/ recessed mortar) ---
    sl = band_slice(0)
    rng = np.random.default_rng(101)
    stone_rgb = np.full((BH, W, 3), [0.30, 0.30, 0.285], dtype=np.float32)
    stone_h = np.full((BH, W), 0.14, dtype=np.float32)
    stone_ao = np.full((BH, W), 0.52, dtype=np.float32)
    y_cur = 0
    while y_cur < BH:
        rh = int(rng.integers(32, 64))
        y1 = min(BH, y_cur + rh)
        x_cur = -int(rng.integers(0, 88))
        while x_cur < W:
            bw = int(rng.integers(68, 190))
            x0, x1 = max(0, x_cur + 3), min(W, x_cur + bw - 3)
            if x1 > x0 + 8 and y1 > y_cur + 8:
                tone = rng.uniform(0.25, 0.55)
                warm = rng.uniform(-0.026, 0.030)
                cool = rng.uniform(-0.020, 0.024)
                col = np.array([tone + warm, tone, tone + cool], dtype=np.float32)
                stone_rgb[y_cur + 3 : y1 - 3, x0:x1] = col
                bh_val = rng.uniform(0.58, 0.92)
                stone_h[y_cur + 3 : y1 - 3, x0:x1] = bh_val
                # Subtle chiseled stone edge bevel around each ashlar block
                stone_h[y_cur + 3 : y_cur + 6, x0:x1] = bh_val * 0.72
                stone_h[max(y_cur + 3, y1 - 6) : y1 - 3, x0:x1] = bh_val * 0.68
                stone_ao[y_cur + 3 : y1 - 3, x0:x1] = rng.uniform(0.86, 1.0)
            x_cur += bw
        y_cur = y1
    grain = fbm_2d(BH, W, scales=(4, 14, 48, 140), weights=(0.30, 0.30, 0.25, 0.15), seed=102)
    micro = fbm_2d(BH, W, scales=(2, 6), weights=(0.55, 0.45), seed=109)
    stone_rgb = np.clip(stone_rgb * (0.80 + 0.38 * grain[..., None]) * (0.94 + 0.12 * micro[..., None]), 0.0, 1.0)
    stone_h = np.clip(stone_h + 0.20 * (grain - 0.5) + 0.09 * (micro - 0.5), 0.0, 1.0)
    stone_r = np.clip(0.82 + 0.14 * (1.0 - grain), 0.62, 0.98)
    stone_rgb, stone_r, stone_ao = apply_wall_weathering(stone_rgb, stone_r, stone_ao, seed=103, bottom_dirt=0.18, top_streak=0.11)
    albedo[sl] = stone_rgb
    height[sl] = stone_h
    rough[sl] = stone_r
    ao[sl] = stone_ao

    # --- Band 1 (V 0.25..0.50, 4096x1024): 2007 Warm Red-Brown Running-Bond Modular Brick ---
    sl = band_slice(1)
    rng = np.random.default_rng(201)
    # Sandy mortar bed (5px recessed concave joints)
    brick_rgb = np.full((BH, W, 3), [0.58, 0.55, 0.50], dtype=np.float32)
    brick_h = np.full((BH, W), 0.20, dtype=np.float32)
    brick_ao = np.full((BH, W), 0.58, dtype=np.float32)
    bh_px, bw_px = 32, 96  # exact 1:3 modular running bond (32 courses across 1024px = ~3.1m wall!)
    for r in range(0, BH, bh_px):
        r0, r1 = r + 2, min(BH, r + bh_px - 3)
        off = (bw_px // 2) if ((r // bh_px) % 2 == 1) else 0
        for c in range(-off, W, bw_px):
            c0, c1 = max(0, c + 2), min(W, c + bw_px - 3)
            if c1 > c0 + 4 and r1 > r0 + 4:
                v = rng.uniform(0.82, 1.16)
                col = np.array([
                    0.425 * v + rng.uniform(-0.032, 0.032),
                    0.165 * v + rng.uniform(-0.020, 0.020),
                    0.125 * v + rng.uniform(-0.015, 0.015),
                ], dtype=np.float32)
                brick_rgb[r0:r1, c0:c1] = np.clip(col, 0.05, 0.85)
                bh_v = rng.uniform(0.72, 0.90)
                brick_h[r0:r1, c0:c1] = bh_v
                brick_ao[r0:r1, c0:c1] = 0.96
    # Wire-cut clay texture + fine sand mortar roughness + vertical expansion control joint sealant every 1024px!
    grain = fbm_2d(BH, W, scales=(4, 16, 64, 192), weights=(0.30, 0.30, 0.25, 0.15), seed=202)
    brick_rgb = np.clip(brick_rgb * (0.86 + 0.26 * grain[..., None]), 0.0, 1.0)
    brick_h = np.clip(brick_h + 0.10 * (grain - 0.5), 0.0, 1.0)
    # Control joint caulk line every 1024px
    for cj in range(512, W, 1024):
        brick_rgb[:, cj : cj + 5] = [0.22, 0.21, 0.20]
        brick_h[:, cj : cj + 5] = 0.12
        brick_ao[:, cj : cj + 5] = 0.48
    brick_r = np.clip(0.79 + 0.15 * (1.0 - grain), 0.64, 0.97)
    brick_rgb, brick_r, brick_ao = apply_wall_weathering(brick_rgb, brick_r, brick_ao, seed=203, bottom_dirt=0.12, top_streak=0.15)
    albedo[sl] = brick_rgb
    height[sl] = brick_h
    rough[sl] = brick_r
    ao[sl] = brick_ao

    # --- Band 2 (V 0.50..0.75, 4096x1024): Dark Charcoal Architectural Split-Face CMU Concrete Block (Airside Base!) ---
    sl = band_slice(2)
    rng = np.random.default_rng(301)
    cmu_rgb = np.full((BH, W, 3), [0.105, 0.110, 0.116], dtype=np.float32)  # recessed gray mortar joints
    cmu_h = np.full((BH, W), 0.26, dtype=np.float32)
    cmu_ao = np.full((BH, W), 0.62, dtype=np.float32)
    ch_px, cw_px = 40, 80  # exact 8"x16" (1:2) modular CMU (25.6 courses across 4.95m airside wall!)
    for r in range(0, BH, ch_px):
        r0, r1 = r + 2, min(BH, r + ch_px - 2)
        off = (cw_px // 2) if ((r // ch_px) % 2 == 1) else 0
        for c in range(-off, W, cw_px):
            c0, c1 = max(0, c + 2), min(W, c + cw_px - 2)
            if c1 > c0 + 4 and r1 > r0 + 4:
                t = rng.uniform(0.140, 0.190)
                cmu_rgb[r0:r1, c0:c1] = [t, t + 0.005, t + 0.010]
                cmu_h[r0:r1, c0:c1] = rng.uniform(0.60, 0.80)
                cmu_ao[r0:r1, c0:c1] = 0.95
    # Crisp 4K split-face fractured aggregate normal relief!
    grain = fbm_2d(BH, W, scales=(3, 8, 24, 96), weights=(0.35, 0.30, 0.22, 0.13), seed=302)
    agg = fbm_2d(BH, W, scales=(2, 5), weights=(0.55, 0.45), seed=309)
    cmu_rgb = np.clip(cmu_rgb * (0.84 + 0.30 * grain[..., None]) * (0.94 + 0.12 * agg[..., None]), 0.0, 1.0)
    cmu_h = np.clip(cmu_h + 0.18 * (grain - 0.5) + 0.12 * (agg - 0.5), 0.0, 1.0)
    # Recessed elastomeric vertical control joint sealant lines (every 1024px ~6m o.c.)
    for cj in range(512, W, 1024):
        cmu_rgb[:, cj : cj + 5] = [0.06, 0.062, 0.065]
        cmu_h[:, cj : cj + 5] = 0.10
        cmu_ao[:, cj : cj + 5] = 0.42
    cmu_r = np.clip(0.84 + 0.11 * (1.0 - grain), 0.70, 0.98)
    cmu_rgb, cmu_r, cmu_ao = apply_wall_weathering(cmu_rgb, cmu_r, cmu_ao, seed=303, bottom_dirt=0.18, top_streak=0.12)
    albedo[sl] = cmu_rgb
    height[sl] = cmu_h
    rough[sl] = cmu_r
    ao[sl] = cmu_ao

    # --- Band 3 (V 0.75..1.00, 4096x1024): Warm Cedar Wood-Slat Soffit (Left) + Industrial Overhead Tug Roll-Up Doors (Right) ---
    sl = band_slice(3)
    half = W // 2  # 2048 px
    # Left half (U 0.00..0.50, 2048x1024): Tongue-and-groove warm cedar wood slats w/ stretched grain & end butt joints!
    rng = np.random.default_rng(701)
    wood_rgb = np.zeros((BH, half, 3), dtype=np.float32)
    wood_h = np.full((BH, half), 0.74, dtype=np.float32)
    wood_ao = np.ones((BH, half), dtype=np.float32)
    slat_h = 32  # 32 crisp slats across 1024px!
    for r in range(0, BH, slat_h):
        r1 = min(BH, r + slat_h - 5)
        v = rng.uniform(0.80, 1.18)
        wood_rgb[r:r1, :] = [0.54 * v, 0.34 * v, 0.17 * v]
        # Deep crisp shadow groove between cedar slats
        wood_rgb[r1 : min(BH, r + slat_h), :] = [0.08, 0.05, 0.025]
        wood_h[r1 : min(BH, r + slat_h), :] = 0.14
        wood_ao[r1 : min(BH, r + slat_h), :] = 0.38
        # Random board end butt-joint seam along each slat
        bj = int(rng.integers(120, half - 120))
        wood_rgb[r:r1, bj : bj + 3] *= 0.42
        wood_h[r:r1, bj : bj + 3] = 0.28
        wood_ao[r:r1, bj : bj + 3] = 0.58
    # Stretched longitudinal cedar wood fibers (fine vertical vs long horizontal grain)
    w_grain = fbm_2d(BH, half, scales=(4, 16, 128), weights=(0.30, 0.35, 0.35), seed=702)
    w_fib = fbm_2d(BH, half // 4, scales=(2, 8), weights=(0.5, 0.5), seed=709)
    w_fib = np.asarray(Image.fromarray((w_fib * 255).astype(np.uint8)).resize((half, BH), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
    wood_rgb = np.clip(wood_rgb * (0.82 + 0.24 * w_grain[..., None] + 0.12 * w_fib[..., None]), 0.0, 1.0)
    wood_h = np.clip(wood_h + 0.06 * (w_fib - 0.5), 0.0, 1.0)
    albedo[sl, :half] = wood_rgb
    height[sl, :half] = wood_h
    rough[sl, :half] = np.clip(0.50 + 0.14 * (1.0 - w_fib), 0.36, 0.72)
    metal[sl, :half] = 0.02
    ao[sl, :half] = wood_ao

    # Right half (U 0.50..1.00, 2048x1024): Overhead Galvanized Insulated Sectional/Roll-Up Baggage/Tug Doors!
    yy = np.arange(BH, dtype=np.float32)[:, None]
    xx = np.arange(half, dtype=np.float32)[None, :]
    d_rgb = np.full((BH, half, 3), [0.53, 0.55, 0.56], dtype=np.float32)
    slat_p = 44.0
    d_slat = ((yy % slat_p) < 4).astype(np.float32)
    d_rib = 0.5 + 0.5 * np.sin(2.0 * math.pi * yy / slat_p)
    d_micro = 0.5 + 0.5 * np.sin(2.0 * math.pi * yy / 11.0)
    # Major sectional panel joint lines every 4 slats (176px) + vertical stile fasteners along edges & centerlines!
    d_sec = ((yy % 176) < 6).astype(np.float32)
    d_rgb *= (0.90 + 0.12 * d_rib[..., None] + 0.03 * d_micro[..., None]) * (1.0 - 0.30 * d_slat[..., None]) * (1.0 - 0.22 * d_sec[..., None])
    d_h = 0.55 + 0.24 * d_rib + 0.04 * d_micro - 0.34 * d_slat - 0.20 * d_sec
    d_ao = np.clip(1.0 - 0.32 * d_slat - 0.22 * d_sec, 0.38, 1.0)
    # Vertical side wind-lock guide stiles + bolt fasteners along panel seams!
    stile_m = ((xx < 36) | (xx > half - 36)).astype(np.float32)
    d_rgb = d_rgb * (1.0 - 0.16 * stile_m[..., None])
    for fx_b in (20, half - 22, half // 3, (2 * half) // 3):
        for fy_b in range(22, BH - 56, 176):
            d_rgb[fy_b - 4 : fy_b + 5, fx_b - 4 : fx_b + 5] *= 0.58
            d_h[fy_b - 4 : fy_b + 5, fx_b - 4 : fx_b + 5] = 0.88
            d_ao[fy_b - 4 : fy_b + 5, fx_b - 4 : fx_b + 5] = 0.72
    # Heavy EPDM bottom astragal rubber weatherseal strip
    d_rgb[-48:, :] = [0.075, 0.078, 0.080]
    d_h[-48:, :] = 0.42
    d_r = np.full((BH, half), 0.46, dtype=np.float32)
    d_r[-48:, :] = 0.82
    d_rgb, d_r, d_ao = apply_wall_weathering(d_rgb, d_r, d_ao, seed=703, bottom_dirt=0.32, top_streak=0.20)
    albedo[sl, half:] = d_rgb
    height[sl, half:] = np.clip(d_h, 0.0, 1.0)
    rough[sl, half:] = d_r
    metal[sl, half:] = 0.55
    metal[sl, half:][-48:, :] = 0.04
    ao[sl, half:] = d_ao

    save_pbr_and_1k(out_dir, "kpbg_masonry", albedo, height, ao, rough, metal, normal_strength=4.0)
    print("Generated Atlas Set 1 (masonry/wood/tug-doors, 4096x4096 + 1K LOD2 copy)")


# ---------------------------------------------------------------------------
# Atlas Set 2 (4096 x 4096): Insulated Metal Panels, White ACM, Louvers,
# Jet Bridge Skin, 4K Crisp Signage & Painted Non-Concourse Glazing + 4K Emissive!
# 4 horizontal bands of 1024px tall x 4096px wide.
# ---------------------------------------------------------------------------
def build_walls_atlas(out_dir: str):
    H = W = SIZE
    BH = SIZE // 4  # 1024 px tall per band!
    albedo = np.zeros((H, W, 3), dtype=np.float32)
    height = np.full((H, W), 0.5, dtype=np.float32)
    rough = np.full((H, W), 0.45, dtype=np.float32)
    metal = np.zeros((H, W), dtype=np.float32)
    ao = np.ones((H, W), dtype=np.float32)
    emissive = np.zeros((H, W, 3), dtype=np.float32)

    def band_slice(k: int):
        r0 = (3 - k) * BH
        return slice(r0, r0 + BH)

    yy = np.arange(BH, dtype=np.float32)[:, None]
    xx = np.arange(W, dtype=np.float32)[None, :]

    def build_insulated_metal_panel_band(base_col, seed_base, metal_val, rough_val):
        """plan 3" horizontal insulated metal panels: 1/2" continuous reveal joints, vertical silicone sealant seams,
        micro-ribbed profile, concealed-clip fasteners & subtle rain streaks below joints."""
        mod_h = 128   # 8 horizontal panel courses across 1024px (~0.5m module)
        mod_w = 512   # 8 vertical module butt joints across 4096px (~1.8m panel length)
        panel_seam = ((yy % mod_h) < 7).astype(np.float32)       # crisp 1/2" horizontal reveal groove (plan!)
        seam_lip = (((yy % mod_h) >= 7) & ((yy % mod_h) < 11)).astype(np.float32)
        vert_joint = ((xx % mod_w) < 6).astype(np.float32)       # vertical dark silicone sealant joint!
        micro_rib = 0.5 + 0.5 * np.sin(2.0 * math.pi * yy / 14.0)

        p_h = 0.66 + 0.09 * micro_rib - 0.44 * panel_seam - 0.34 * vert_joint + 0.04 * seam_lip
        p_ao = np.clip(1.0 - 0.40 * panel_seam - 0.32 * vert_joint, 0.35, 1.0)
        p_rgb = np.broadcast_to(np.array(base_col, dtype=np.float32), (BH, W, 3)).copy()

        rng = np.random.default_rng(seed_base)
        for pr in range(0, BH, mod_h):
            for pc in range(0, W, mod_w):
                p_rgb[pr : pr + mod_h, pc : pc + mod_w] *= rng.uniform(0.955, 1.045)
        # Subtle concealed-clip / edge fastener dimples near vertical panel joints!
        for pr in range(28, BH, mod_h):
            for pc in range(0, W, mod_w):
                for fx in (pc + 14, (pc + mod_w - 16) % W):
                    for fy in (pr, min(BH - 4, pr + mod_h - 56)):
                        p_rgb[fy - 3 : fy + 3, fx - 3 : fx + 3] *= 0.72
                        p_h[fy - 3 : fy + 3, fx - 3 : fx + 3] = 0.42
                        p_ao[fy - 3 : fy + 3, fx - 3 : fx + 3] = 0.70

        # Dark silicone sealant inside vertical joints & deep shadow in horizontal 1/2" reveal
        p_rgb = p_rgb * (1.0 - 0.36 * panel_seam[..., None]) * (1.0 - 0.45 * vert_joint[..., None])
        # Subtle rainwater drip trails right beneath every horizontal reveal joint
        drip_y = ((yy % mod_h) / float(mod_h))
        drip_col = fbm_2d(BH, W, scales=(12, 48), weights=(0.55, 0.45), seed=seed_base + 5)
        drip_m = np.clip(1.0 - drip_y / 0.24, 0.0, 1.0) * np.clip((drip_col - 0.45) / 0.55, 0.0, 1.0) * 0.09
        p_rgb *= (1.0 - drip_m[..., None])

        p_r = np.full((BH, W), rough_val, dtype=np.float32) + 0.14 * panel_seam + 0.18 * vert_joint
        p_rgb, p_r, p_ao = apply_wall_weathering(p_rgb, p_r, p_ao, seed=seed_base + 1, bottom_dirt=0.11, top_streak=0.12)
        return p_rgb, np.clip(p_h, 0.0, 1.0), p_r, p_ao, np.full((BH, W), metal_val, dtype=np.float32) * (1.0 - 0.7 * vert_joint)

    # --- Band 0 (V 0.00..0.25, 4096x1024): Deep Evergreen / Slate-Teal Horizontal Kingspan Panels (Airside Concourse & FIS!) ---
    sl = band_slice(0)
    albedo[sl], height[sl], rough[sl], ao[sl], metal[sl] = build_insulated_metal_panel_band(
        [0.14, 0.275, 0.275], seed_base=401, metal_val=0.38, rough_val=0.42
    )

    # --- Band 1 (V 0.25..0.50, 4096x1024): Pale Sage / Celadon Horizontal Kingspan Panels (2018 Landside Wings!) ---
    sl = band_slice(1)
    albedo[sl], height[sl], rough[sl], ao[sl], metal[sl] = build_insulated_metal_panel_band(
        [0.52, 0.61, 0.60], seed_base=501, metal_val=0.34, rough_val=0.40
    )

    # --- Band 2 (V 0.50..0.75, 4096x1024): White ACM Rainscreen (Left 2048) + Louvers (1024) + Corrugated JB Steel (1024) ---
    sl = band_slice(2)
    half = W // 2  # 2048
    q = W // 4     # 1024

    # U 0.00..0.50 (2048x1024): Clean Architectural Off-White ACM Cladding w/ crisp recessed silicone sealant seams & fasteners!
    wh_x = xx[:, :half]
    wh_rgb = np.full((BH, half, 3), [0.82, 0.83, 0.81], dtype=np.float32)
    wh_seam_v = ((wh_x % 512) < 5).astype(np.float32)
    wh_seam_h = ((yy % 256) < 4).astype(np.float32)
    wh_seam = np.clip(wh_seam_v + wh_seam_h, 0.0, 1.0)
    wh_h = 0.72 - 0.16 * wh_seam
    wh_ao = np.clip(1.0 - 0.18 * wh_seam, 0.65, 1.0)
    wh_rgb = wh_rgb * (1.0 - 0.16 * wh_seam[..., None])
    # Subtle ACM corner fastener dots
    for pr in range(0, BH, 256):
        for pc in range(0, half, 512):
            for dy in (14, 240):
                for dx in (14, 496):
                    wh_rgb[pr + dy - 2 : pr + dy + 2, pc + dx - 2 : pc + dx + 2] *= 0.84
                    wh_h[pr + dy - 2 : pr + dy + 2, pc + dx - 2 : pc + dx + 2] = 0.54
    wh_r = np.full((BH, half), 0.36, dtype=np.float32) + 0.16 * wh_seam
    wh_rgb, wh_r, wh_ao = apply_wall_weathering(wh_rgb, wh_r, wh_ao, seed=601, bottom_dirt=0.07, top_streak=0.08)
    albedo[sl, :half] = wh_rgb
    height[sl, :half] = wh_h
    rough[sl, :half] = wh_r
    metal[sl, :half] = 0.28 * (1.0 - 0.6 * wh_seam)
    ao[sl, :half] = wh_ao

    # U 0.50..0.75 (1024x1024): Dark Anodized Drainable Architectural Mechanical Louvers w/ mullions & fasteners!
    lv_x = np.arange(q, dtype=np.float32)[None, :]
    lv_blade = ((yy % 24) < 12).astype(np.float32)
    lv_lip = ((yy % 24) < 3).astype(np.float32)
    lv_mul = ((lv_x % 256) < 12).astype(np.float32)
    lv_rgb = np.where(lv_blade[..., None] > 0.5, np.array([0.21, 0.23, 0.24]), np.array([0.045, 0.052, 0.055])).astype(np.float32)
    lv_rgb = lv_rgb + 0.04 * lv_lip[..., None]
    lv_rgb = np.where(lv_mul[..., None] > 0.5, np.array([0.16, 0.175, 0.185], dtype=np.float32), lv_rgb)
    albedo[sl, half : half + q] = np.clip(lv_rgb, 0.0, 1.0)
    height[sl, half : half + q] = np.where(lv_mul > 0.5, 0.82, 0.20 + 0.58 * lv_blade + 0.08 * lv_lip)
    rough[sl, half : half + q] = 0.44
    metal[sl, half : half + q] = 0.52
    ao[sl, half : half + q] = np.where(lv_mul > 0.5, 0.92, 0.36 + 0.58 * lv_blade)

    # U 0.75..1.00 (1024x1024): Corrugated Steel Jet Bridge Tunnel Skin w/ vertical splice seams & rivet rows!
    jb_x = np.arange(q, dtype=np.float32)[None, :]
    jb_rib = 0.5 + 0.5 * np.sin(2.0 * math.pi * jb_x / 22.0)
    jb_panel = ((jb_x % 256) < 6).astype(np.float32)
    jb_rgb = np.full((BH, q, 3), [0.70, 0.71, 0.70], dtype=np.float32)
    jb_rgb *= (0.93 + 0.09 * jb_rib[..., None]) * (1.0 - 0.24 * jb_panel[..., None])
    jb_h = 0.55 + 0.26 * jb_rib - 0.32 * jb_panel
    jb_ao = np.clip(0.86 + 0.14 * jb_rib - 0.26 * jb_panel, 0.38, 1.0)
    # Rivet rows along every vertical tunnel splice seam
    for pc in range(0, q, 256):
        for ry in range(16, BH - 16, 40):
            rx = min(q - 4, pc + 10)
            jb_rgb[ry - 3 : ry + 3, rx - 3 : rx + 3] *= 0.68
            jb_h[ry - 3 : ry + 3, rx - 3 : rx + 3] = 0.88
    jb_r = np.full((BH, q), 0.46, dtype=np.float32)
    jb_rgb, jb_r, jb_ao = apply_wall_weathering(jb_rgb, jb_r, jb_ao, seed=602, bottom_dirt=0.14, top_streak=0.14)
    albedo[sl, half + q :] = jb_rgb
    height[sl, half + q :] = np.clip(jb_h, 0.0, 1.0)
    rough[sl, half + q :] = jb_r
    metal[sl, half + q :] = 0.46
    ao[sl, half + q :] = jb_ao

    # --- Band 3 (V 0.75..1.00, 4096x1024): Painted Non-Concourse Glazing (Left 2048) + 4K Ultra-Crisp Signage & Diffusers (Right 2048)! ---
    sl = band_slice(3)
    gl_rgb = np.zeros((BH, half, 3), dtype=np.float32)
    gl_em = np.zeros((BH, half, 3), dtype=np.float32)
    gl_r = np.full((BH, half), 0.07, dtype=np.float32)
    gl_m = np.full((BH, half), 0.22, dtype=np.float32)
    gl_h = np.full((BH, half), 0.50, dtype=np.float32)

    bw_gl = 340  # 6 bays x 340px = 2040px wide x 1024px tall (8x more pixels than 2K!)
    room_configs = [
        ((0.12, 0.20, 0.25), "conc_gate"),
        ((0.12, 0.20, 0.25), "conc_seat"),
        ((0.12, 0.20, 0.25), "conc_central"),
        ((0.12, 0.20, 0.25), "conc_cafe"),
        ((0.13, 0.20, 0.24), "office_span"),
        ((0.08, 0.13, 0.17), "office_dim"),
    ]
    grad_y = np.linspace(0.0, 1.0, BH, dtype=np.float32)[:, None]
    yy_b = np.arange(BH, dtype=np.float32)[:, None]

    for bi, (day_c, style) in enumerate(room_configs):
        x0 = bi * bw_gl
        x1 = min(half, x0 + bw_gl)
        cw_b = x1 - x0
        xx_b = np.arange(cw_b, dtype=np.float32)[None, :]
        room_noise = fbm_2d(BH, cw_b, scales=(20, 72), weights=(0.55, 0.45), seed=820 + bi)

        base = np.array(day_c, dtype=np.float32)[None, None, :] * (0.74 + 0.46 * (1.0 - grad_y)[..., None])
        base = base + 0.03 * room_noise[..., None]
        gl_rgb[:, x0:x1] = np.clip(base, 0.02, 0.55)

        em = np.zeros((BH, cw_b, 3), dtype=np.float32)
        if style.startswith("conc_"):
            cedar_band = np.clip(1.0 - (yy_b - 128.0) / 56.0, 0.0, 1.0)
            slat_line = 0.86 + 0.14 * np.sin(2.0 * math.pi * yy_b / 20.0)
            cedar_col = np.array([0.88, 0.62, 0.34], dtype=np.float32) * slat_line[..., None]
            hall_col = np.array([1.00, 0.91, 0.76], dtype=np.float32)
            v_prof = 0.86 + 0.14 * np.exp(-((grad_y - 0.28) / 0.24) ** 2) - 0.12 * np.clip((grad_y - 0.72) / 0.28, 0.0, 1.0)
            hall_rgb = hall_col[None, None, :] * (v_prof * (0.94 + 0.08 * room_noise))[..., None]
            em = hall_rgb * (1.0 - cedar_band[..., None]) + cedar_col * (0.85 * cedar_band[..., None])
            for lx in (36, 112, 196, 276):
                em[176:240, lx : min(cw_b, lx + 18)] = np.array([1.00, 0.97, 0.90]) * 1.15
            em[160:172, :] *= 0.62
            em[616:628, :] *= 0.82
            if style == "conc_gate":
                em[144:940, 24:48] *= 0.36
                em[704:976, 144:296] *= 0.32
                em[696:716, 140:300] = np.array([0.96, 0.86, 0.70]) * 0.88
                em[432:560, 172:268] = np.array([0.52, 0.88, 1.00]) * 1.02
                em[784:992, 0:128] *= 0.28
            elif style == "conc_seat":
                em[144:940, 156:180] *= 0.38
                for sx in range(8, cw_b - 12, 32):
                    em[776:896, sx : sx + 24] *= 0.30
                em[896:1008, :] *= 0.26
            elif style == "conc_central":
                em[144:940, 276:300] *= 0.38
                em[312:392, 68:244] = np.array([0.98, 0.96, 0.88]) * 1.06
                em[332:372, 80:108] = np.array([0.92, 0.24, 0.22]) * 0.95
                em[332:372, 124:232] = np.array([0.22, 0.56, 0.42]) * 0.92
                em[824:1008, 16:116] *= 0.32
                em[824:1008, 224:324] *= 0.32
            elif style == "conc_cafe":
                em[144:940, 32:56] *= 0.38
                for px_p in (104, 184, 268):
                    d2 = (xx_b - px_p) ** 2 + ((yy_b - 336.0) * 0.5) ** 2
                    orb = np.exp(-d2 / (20.0 ** 2))
                    em += orb[..., None] * np.array([1.00, 0.78, 0.38]) * 0.38
                    em[168:312, px_p - 2 : px_p + 2] *= 0.40
                em[448:560, 88:168] = np.array([1.00, 0.88, 0.56]) * 1.05
                em[448:560, 192:284] = np.array([1.00, 0.84, 0.48]) * 1.02
                em[696:992, 72:316] = em[696:992, 72:316] * 0.36 + np.array([0.24, 0.14, 0.07])
        elif style == "office_span":
            hall_col = np.array([1.00, 0.92, 0.78], dtype=np.float32)
            v_prof = 0.84 + 0.16 * np.exp(-((grad_y - 0.24) / 0.24) ** 2)
            em = hall_col[None, None, :] * (v_prof * (0.94 + 0.08 * room_noise))[..., None]
            for lx in (40, 124, 224, 288):
                em[80:152, lx : min(cw_b, lx + 24)] = np.array([1.00, 0.97, 0.92]) * 1.12
            em[:, int(cw_b * 0.48) : int(cw_b * 0.54)] *= 0.34
            sp_y = int(BH * 0.68)
            gl_rgb[sp_y:, x0:x1] = np.array([0.42, 0.50, 0.52], dtype=np.float32) * (0.94 + 0.12 * room_noise[sp_y:, :, None])
            gl_r[sp_y:, x0:x1] = 0.24
            em[sp_y:, :] *= 0.10
        else:
            prof = np.exp(-((grad_y - 0.44) / 0.32) ** 2) * (0.70 + 0.40 * room_noise)
            col_s = np.full((1, cw_b), 0.18, dtype=np.float32)
            col_s[:, int(cw_b * 0.55) :] = 0.72
            em = (prof * col_s)[..., None] * np.array([0.96, 0.82, 0.58], dtype=np.float32) * 0.32
            em[int(BH * 0.78) :, :] *= 0.20

        m_mask = np.zeros((BH, cw_b), dtype=np.float32)
        m_mask[:5, :] = 1.0
        m_mask[-5:, :] = 1.0
        m_mask[:, :5] = 1.0
        m_mask[:, -5:] = 1.0
        gl_rgb[:, x0:x1] = gl_rgb[:, x0:x1] * (1.0 - 0.40 * m_mask[..., None]) + np.array([0.22, 0.24, 0.26]) * (0.40 * m_mask[..., None])
        gl_h[:, x0:x1] = 0.50 + 0.28 * m_mask
        em *= (1.0 - 0.85 * m_mask[..., None])
        gl_em[:, x0:x1] = np.clip(em, 0.0, 1.0)

    gl_rgb[:, 2040:half] = gl_rgb[:, 2039:2040]
    gl_em[:, 2040:half] = gl_em[:, 2039:2040]
    albedo[sl, :half] = gl_rgb
    height[sl, :half] = gl_h
    rough[sl, :half] = gl_r
    metal[sl, :half] = gl_m
    emissive[sl, :half] = gl_em

    # U 0.50..1.00 (2048 x 1024 px): Ultra-Crisp 4K Native Signage at EXACT 1:1 Pixel-to-World Aspect Ratios!
    sign_im = Image.new("RGB", (half, BH), (235, 236, 232))
    sign_em = Image.new("RGB", (half, BH), (0, 0, 0))
    ds = ImageDraw.Draw(sign_im)
    de = ImageDraw.Draw(sign_em)

    # 1) Bilingual Monument Sign (x=0..1444, y=0..520 -> 1444x520 px, aspect=2.777:1 matching 5.33m x 1.92m face!)
    ds.rectangle([0, 0, 1444, 520], fill=(228, 230, 224))
    de.rectangle([16, 16, 1428, 504], fill=(176, 162, 134))
    for drw, ink in [(ds, (36, 34, 32)), (de, (18, 16, 14))]:
        # True 1:1 aspect stylized airplane-'P' emblem on left (x=55..375, y=60..460)
        drw.arc([165, 96, 345, 276], start=-110, end=105, fill=ink, width=28)
        drw.polygon([(190, 120), (238, 120), (174, 412), (126, 412)], fill=ink)
        drw.polygon([(232, 206), (274, 206), (248, 412), (206, 412)], fill=ink)
        drw.polygon([(268, 278), (306, 278), (318, 412), (280, 412)], fill=ink)
        drw.line([(72, 118), (232, 226)], fill=ink, width=12)
        drw.polygon([(58, 92), (124, 118), (94, 148)], fill=ink)
        f_big = load_font(86, bold=True)
        f_sub = load_font(42, bold=True)
        drw.text((410, 56),  "PLATTSBURGH", fill=ink, font=f_big)
        drw.text((410, 148), "INTERNATIONAL", fill=ink, font=f_big)
        drw.text((410, 240), "AIRPORT", fill=ink, font=f_big)
        drw.text((410, 354), "AÉROPORT INTERNATIONAL DE", fill=ink, font=f_sub)
        drw.text((410, 412), "PLATTSBURGH", fill=ink, font=f_sub)

    # 2) Bilingual Curbside Canopy Fascia Signs (1408 x 160 px -> exact 8.80:1 matching 4.716m x 0.536m face!)
    f_can = load_font(82, bold=True)
    for y_top, label in [(540, "DEPARTURES  /  DÉPARTS"), (720, "ARRIVALS  /  ARRIVÉES")]:
        ds.rectangle([0, y_top, 1408, y_top + 160], fill=(22, 48, 54))
        ds.rectangle([8, y_top + 8, 1400, y_top + 152], outline=(196, 206, 204), width=5)
        bbox = ds.textbbox((0, 0), label, font=f_can)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = (1408 - tw) // 2 - bbox[0]
        ty = y_top + (160 - th) // 2 - bbox[1]
        ds.text((tx, ty), label, fill=(242, 246, 244), font=f_can)
        de.rectangle([10, y_top + 10, 1398, y_top + 150], fill=(46, 86, 92))
        de.text((tx, ty), label, fill=(235, 242, 238), font=f_can)

    # 3) Interior Suspended Concourse Wayfinding Sign (x=0..1016, y=892..1016 -> 1016x124 px, exact 8.19:1!)
    f_way = load_font(44, bold=True)
    w_lbl = "← GATES 1–2   |   BAGGAGE CLAIM / BAGAGES →"
    ds.rectangle([0, 892, 1016, 1016], fill=(24, 52, 56))
    ds.rectangle([6, 898, 1010, 1010], outline=(205, 214, 212), width=4)
    wb = ds.textbbox((0, 0), w_lbl, font=f_way)
    wtx = (1016 - (wb[2] - wb[0])) // 2 - wb[0]
    wty = 892 + (124 - (wb[3] - wb[1])) // 2 - wb[1]
    ds.text((wtx, wty), w_lbl, fill=(242, 246, 244), font=f_way)
    de.rectangle([8, 900, 1008, 1008], fill=(48, 90, 94))
    de.text((wtx, wty), w_lbl, fill=(235, 242, 238), font=f_way)

    # 3b) Dedicated Interior Lit-24/7 Swatches + Dark Door-Vision Glass (free pocket x=1024..1452, y=892..1016)
    #   Calibrated in sRGB -> linear (c^2.2 * 420 cd/m^2) so MSFS 2024 interior surfaces read as bright,
    #   warm-neutral light grey-beige (~26-36 cd/m^2 baseline bounce + strong 360-deg real interior lights)
    #   while recessed LED luminaires (UV_LIGHT_WARM) shine crisply at ~420 cd/m^2!
    #   - UV_INT_CEIL  (1024..1132): light warm off-white acoustic ceiling & back wall (albedo ~0.85 linear!)
    #   - UV_INT_CEDAR (1132..1240): rich golden cedar slat bulkhead w/ warm uplight bounce
    #   - UV_INT_FLOOR (1240..1348): light warm grey-beige terrazzo/holdroom floor (albedo ~0.59 linear!)
    #   - UV_DOOR_GLASS(1348..1452): dark reflective glass by day + warm interior glow at night (day/night switched!)
    ds.rectangle([1024, 892, 1132, 1016], fill=(238, 232, 220))
    de.rectangle([1024, 892, 1132, 1016], fill=(62, 58, 51))

    ds.rectangle([1132, 892, 1240, 1016], fill=(198, 142, 86))
    de.rectangle([1132, 892, 1240, 1016], fill=(72, 54, 34))
    for sy in range(896, 1016, 10):
        ds.line([(1132, sy), (1240, sy)], fill=(148, 98, 54), width=2)
        de.line([(1132, sy), (1240, sy)], fill=(50, 36, 20), width=2)

    ds.rectangle([1240, 892, 1348, 1016], fill=(204, 198, 186))
    de.rectangle([1240, 892, 1348, 1016], fill=(54, 51, 45))

    ds.rectangle([1348, 892, 1452, 1016], fill=(30, 44, 52))
    de.rectangle([1348, 892, 1452, 1016], fill=(196, 166, 116))

    # 4) Airside GATE 1..4 Internally-Illuminated Cabinet Faces (4 rows of 564 x 168 px -> exact 3.357:1 matching 2.536m x 0.756m face!)
    f_gate = load_font(104, bold=True)
    for gi, label in enumerate(["GATE 1", "GATE 2", "GATE 3", "GATE 4"]):
        gx0 = 1460
        gy0 = 8 + gi * 184
        gw, gh = 564, 168
        ds.rectangle([gx0, gy0, gx0 + gw, gy0 + gh], fill=(24, 54, 56))
        ds.rectangle([gx0 + 8, gy0 + 8, gx0 + gw - 8, gy0 + gh - 8], outline=(212, 220, 216), width=5)
        gb = ds.textbbox((0, 0), label, font=f_gate)
        gtx = gx0 + (gw - (gb[2] - gb[0])) // 2 - gb[0]
        gty = gy0 + (gh - (gb[3] - gb[1])) // 2 - gb[1]
        ds.text((gtx, gty), label, fill=(244, 248, 246), font=f_gate)
        # Crisp internal cabinet illumination (soft backlit evergreen field + bright readable white lettering!)
        de.rectangle([gx0 + 10, gy0 + 10, gx0 + gw - 10, gy0 + gh - 10], fill=(54, 94, 96))
        de.rectangle([gx0 + 12, gy0 + 12, gx0 + gw - 12, gy0 + gh - 12], outline=(136, 162, 160), width=4)
        de.text((gtx, gty), label, fill=(240, 246, 242), font=f_gate)

    # 5) Exterior & Interior Light Diffuser Lenses (x=1460..2024, y=744..1016)
    ds.rectangle([1460, 744, 1736, 1016], fill=(238, 242, 248))
    de.rectangle([1460, 744, 1736, 1016], fill=(255, 252, 244))
    ds.rectangle([1748, 744, 2024, 1016], fill=(246, 240, 228))
    de.rectangle([1748, 744, 2024, 1016], fill=(255, 240, 214))

    sign_arr = np.asarray(sign_im, dtype=np.float32) / 255.0
    # Subtle fine acrylic/brushed substrate micro-grain on signage
    s_grain = fbm_2d(BH, half, scales=(4, 16), weights=(0.5, 0.5), seed=899)
    sign_arr = np.clip(sign_arr * (0.97 + 0.06 * s_grain[..., None]), 0.0, 1.0)
    albedo[sl, half:] = sign_arr
    emissive[sl, half:] = np.asarray(sign_em, dtype=np.float32) / 255.0
    rough[sl, half:] = 0.38 + 0.08 * s_grain
    metal[sl, half:] = 0.06
    height[sl, half:] = 0.52 + 0.04 * (s_grain - 0.5)
    # Give UV_DOOR_GLASS pocket (x=1348..1452, y=892..1016) realistic low-roughness dielectric glass PBR!
    rough[sl, half + 1348 : half + 1452] = np.where(
        yy[:, :104] >= 892, 0.08, rough[sl, half + 1348 : half + 1452]
    )
    metal[sl, half + 1348 : half + 1452] = np.where(
        yy[:, :104] >= 892, 0.0, metal[sl, half + 1348 : half + 1452]
    )

    save_pbr_and_1k(out_dir, "kpbg_walls", albedo, height, ao, rough, metal, normal_strength=3.8)
    im_emi = Image.fromarray((np.clip(emissive, 0.0, 1.0) * 255.0).astype(np.uint8))
    im_emi.save(os.path.join(out_dir, "kpbg_terminal_emissive.png"), compress_level=4)
    im_emi.resize((LOD2_SIZE, LOD2_SIZE), Image.Resampling.LANCZOS).save(
        os.path.join(out_dir, "kpbg_terminal_emissive_1k.png"), compress_level=6
    )
    print("Generated Atlas Set 2 (metal panels/signage/glazing + emissive, 4096x4096 + 1K LOD2 copy)")


# ---------------------------------------------------------------------------
# Atlas Set 3 (4096 x 4096): Roofs, Mechanical Equipment, Copper, Rubber, Concrete
# Same exact normalized quadrant UVs as 2K, authored natively at 4096x4096 (4x pixels)!
# ---------------------------------------------------------------------------
def build_roof_atlas(out_dir: str):
    H = W = SIZE
    Q = SIZE // 2  # 2048 px per quadrant!
    albedo = np.zeros((H, W, 3), dtype=np.float32)
    height = np.full((H, W), 0.5, dtype=np.float32)
    rough = np.full((H, W), 0.80, dtype=np.float32)
    metal = np.zeros((H, W), dtype=np.float32)
    ao = np.ones((H, W), dtype=np.float32)

    # --- Quadrant Top-Left (2048x2048): SEAMLESS TILEABLE Architectural Asphalt Shingles ---
    # Exact 64 courses x 32px = 2048px tall! Mapped at 5.5" (0.140m) real exposure -> 8.96m upslope x 4.48m eave per tile!
    # Toroidal horizontal/vertical wrapping eliminates ANY seam when tiled across wide hip/gable roof planes!
    H5 = Q // 2  # 1024 px wide
    for side_idx, (c_start, is_north_moss) in enumerate([(0, False), (H5, True)]):
        rng = np.random.default_rng(901 + side_idx * 37)
        sh_rgb = np.full((Q, H5, 3), [0.16, 0.178, 0.190], dtype=np.float32)
        sh_h = np.full((Q, H5), 0.28, dtype=np.float32)
        sh_ao = np.full((Q, H5), 0.80, dtype=np.float32)
        row_h = 32  # exact 2048 / 32 = 64 integer courses for 100% seamless vertical tiling!
        for ci_r, r in enumerate(range(0, Q, row_h)):
            r1 = r + row_h
            # Restrained course-to-course tonal variation (no blotchy high-contrast bands!)
            course_tone = rng.uniform(0.92, 1.08)
            # Crisp deep shadow groove at bottom edge of every shingle course
            sh_rgb[r1 - 4 : r1, :] *= 0.34
            sh_h[r1 - 4 : r1, :] = 0.06
            sh_ao[r1 - 4 : r1, :] = 0.38
            # Exact seamless horizontal tab layout across 1024px (8 architectural tabs of 128px with half-tab stagger!)
            tab_w = 128
            stagger = (ci_r % 2) * (tab_w // 2) + ((ci_r // 2) % 3) * 21
            for ti_s in range(8):
                v = rng.uniform(0.87, 1.13) * course_tone
                col = np.clip(np.array([0.198 * v, 0.226 * v, 0.242 * v], dtype=np.float32), 0.06, 0.46)
                h_val = rng.uniform(0.58, 0.90)
                c_a = (stagger + ti_s * tab_w) % H5
                c_b = (stagger + (ti_s + 1) * tab_w) % H5
                if c_a < c_b:
                    sh_rgb[r : r1 - 4, c_a : max(c_a, c_b - 3)] = col
                    sh_h[r : r1 - 4, c_a : max(c_a, c_b - 3)] = h_val
                    sh_ao[r : r1 - 4, c_a : max(c_a, c_b - 3)] = 0.96
                    # Subtle dimensional laminate step inside each tab + crisp cutout slot
                    mid_x = c_a + (c_b - c_a) // 2
                    sh_rgb[r : r1 - 4, mid_x : max(mid_x, c_b - 3)] *= rng.uniform(0.93, 1.05)
                    sh_rgb[r:r1, max(0, c_b - 3) : c_b] *= 0.50
                    sh_h[r:r1, max(0, c_b - 3) : c_b] = 0.18
                else:
                    # Wraps seamlessly across right/left tile boundary!
                    sh_rgb[r : r1 - 4, c_a:H5] = col
                    sh_h[r : r1 - 4, c_a:H5] = h_val
                    sh_ao[r : r1 - 4, c_a:H5] = 0.96
                    if c_b > 3:
                        sh_rgb[r : r1 - 4, 0 : c_b - 3] = col
                        sh_h[r : r1 - 4, 0 : c_b - 3] = h_val
                        sh_ao[r : r1 - 4, 0 : c_b - 3] = 0.96
                    sh_rgb[r:r1, max(0, c_b - 3) : c_b] *= 0.50
                    sh_h[r:r1, max(0, c_b - 3) : c_b] = 0.18
        # Fine toroidal mineral granule micro-texture (zero blotches, seamless across tiles!)
        gran = 0.5 + 0.20 * np.clip(band_limited_noise_2d(Q, H5, f_min=18.0, f_max=96.0, seed=902 + side_idx), -2.0, 2.0) * 0.5
        gran = np.clip(gran, 0.25, 0.75)
        sh_rgb = np.clip(sh_rgb * (0.90 + 0.20 * gran[..., None]), 0.03, 0.46)
        if not is_north_moss:
            sh_rgb = np.clip(sh_rgb * 1.07 + 0.010, 0.03, 0.50)
        sh_r = np.clip(0.84 + 0.10 * (1.0 - gran), 0.72, 0.98)
        if is_north_moss:
            # Very subtle seamless toroidal moss tint on north slopes (never blotchy!)
            moss_b = clipped_blotch_mask(Q, H5, f_min=2.0, f_max=8.0, gain=0.55, seed=944)
            moss_m = np.clip(moss_b * 0.16, 0.0, 0.16)
            moss_col = np.array([0.14, 0.20, 0.14], dtype=np.float32)
            sh_rgb = sh_rgb * (1.0 - moss_m[..., None]) + moss_col * moss_m[..., None]
            sh_r = np.clip(sh_r + 0.05 * moss_m, 0.75, 0.99)
        albedo[:Q, c_start : c_start + H5] = sh_rgb
        height[:Q, c_start : c_start + H5] = np.clip(sh_h + 0.14 * (gran - 0.5), 0.0, 1.0)
        rough[:Q, c_start : c_start + H5] = sh_r
        ao[:Q, c_start : c_start + H5] = sh_ao

    # --- Quadrant Top-Right (2048x2048): Commercial Roof Membranes (TPO, EPDM, Standing-Seam) ---
    TH = int(Q * 0.75)  # 1536 px
    tpo_fine = fbm_2d(TH, Q, scales=(6, 24, 96), weights=(0.40, 0.35, 0.25), seed=1005)
    tpo_base = np.full((TH, Q, 3), [0.78, 0.775, 0.750], dtype=np.float32)
    yy = np.arange(TH, dtype=np.float32)[:, None]
    xx = np.arange(Q, dtype=np.float32)[None, :]
    # 4K TPO membrane roll seams (96px wide rolls + heat-welded step ridge + induction-weld fastener plates!)
    sheet_w = 96
    rng = np.random.default_rng(1002)
    for sc in range(0, Q, sheet_w):
        sc1 = min(Q, sc + sheet_w)
        tpo_base[:, sc:sc1] *= rng.uniform(0.972, 1.026)
    lap_x = ((xx % sheet_w) < 4).astype(np.float32)
    lap_step = ((xx % sheet_w) < 10).astype(np.float32)
    cross_lap = np.zeros((TH, Q), dtype=np.float32)
    for idx_s, sc in enumerate(range(0, Q, sheet_w)):
        off_y = (idx_s * 193) % 512
        for yr in range(off_y, TH, 512):
            cross_lap[yr : min(TH, yr + 4), sc : min(Q, sc + sheet_w)] = 1.0
    all_seams = np.clip(lap_x + cross_lap, 0.0, 1.0)
    tpo_base *= (0.965 + 0.06 * tpo_fine[..., None]) * (1.0 - 0.065 * all_seams[..., None])
    tpo_h = 0.54 + 0.035 * lap_step - 0.08 * all_seams + 0.03 * (tpo_fine - 0.5)
    tpo_ao = np.clip(1.0 - 0.10 * all_seams, 0.62, 1.0)
    # Subtle induction-weld circular plate fastener dimples along roll lap edges!
    for sc in range(12, Q, sheet_w):
        for yr in range(24, TH - 24, 64):
            tpo_h[yr - 3 : yr + 4, sc - 3 : sc + 4] += 0.05
            tpo_base[yr - 3 : yr + 4, sc - 3 : sc + 4] *= 0.96
    tpo_r = np.full((TH, Q), 0.70, dtype=np.float32) + 0.08 * (1.0 - tpo_fine)

    pond_mask = clipped_blotch_mask(TH, Q, f_min=1.5, f_max=6.0, gain=0.70, seed=1012)
    silt_col = np.array([0.50, 0.485, 0.45], dtype=np.float32)
    tpo_base = tpo_base * (1.0 - 0.11 * pond_mask[..., None]) + silt_col * (0.11 * pond_mask[..., None])
    tpo_r = np.clip(tpo_r - 0.08 * pond_mask, 0.46, 0.94)
    tpo_ao = np.clip(tpo_ao * (1.0 - 0.06 * pond_mask), 0.60, 1.0)

    dr_streaks = vertical_streaks(TH, Q, seed=1018, density=0.26)
    tpo_base = tpo_base * (1.0 - 0.08 * dr_streaks[..., None]) + np.array([0.46, 0.45, 0.42], dtype=np.float32) * (0.08 * dr_streaks[..., None])

    apron_dust = (np.clip((yy - (TH * 0.84)) / (TH * 0.16), 0.0, 1.0) ** 1.6) * (0.50 + 0.65 * pond_mask)
    soot_col = np.array([0.34, 0.34, 0.33], dtype=np.float32)
    tpo_base = tpo_base * (1.0 - 0.12 * apron_dust[..., None]) + soot_col * (0.12 * apron_dust[..., None])
    tpo_r = np.clip(tpo_r + 0.05 * apron_dust, 0.46, 0.96)

    parapet_grime = (np.clip(1.0 - yy / 44.0, 0.0, 1.0) ** 1.5) * (0.55 + 0.55 * pond_mask)
    tpo_base *= (1.0 - 0.10 * parapet_grime[..., None])

    albedo[:TH, Q:] = np.clip(tpo_base, 0.0, 1.0)
    height[:TH, Q:] = np.clip(tpo_h, 0.0, 1.0)
    rough[:TH, Q:] = tpo_r
    ao[:TH, Q:] = tpo_ao

    # Medium-Dark Weathered EPDM (1024x512, Porte-Cochere & Concourse Holdroom Carpet fallback!)
    EH = Q - TH  # 512 px
    ep_n = fbm_2d(EH, H5, scales=(6, 24, 96), weights=(0.40, 0.35, 0.25), seed=1051)
    ep_blotch = clipped_blotch_mask(EH, H5, f_min=2.0, f_max=10.0, gain=0.70, seed=1055)
    ep_rgb = np.full((EH, H5, 3), [0.39, 0.40, 0.41], dtype=np.float32) * (0.92 + 0.15 * ep_n[..., None])
    ep_seam = ((np.arange(H5)[None, :] % 128) < 5).astype(np.float32)
    ep_rgb *= (1.0 - 0.14 * ep_seam[..., None])
    ep_rgb = ep_rgb * (1.0 - 0.14 * ep_blotch[..., None]) + np.array([0.48, 0.47, 0.45], dtype=np.float32) * (0.14 * ep_blotch[..., None])
    albedo[TH:Q, Q : Q + H5] = np.clip(ep_rgb, 0.0, 1.0)
    height[TH:Q, Q : Q + H5] = 0.50 - 0.10 * ep_seam + 0.08 * (ep_n - 0.5)
    rough[TH:Q, Q : Q + H5] = 0.84
    ao[TH:Q, Q : Q + H5] = 1.0 - 0.16 * ep_seam

    # Architectural Standing-Seam Curved Metal Roof (1024x512)
    ss_x = np.arange(H5, dtype=np.float32)[None, :]
    ss_n = fbm_2d(EH, H5, scales=(10, 48), weights=(0.45, 0.55), seed=1061)
    ss_rib = ((ss_x % 48) < 6).astype(np.float32)
    ss_shd = (((ss_x % 48) >= 6) & ((ss_x % 48) < 10)).astype(np.float32)
    ss_rgb = np.full((EH, H5, 3), [0.80, 0.805, 0.790], dtype=np.float32) * (0.95 + 0.09 * ss_n[..., None])
    ss_rgb = ss_rgb * (1.0 - 0.18 * ss_shd[..., None]) + np.array([0.87, 0.87, 0.85], dtype=np.float32) * (0.12 * ss_rib[..., None])
    ss_y = np.linspace(0.0, 1.0, EH, dtype=np.float32)[:, None]
    eave_gr = np.clip((ss_y - 0.80) / 0.20, 0.0, 1.0) ** 1.5
    ss_rgb *= (1.0 - 0.10 * eave_gr[..., None])
    albedo[TH:Q, Q + H5 :] = np.clip(ss_rgb, 0.0, 1.0)
    height[TH:Q, Q + H5 :] = np.clip(0.45 + 0.48 * ss_rib - 0.16 * ss_shd + 0.04 * (ss_n - 0.5), 0.0, 1.0)
    rough[TH:Q, Q + H5 :] = 0.44 + 0.08 * eave_gr
    metal[TH:Q, Q + H5 :] = 0.42
    ao[TH:Q, Q + H5 :] = np.clip(1.0 - 0.24 * ss_shd, 0.55, 1.0)

    # --- Quadrant Bottom-Left (2048x2048): Equipment, Copper, Walkway Pads, Rubber ---
    # 1) Galvanized Sheet Metal / RTU Housing w/ riveted panel seams (1024x1024)
    gn = fbm_2d(H5, H5, scales=(8, 32, 128), weights=(0.35, 0.35, 0.30), seed=1101)
    galv = np.broadcast_to(np.array([0.58, 0.60, 0.61], dtype=np.float32), (H5, H5, 3)).copy() * (0.86 + 0.26 * gn[..., None])
    g_seam = np.clip(((np.arange(H5)[:, None] % 128) < 4).astype(np.float32) + ((np.arange(H5)[None, :] % 256) < 4).astype(np.float32), 0.0, 1.0)
    g_h = 0.60 - 0.28 * g_seam
    for pr in range(0, H5, 128):
        for pc in range(0, H5, 256):
            for fx in (pc + 12, min(H5 - 4, pc + 244)):
                for fy in (pr + 12, min(H5 - 4, pr + 116)):
                    galv[fy - 3 : fy + 3, fx - 3 : fx + 3] *= 0.62
                    g_h[fy - 3 : fy + 3, fx - 3 : fx + 3] = 0.86
    albedo[Q : Q + H5, :H5] = galv * (1.0 - 0.24 * g_seam[..., None])
    height[Q : Q + H5, :H5] = g_h
    rough[Q : Q + H5, :H5] = 0.42 + 0.14 * (1.0 - gn)
    metal[Q : Q + H5, :H5] = 0.72
    ao[Q : Q + H5, :H5] = 1.0 - 0.26 * g_seam

    # 2) RTU Louver / Condenser Coil Finned Grille (1024x1024)
    ly = np.arange(H5, dtype=np.float32)[:, None]
    lx = np.arange(H5, dtype=np.float32)[None, :]
    coil = np.clip(((ly % 10) < 5).astype(np.float32) * 0.72 + ((lx % 24) < 4).astype(np.float32) * 0.28, 0.0, 1.0)
    albedo[Q : Q + H5, H5:Q] = np.where(coil[..., None] > 0.4, [0.34, 0.36, 0.38], [0.085, 0.095, 0.105]).astype(np.float32)
    height[Q : Q + H5, H5:Q] = 0.18 + 0.64 * coil
    rough[Q : Q + H5, H5:Q] = 0.50
    metal[Q : Q + H5, H5:Q] = 0.60
    ao[Q : Q + H5, H5:Q] = 0.42 + 0.52 * coil

    # 3) Weathered Architectural Copper Gutters & Downspouts (1024x1024)
    cn = fbm_2d(H5, H5, scales=(10, 48, 160), weights=(0.35, 0.35, 0.30), seed=1102)
    cop = np.array([0.62, 0.33, 0.20], dtype=np.float32)[None, None, :] * (0.80 + 0.35 * cn[..., None])
    patina = np.clip((cn - 0.68) / 0.32, 0.0, 1.0) * 0.35
    cop = cop * (1.0 - patina[..., None]) + np.array([0.28, 0.46, 0.40], dtype=np.float32) * patina[..., None]
    albedo[Q + H5 :, :H5] = np.clip(cop, 0.0, 1.0)
    height[Q + H5 :, :H5] = 0.55 + 0.10 * (cn - 0.5)
    rough[Q + H5 :, :H5] = 0.34 + 0.25 * patina
    metal[Q + H5 :, :H5] = 0.85 * (1.0 - patina)

    # 4) Roof Rubber Walkway Pad (1024x512) + Pleated Accordion Rubber & Tires (1024x512)
    H25 = H5 // 2  # 512
    wy_p = np.arange(H25, dtype=np.float32)[:, None]
    wx_p = np.arange(H5, dtype=np.float32)[None, :]
    diam = ((np.abs(((wx_p + wy_p) % 32) - 16) < 4) | (np.abs(((wx_p - wy_p) % 32) - 16) < 4)).astype(np.float32)
    wn = fbm_2d(H25, H5, scales=(8, 32), weights=(0.5, 0.5), seed=1104)
    wp_rgb = np.full((H25, H5, 3), [0.36, 0.37, 0.38], dtype=np.float32) * (0.90 + 0.18 * wn[..., None]) * (0.92 + 0.14 * diam[..., None])
    wp_rgb[:12, :] = [0.56, 0.52, 0.30]
    wp_rgb[-12:, :] = [0.56, 0.52, 0.30]
    albedo[Q + H5 : Q + H5 + H25, H5:Q] = np.clip(wp_rgb, 0.0, 1.0)
    height[Q + H5 : Q + H5 + H25, H5:Q] = 0.40 + 0.40 * diam
    rough[Q + H5 : Q + H5 + H25, H5:Q] = 0.84
    metal[Q + H5 : Q + H5 + H25, H5:Q] = 0.02
    ao[Q + H5 : Q + H5 + H25, H5:Q] = 0.70 + 0.26 * diam

    pleat = 0.5 + 0.5 * np.sin(2.0 * math.pi * lx[:H25, :] / 32.0)
    rn = fbm_2d(H25, H5, scales=(8, 32), weights=(0.5, 0.5), seed=1103)
    albedo[Q + H5 + H25 :, H5:Q] = (0.055 + 0.045 * pleat[..., None]) * (0.85 + 0.30 * rn[..., None])
    height[Q + H5 + H25 :, H5:Q] = 0.25 + 0.55 * pleat
    rough[Q + H5 + H25 :, H5:Q] = 0.78
    metal[Q + H5 + H25 :, H5:Q] = 0.02
    ao[Q + H5 + H25 :, H5:Q] = 0.55 + 0.45 * pleat

    # --- Quadrant Bottom-Right (2048x2048): Concrete Plinth/Terrazzo + Safety Yellow & Dark Steel ---
    cw = int(Q * 0.70)  # 1433 px
    cc_n = fbm_2d(Q, cw, scales=(6, 24, 96, 256), weights=(0.25, 0.30, 0.25, 0.20), seed=1201)
    cc_rgb = np.broadcast_to(np.array([0.52, 0.51, 0.48], dtype=np.float32), (Q, cw, 3)).copy() * (0.84 + 0.30 * cc_n[..., None])
    cc_j = np.clip(((np.arange(Q)[:, None] % 256) < 6).astype(np.float32) + ((np.arange(cw)[None, :] % 256) < 6).astype(np.float32), 0.0, 1.0)
    albedo[Q:, Q : Q + cw] = cc_rgb * (1.0 - 0.26 * cc_j[..., None])
    height[Q:, Q : Q + cw] = 0.55 - 0.32 * cc_j + 0.12 * (cc_n - 0.5)
    rough[Q:, Q : Q + cw] = 0.84
    ao[Q:, Q : Q + cw] = 1.0 - 0.32 * cc_j

    albedo[Q : Q + H5, Q + cw :] = [0.84, 0.62, 0.05]  # Safety yellow painted steel bollards/guardrails
    albedo[Q + H5 :, Q + cw :] = [0.10, 0.11, 0.12]    # Matte dark charcoal structural steel trim/brackets
    rough[Q : Q + H5, Q + cw :] = 0.40
    rough[Q + H5 :, Q + cw :] = 0.46
    metal[Q : Q + H5, Q + cw :] = 0.32
    metal[Q + H5 :, Q + cw :] = 0.58

    save_pbr_and_1k(out_dir, "kpbg_roof", albedo, height, ao, rough, metal, normal_strength=3.6)
    print("Generated Atlas Set 3 (roof/equipment/concrete, 4096x4096 + 1K LOD2 copy)")


def generate_all(out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    build_masonry_atlas(out_dir)
    build_walls_atlas(out_dir)
    build_roof_atlas(out_dir)
    build_detail_mottle(out_dir)


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "out", "gltf", "textures")
    generate_all(out)
