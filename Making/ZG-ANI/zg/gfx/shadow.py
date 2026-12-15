"""平行光阴影贴图：一张深度纹理 + 正交光锥，够覆盖整座城楼。"""

from __future__ import annotations

import moderngl
import numpy as np

from ..log import get_logger
from . import mathutil
from .glsl import set_uniform
from .shader import build_program

log = get_logger(__name__)


class ShadowMap:
    def __init__(self, ctx, size: int = 2048) -> None:
        size = int(max(512, min(size, 4096)))
        self.size = size
        self.depth_texture = ctx.depth_texture((size, size))
        self.depth_texture.compare_func = ""   # 关掉硬件比较，shader 里自己比
        self.depth_texture.repeat_x = False
        self.depth_texture.repeat_y = False
        self.fbo = ctx.framebuffer(depth_attachment=self.depth_texture)
        self.program = build_program(ctx, "depth.vert", "depth.frag")
        log.info("阴影贴图 %dx%d", size, size)

    def light_matrix(self, sun_dir: np.ndarray, center: tuple[float, float, float],
                     radius: float) -> np.ndarray:
        sun_dir = np.asarray(sun_dir, dtype=np.float64)
        eye = np.asarray(center, dtype=np.float64) + sun_dir * (radius * 2.5 + 60.0)
        view = mathutil.look_at(eye, center)
        depth = radius * 4.0 + 200.0
        proj = mathutil.ortho(-radius, radius, -radius, radius, 1.0, depth)
        return proj @ view

    def render(self, ctx, meshes, light_vp: np.ndarray) -> None:
        self.fbo.use()
        ctx.viewport = (0, 0, self.size, self.size)
        ctx.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        set_uniform(self.program, "u_light_vp", light_vp)
        set_uniform(self.program, "u_model", np.eye(4))
        for mesh in meshes:
            mesh.draw(depth_pass=True)
