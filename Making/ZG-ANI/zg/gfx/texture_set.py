"""PBR 贴图集：从 ResourceBundle/textures/<name>/ 读 albedo / normal / roughness / height / ao。

贴图全部是程序化生成的（tools/gen_textures.py），四张一套，缺一张就整组不启用，
免得渲染出来一半有纹理一半没有，比没有更难看。
"""

from __future__ import annotations

from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

from ..log import get_logger

log = get_logger(__name__)

LAYERS = ("albedo", "normal", "roughness", "height", "ao")


class TextureSet:
    """一套贴图 + 它的采样状态。"""

    def __init__(self, name: str, folder: Path, anisotropy: float = 8.0) -> None:
        self.name = name
        self.folder = folder
        self.anisotropy = anisotropy
        self.textures: dict[str, moderngl.Texture] = {}
        self.size = 0

    def load(self, ctx: moderngl.Context) -> bool:
        images: dict[str, Image.Image] = {}
        for layer in LAYERS:
            path = self.folder / f"{layer}.png"
            if not path.exists():
                log.warning("贴图 %s 缺少 %s.png，整套跳过", self.name, layer)
                return False
            images[layer] = Image.open(path).convert("RGBA")

        self.size = images["albedo"].width
        for layer, image in images.items():
            raw = image.tobytes()
            tex = ctx.texture(image.size, 4, raw)
            tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            tex.repeat_x = True
            tex.repeat_y = True
            tex.build_mipmaps()
            try:
                tex.anisotropy = self.anisotropy
            except Exception:       # 驱动不支持就算了，不影响画面主体
                pass
            self.textures[layer] = tex
        return True

    def bind(self, program: moderngl.Program, base_unit: int = 0) -> None:
        for i, layer in enumerate(LAYERS):
            tex = self.textures[layer]
            unit = base_unit + i
            tex.use(location=unit)
            uniform = f"u_tex_{layer}"
            if uniform in program:
                program[uniform] = unit

    def release(self) -> None:
        for tex in self.textures.values():
            tex.release()
        self.textures.clear()


def _neutral_texture(ctx: moderngl.Context, rgba: tuple[int, int, int, int]) -> moderngl.Texture:
    tex = ctx.texture((1, 1), 4, bytes(rgba))
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    return tex


class TextureLibrary:
    """按材质名缓存贴图集，没配贴图的材质拿一张中性图顶上。"""

    def __init__(self, bundle_dir: Path, anisotropy: float = 8.0) -> None:
        self.root = Path(bundle_dir) / "textures"
        self.anisotropy = anisotropy
        self._cache: dict[str, TextureSet] = {}
        self._neutral: moderngl.Texture | None = None
        self._flat_normal: moderngl.Texture | None = None
        self._mid: moderngl.Texture | None = None
        self._zero: moderngl.Texture | None = None
        self._ctx: moderngl.Context | None = None
        self.loaded = 0

    def prepare(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        # 中性图：白 albedo / 平法线 / 0.5 粗糙 / 0 高度 / 1 AO
        self._neutral = _neutral_texture(ctx, (255, 255, 255, 255))
        self._flat_normal = _neutral_texture(ctx, (128, 128, 255, 255))
        self._mid = _neutral_texture(ctx, (128, 128, 128, 255))
        self._zero = _neutral_texture(ctx, (0, 0, 0, 255))

    def get(self, name: str) -> TextureSet | None:
        if name in self._cache:
            return self._cache[name]
        folder = self.root / name
        if not folder.is_dir() or self._ctx is None:
            return None
        tex = TextureSet(name, folder, self.anisotropy)
        if not tex.load(self._ctx):
            self._cache[name] = None      # 记成空，别每次都去开文件
            return None
        self._cache[name] = tex
        self.loaded += 1
        log.info("贴图集 %s 已载入（%d²）", name, tex.size)
        return tex

    def bind_neutral(self, program: moderngl.Program, base_unit: int = 1) -> None:
        assert self._neutral and self._flat_normal and self._mid and self._zero
        chain = (self._neutral, self._flat_normal, self._mid, self._zero, self._neutral)
        for i, tex in enumerate(chain):
            tex.use(location=base_unit + i)
        for i, layer in enumerate(LAYERS):
            uniform = f"u_tex_{layer}"
            if uniform in program:
                program[uniform] = base_unit + i
