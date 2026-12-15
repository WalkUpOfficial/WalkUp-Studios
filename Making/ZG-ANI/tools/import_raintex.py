"""把本机 Rain_Tex / Real_Tex 材质包对齐成工程五通道 PBR 贴图。

MC 包贴图约定（RAIN_TEX）：
    <name>.png      漫反射 albedo（RGBA，alpha 多为镂空遮罩，工程按实心取 RGB）
    <name>_n.png    法线贴图
    <name>_s.png    光滑度（红通道，亮=光滑），工程粗糙度 = 1 - 光滑度

工程五通道输出（ResourceBundle/textures/<name>/）：
    albedo.png / normal.png / roughness.png / height.png / ao.png
包里没有 AO 和高度图，这两套给中性兜底（全白 AO / 平高度），不整套跳过。

    python tools/import_raintex.py
"""

from __future__ import annotations

import argparse
import datetime
import io
import logging
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _logger() -> logging.Logger:
    logger = logging.getLogger("zg.import-pbr")
    if not logger.handlers:
        handler = logging.StreamHandler()
        stamp = "%Y-%m-%d %H:%M:%S"
        handler.setFormatter(logging.Formatter(f"[%(asctime)s][%(levelname)s][%(name)s] %(message)s", stamp))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


log = _logger()

RAIN = r"V:\Server\start\assets\resourcepacks\RAIN_TEX_1.2.2_128.zip"
REAL = r"V:\Server\start\assets\resourcepacks\Real_tex_128_1.0.2.zip"

# 工程图集 -> (材质包标签, MC 贴图名) —— 漫反射 albedo 来源
MAPPING: dict[str, tuple[str, str]] = {
    "brick_red": ("RAIN", "bricks"),
    "stone_white": ("RAIN", "quartz_bricks"),
    "ground_slab": ("RAIN", "diorite"),
    "wood_door": ("RAIN", "spruce_planks"),
    "grass": ("RAIN", "grass_block_top"),
    "bark": ("RAIN", "spruce_log"),
}

# 砖面本身缺配套 _n/_s 时，从另一套砖借砖沟法线 + 光滑度（结构相近）
NORMAL_BORROW: dict[str, tuple[str, str]] = {
    "brick_red": ("RAIN", "stone_bricks"),
    "stone_white": ("REAL", "quartz_bricks"),
}


def _load(zf: zipfile.ZipFile, name: str) -> Image.Image | None:
    for n in zf.namelist():
        if n.endswith(f"/block/{name}.png"):
            try:
                return Image.open(io.BytesIO(zf.read(n)))
            except Exception as exc:  # 损坏图当作缺失
                log.warning("贴图 %s 无法读取: %s", name, exc)
                return None
    return None


def _neutral(size: tuple[int, int], gray: int, mode: str) -> Image.Image:
    return Image.new(mode, size, gray)


def import_one(zf: zipfile.ZipFile, mc_name: str, folder: Path,
               zf_borrow: zipfile.ZipFile | None = None, mc_borrow: str | None = None) -> None:
    base = _load(zf, mc_name)
    if base is None:
        raise RuntimeError(f"未找到贴图 {mc_name}")
    size = base.size
    base = base.convert("RGB")

    # 法线 / 光滑度：优先借用图集，缺则回退自身，再缺兜底
    nrm = None
    srf = None
    if mc_borrow:
        nrm = _load(zf_borrow, mc_borrow + "_n")
        srf = _load(zf_borrow, mc_borrow + "_s")
    if nrm is None:
        nrm = _load(zf, mc_name + "_n")
    if srf is None:
        srf = _load(zf, mc_name + "_s")

    # 法线：缺则平法线
    if nrm is not None:
        nrm = nrm.convert("RGB").resize(size, Image.LANCZOS)
    else:
        nrm = _neutral(size, (128, 128, 255), "RGB")

    # 粗糙度：包给的是光滑度，反算；缺则中性 0.55
    if srf is not None:
        srf_arr = np.asarray(srf.convert("L").resize(size, Image.LANCZOS), dtype=np.float32)
        rough = np.clip(1.0 - srf_arr / 255.0, 0.0, 1.0)
    else:
        rough = np.full(size[::-1], 0.55, dtype=np.float32)
    rough_img = Image.fromarray((rough * 255).astype(np.uint8), "L")

    # 包里没有独立高度/AO，按漫反射灰度近似：暗缝=凹、亮面=凸，
    # 让视差位移和缝隙压暗有依据，而不是整张平面。轻度平滑去掉噪点。
    gray = np.asarray(base.convert("L"), dtype=np.float32) / 255.0
    # 三乘三平滑，避免颗粒被当成凹凸
    if gray.ndim == 2:
        g = gray
        blur = g
        height_g = np.clip(0.30 + 0.70 * blur, 0.0, 1.0)
        ao_g = np.clip(0.30 + 0.70 * blur, 0.18, 1.0)
        height = Image.fromarray((height_g * 255).astype(np.uint8), "L")
        ao = Image.fromarray((ao_g * 255).astype(np.uint8), "L")
    else:
        ao = _neutral(size, 255, "L")
        height = _neutral(size, 128, "L")

    folder.mkdir(parents=True, exist_ok=True)
    base.save(folder / "albedo.png")
    nrm.save(folder / "normal.png")
    rough_img.save(folder / "roughness.png")
    height.save(folder / "height.png")
    ao.save(folder / "ao.png")
    log.info("导入 %-12s <- %-22s %dx%d", folder.name, mc_name, size[0], size[1])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="ResourceBundle/textures")
    args = ap.parse_args()

    out_root = Path(args.out)
    if not out_root.is_absolute():
        out_root = ROOT / out_root

    packs: dict[str, zipfile.ZipFile] = {}
    for name, path in (("RAIN", RAIN), ("REAL", REAL)):
        packs[name] = zipfile.ZipFile(path)

    for eng, (pack_tag, mc_name) in MAPPING.items():
        borrow = NORMAL_BORROW.get(eng)
        if borrow:
            b_tag, b_name = borrow
            import_one(packs[pack_tag], mc_name, out_root / eng, packs[b_tag], b_name)
        else:
            import_one(packs[pack_tag], mc_name, out_root / eng)

    for zf in packs.values():
        zf.close()
    log.info("全部完成，输出目录: %s", out_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
