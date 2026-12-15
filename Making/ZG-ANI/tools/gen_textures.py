"""程序化生成 PBR 贴图集（albedo / normal / roughness / height / ao）。

不下载素材，全部用噪声和几何形状算，可无缝平铺。输出给渲染器直接吃：

    ResourceBundle/textures/<name>/{albedo,normal,roughness,height,ao}.png

    python tools/gen_textures.py --size 1024
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- 噪声

def _value_noise(size: int, freq: int, rng: np.random.Generator) -> np.ndarray:
    grid = rng.random((freq, freq)).astype(np.float32)
    xs = np.linspace(0.0, freq, size, endpoint=False, dtype=np.float32)
    x0 = np.floor(xs).astype(np.int32)
    fx = xs - x0
    fx = fx * fx * (3.0 - 2.0 * fx)
    x1 = (x0 + 1) % freq
    x0 %= freq
    a = grid[np.ix_(x0, x0)]
    b = grid[np.ix_(x1, x0)]
    c = grid[np.ix_(x0, x1)]
    d = grid[np.ix_(x1, x1)]
    fx2 = fx[None, :]
    fy2 = fx[:, None]
    top = a + (b - a) * fx2
    bot = c + (d - c) * fx2
    return top + (bot - top) * fy2


def fbm(size: int, base_freq: int, octaves: int, gain: float, rng: np.random.Generator) -> np.ndarray:
    out = np.zeros((size, size), dtype=np.float32)
    amp, total, freq = 1.0, 0.0, base_freq
    for _ in range(octaves):
        if freq >= size:
            break
        out += _value_noise(size, freq, rng) * amp
        total += amp
        amp *= gain
        freq *= 2
    return out / max(total, 1e-6)


def height_to_normal(height: np.ndarray, strength: float) -> np.ndarray:
    h = height.astype(np.float32)
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5
    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)


def height_to_ao(height: np.ndarray, radius: int, strength: float) -> np.ndarray:
    k = radius * 2 + 1
    acc = np.zeros_like(height, dtype=np.float32)
    for i in range(-radius, radius + 1):
        acc += np.roll(height, i, axis=0)
        acc += np.roll(height, i, axis=1)
    acc /= k * 2.0
    return np.clip(1.0 - np.clip(acc - height, 0.0, 1.0) * strength, 0.0, 1.0)


# ---------------------------------------------------------------- 材质配方

def _bricks(size: int, rng, *, rows: int, cols: int, mortar: float,
            tint: tuple[float, float, float], tint_var: float, rough: float) -> dict:
    alb = np.zeros((size, size, 3), dtype=np.float32)
    row_h = size / rows
    col_w = size / cols
    ys = np.arange(size, dtype=np.float32)[:, None]
    xs = np.arange(size, dtype=np.float32)[None, :]

    row = np.floor(ys / row_h).astype(np.int32)
    offset = (row % 2) * 0.5 * col_w
    col = np.floor(((xs + offset) % size) / col_w).astype(np.int32)

    local_y = (ys % row_h) / row_h
    local_x = (((xs + offset) % size) % col_w) / col_w
    edge = np.minimum(np.minimum(local_y, 1.0 - local_y) * row_h,
                      np.minimum(local_x, 1.0 - local_x) * col_w)
    # mortar 按 1024 基准给，2048 时同一条缝不该被切细一半
    seam = np.clip(edge / max(mortar * size / 1024.0, 1e-3), 0.0, 1.0)
    seam = seam * seam * (3.0 - 2.0 * seam)

    grain = fbm(size, 8, 5, 0.55, rng)
    chips = fbm(size, 48, 3, 0.5, rng)
    brick_id = (row * 97 + col * 31) % 1000
    tone = (np.sin(brick_id * 12.9898) * 43758.5453) % 1.0
    tone = 0.5 + (tone - 0.5) * tint_var

    h = seam * (0.72 + grain * 0.22) + (1.0 - seam) * 0.18 + chips * 0.05
    for i in range(3):
        col_rgb = tint[i] * (0.82 + tone * 0.36) * (0.86 + grain * 0.30)
        # 缝里是积了几十年的灰泥，比砖面暗一截；写亮灰浆的话整面墙会浮成白格子
        mortar_rgb = 0.11 + grain * 0.07
        alb[:, :, i] = (col_rgb * seam + mortar_rgb * (1.0 - seam)) * (0.92 + chips * 0.16)

    rough_map = np.clip(rough + (1.0 - seam) * 0.25 + (grain - 0.5) * 0.18, 0.05, 1.0)
    return {"height": h, "albedo": np.clip(alb, 0.0, 1.0), "rough": rough_map}


def _stone_slabs(size: int, rng) -> dict:
    out = _bricks(size, rng, rows=3, cols=3, mortar=6.0,
                  tint=(0.72, 0.70, 0.66), tint_var=0.16, rough=0.34)
    vein = fbm(size, 6, 6, 0.5, rng)
    vein = 1.0 - np.clip(np.abs(vein - 0.5) * 12.0, 0.0, 1.0)
    out["albedo"] = out["albedo"] * (0.96 + vein * 0.06)[:, :, None]
    out["height"] = np.clip(out["height"] + vein * 0.03, 0.0, 1.0)
    return out


def _roof_tiles(size: int, rng) -> dict:
    ys = np.arange(size, dtype=np.float32)[:, None] / size
    xs = np.arange(size, dtype=np.float32)[None, :] / size
    runs, rows = 22, 14
    u = (xs * runs) % 1.0
    v = (ys * rows + np.floor(xs * runs) * 0.5) % 1.0
    tube = np.sin(u * math.pi) ** 0.7
    lap = np.clip(v / 0.22, 0.0, 1.0)
    lap = lap * lap * (3.0 - 2.0 * lap)
    grain = fbm(size, 10, 4, 0.5, rng)

    h = tube * 0.72 * lap + 0.12 + grain * 0.08
    glaze = np.clip(tube * 0.6 + 0.4, 0.0, 1.0)
    base = np.array([0.86, 0.44, 0.03], dtype=np.float32)
    alb = base[None, None, :] * (0.72 + glaze[:, :, None] * 0.5)
    alb = alb * (0.94 + grain[:, :, None] * 0.12) * (0.88 + lap[:, :, None] * 0.18)
    rough = np.clip(0.10 + (1.0 - glaze) * 0.34 + (grain - 0.5) * 0.10, 0.03, 1.0)
    return {"height": h, "albedo": np.clip(alb, 0.0, 1.0), "rough": rough}


def _plaster_red(size: int, rng) -> dict:
    grain = fbm(size, 12, 6, 0.55, rng)
    coarse = fbm(size, 5, 4, 0.6, rng)
    streak = np.clip((fbm(size, 2, 3, 0.5, rng) - 0.55) * 3.0, 0.0, 1.0)
    h = grain * 0.5 + coarse * 0.5 - streak * 0.12
    base = np.array([0.34, 0.035, 0.025], dtype=np.float32)
    alb = base[None, None, :] * (0.82 + grain[:, :, None] * 0.30)
    alb = alb * (1.0 - streak[:, :, None] * 0.20)
    rough = np.clip(0.66 + (coarse - 0.5) * 0.16, 0.2, 1.0)
    return {"height": h, "albedo": np.clip(alb, 0.0, 1.0), "rough": rough}


def _wood_door(size: int, rng) -> dict:
    grain = fbm(size, 3, 5, 0.6, rng)
    fine = fbm(size, 40, 3, 0.5, rng)
    planks = 6
    px = (np.arange(size, dtype=np.float32)[None, :] / size * planks) % 1.0
    gap = np.clip(np.minimum(px, 1.0 - px) / 0.06, 0.0, 1.0)
    gap = gap * gap * (3.0 - 2.0 * gap)

    rings = np.sin((grain * 18.0 + fine * 4.0) * math.pi) * 0.5 + 0.5
    h = (0.30 + rings * 0.10) * gap + gap * 0.35 + fine * 0.05
    base = np.array([0.30, 0.045, 0.035], dtype=np.float32)
    alb = base[None, None, :] * (0.78 + rings[:, :, None] * 0.34)
    alb = alb * (0.62 + gap[:, :, None] * 0.38)
    rough = np.clip(0.42 + (1.0 - rings) * 0.20, 0.1, 1.0)
    return {"height": h, "albedo": np.clip(alb, 0.0, 1.0), "rough": rough}


def _grass(size: int, rng) -> dict:
    blades = fbm(size, 96, 4, 0.5, rng)
    tufts = fbm(size, 24, 3, 0.55, rng)
    patch = fbm(size, 6, 5, 0.6, rng)
    h = blades * 0.40 + tufts * 0.35 + patch * 0.25
    base = np.array([0.115, 0.195, 0.062], dtype=np.float32)
    alb = base[None, None, :] * (0.50 + blades[:, :, None] * 0.98)
    alb = alb * (0.70 + patch[:, :, None] * 0.58)
    rough = np.clip(0.92 + (patch - 0.5) * 0.08, 0.5, 1.0)
    return {"height": h, "albedo": np.clip(alb, 0.0, 1.0), "rough": rough}


def _ground_weathered(size: int, rng) -> dict:
    out = _bricks(size, rng, rows=4, cols=4, mortar=5.0,
                  tint=(0.42, 0.40, 0.37), tint_var=0.18, rough=0.62)
    dirt = fbm(size, 7, 6, 0.55, rng)
    out["albedo"] = out["albedo"] * (0.70 + dirt[:, :, None] * 0.62)
    out["rough"] = np.clip(out["rough"] * (0.9 + dirt * 0.2), 0.1, 1.0)
    out["height"] = np.clip(out["height"] * (0.85 + dirt * 0.3), 0.0, 1.0)
    return out


RECIPES = {
    "brick_red":   lambda s, r: _bricks(s, r, rows=14, cols=7, mortar=5.0,
                                        tint=(0.44, 0.055, 0.038), tint_var=0.26, rough=0.70),
    "stone_white": _stone_slabs,
    "roof_tile":   _roof_tiles,
    "plaster_red": _plaster_red,
    "wood_door":   _wood_door,
    "grass":       _grass,
    "ground_slab": _ground_weathered,
}

NORMAL_STRENGTH = {
    "brick_red": 18.0, "stone_white": 7.0, "roof_tile": 10.0,
    "plaster_red": 5.0, "wood_door": 12.0, "grass": 24.0, "ground_slab": 16.0,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--out", default="ResourceBundle/textures")
    ap.add_argument("--seed", type=int, default=20261214)
    args = ap.parse_args()

    out_root = Path(args.out)
    if not out_root.is_absolute():
        out_root = ROOT / out_root
    out_root.mkdir(parents=True, exist_ok=True)

    for i, (name, recipe) in enumerate(RECIPES.items()):
        rng = np.random.default_rng(args.seed + i * 7717)
        data = recipe(args.size, rng)
        folder = out_root / name
        folder.mkdir(parents=True, exist_ok=True)

        alb = (np.clip(data["albedo"], 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
        Image.fromarray(alb, "RGB").save(folder / "albedo.png")

        h = np.clip(data["height"], 0, 1).astype(np.float32)
        Image.fromarray((height_to_normal(h, NORMAL_STRENGTH.get(name, 8.0) * args.size / 1024.0) * 255).astype(np.uint8),
                        "RGB").save(folder / "normal.png")
        Image.fromarray((np.clip(data["rough"], 0, 1) * 255).astype(np.uint8), "L").save(
            folder / "roughness.png")
        Image.fromarray((h * 255).astype(np.uint8), "L").save(folder / "height.png")
        Image.fromarray((height_to_ao(h, max(2, args.size // 128), 2.4) * 255).astype(np.uint8),
                        "L").save(folder / "ao.png")
        print(f"[贴图] {name:12s} {args.size}x{args.size} -> {folder.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
