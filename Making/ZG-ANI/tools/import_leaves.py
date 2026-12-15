"""从 RAIN_TEX 抽取镂空叶子图集，对齐成工程五通道（保留 alpha 供片元剔除）。

MC 叶子贴图是透明背景的叶簇剪影；工程 albedo 用 RGBA 保留 alpha，
normal / roughness / height / ao 给中性兜底，交叉面片 + alpha cutout 渲染。

    python tools/import_leaves.py
"""

from __future__ import annotations

import io
import logging
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent

logger = logging.getLogger("zg.import-leaves")
if not logger.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("[%(asctime)s][%(levelname)s][%(name)s] %(message)s"))
    logger.addHandler(h)
    logger.setLevel(logging.INFO)

RAIN = r"V:\Server\start\assets\resourcepacks\RAIN_TEX_1.2.2_128.zip"
SOURCE = "acacia_leaves"          # 实心占比最高、叶簇最密
TARGET = "leaves"


def _load(zf: zipfile.ZipFile, name: str) -> Image.Image | None:
    for n in zf.namelist():
        if n.endswith(f"/block/{name}.png"):
            try:
                return Image.open(io.BytesIO(zf.read(n)))
            except Exception as exc:
                logger.warning("贴图 %s 无法读取: %s", name, exc)
                return None
    return None


def main() -> int:
    zf = zipfile.ZipFile(RAIN)
    base = _load(zf, SOURCE)
    if base is None:
        raise RuntimeError(f"未找到叶子贴图 {SOURCE}")
    size = base.size
    base = base.convert("RGBA")

    # 叶簇粗糙，无几何高度；AO 全亮，避免整片叶冠被压暗
    rough = np.full(size[::-1], 0.85, dtype=np.float32)
    height = Image.new("L", size, 128)
    ao = Image.new("L", size, 255)
    normal = Image.new("RGB", size, (128, 128, 255))

    out = ROOT / "ResourceBundle" / "textures" / TARGET
    out.mkdir(parents=True, exist_ok=True)
    base.save(out / "albedo.png")
    normal.save(out / "normal.png")
    Image.fromarray((rough * 255).astype(np.uint8), "L").save(out / "roughness.png")
    height.save(out / "height.png")
    ao.save(out / "ao.png")
    logger.info("导入叶子图集 %s <- %s %dx%d", TARGET, SOURCE, size[0], size[1])
    zf.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
