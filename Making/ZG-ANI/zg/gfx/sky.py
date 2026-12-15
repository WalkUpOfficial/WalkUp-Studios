"""程序化天空：大气散射 + 真体积云（半分辨率 raymarch）+ 太阳本体。

云不是在平地上贴一层噪声图，而是在 900–2200 m 的云层里沿视线真走一遍，
所以在广场上抬头看，云有厚度、有自遮挡、太阳在云背后时边缘会亮。
为了不把显卡烧了，云层跑在半分辨率缓冲里，再由天空着色器双线性放大合成。
"""

from __future__ import annotations

import os

import moderngl
import numpy as np

from ..log import get_logger
from .glsl import set_uniform
from .shader import build_program

log = get_logger(__name__)


class SkyRenderer:
    def __init__(self, ctx, size: tuple[int, int], cloud_scale: float = 0.5) -> None:
        self.ctx = ctx
        self.program = build_program(ctx, "sky.vert", "sky.frag")
        self.cloud_program = build_program(ctx, "cloud.vert", "cloud.frag")
        self.vao = ctx.vertex_array(self.program, [])
        self.cloud_vao = ctx.vertex_array(self.cloud_program, [])
        self.width, self.height = int(size[0]), int(size[1])
        self.cloud_scale = max(0.25, min(1.0, cloud_scale))
        self._cloud_size = (0, 0)
        self.cloud_tex = None
        self.cloud_fbo = None
        self._make_cloud_target()

    def _make_cloud_target(self) -> None:
        w = max(2, int(self.width * self.cloud_scale))
        h = max(2, int(self.height * self.cloud_scale))
        if (w, h) == self._cloud_size:
            return
        self.release()
        # fp16 是为了太阳直接打亮的云边能到 1 以上，后处理才有得发光
        tex = self.ctx.texture((w, h), 4, dtype="f2")
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        self.cloud_tex = tex
        self.cloud_fbo = self.ctx.framebuffer(color_attachments=[tex])
        self._cloud_size = (w, h)
        log.info("体积云缓冲 %dx%d（占屏 %.0f%%）", w, h, self.cloud_scale * 100)

    def resize(self, width: int, height: int) -> None:
        width, height = max(2, int(width)), max(2, int(height))
        if (width, height) == (self.width, self.height):
            return
        self.width, self.height = width, height
        self.cloud_tex = None          # 尺寸变了要重建，先别让 release 去碰旧对象
        self.cloud_fbo = None
        self._cloud_size = (0, 0)
        self._make_cloud_target()

    def _render_clouds(self, inv_view_proj, cam_pos, sun_dir, sun_color, cloud_color,
                       sky_cfg: dict, time: float) -> None:
        ctx = self.ctx
        prog = self.cloud_program
        set_uniform(prog, "u_inv_view_proj", inv_view_proj)
        set_uniform(prog, "u_cam_pos", tuple(float(v) for v in cam_pos))
        set_uniform(prog, "u_sun_dir", tuple(float(v) for v in sun_dir))
        set_uniform(prog, "u_sun_color", sun_color)
        set_uniform(prog, "u_cloud_color", cloud_color)
        set_uniform(prog, "u_cloud_bottom", float(sky_cfg.get("CloudBottom", 900.0)))
        set_uniform(prog, "u_cloud_top", float(sky_cfg.get("CloudTop", 2200.0)))
        set_uniform(prog, "u_cloud_coverage", float(sky_cfg.get("CloudCoverage", 0.42)))
        set_uniform(prog, "u_cloud_density", float(sky_cfg.get("CloudDensity", 1.0)))
        set_uniform(prog, "u_cloud_speed", float(sky_cfg.get("CloudSpeed", 0.010)))
        set_uniform(prog, "u_cloud_scale", float(sky_cfg.get("CloudPuffScale", 780.0)))
        set_uniform(prog, "u_cloud_steps", int(sky_cfg.get("CloudSteps", 20)))
        set_uniform(prog, "u_time", time)

        self.cloud_fbo.use()
        ctx.viewport = (0, 0, self._cloud_size[0], self._cloud_size[1])
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        self.cloud_vao.render(vertices=3)
        if os.environ.get("ZG_CLOUD_DEBUG"):
            raw = self.cloud_fbo.read(components=4, dtype="f2")
            arr = np.frombuffer(raw, dtype=np.float16)
            log.info("云缓冲样本 min=%s max=%s", float(arr.min()), float(arr.max()))

    def render(self, view_proj: np.ndarray, cam_pos: np.ndarray, sun_dir: np.ndarray,
               sun_color, zenith, horizon, cloud_color, sky_cfg: dict,
               exposure: float, tonemap: int, time: float, fade: float,
               target=None) -> None:
        ctx = self.ctx
        inv = np.linalg.inv(view_proj)
        coverage = float(sky_cfg.get("CloudCoverage", 0.42))
        if coverage > 0.01 and float(sky_cfg.get("CloudOpacity", 0.9)) > 0.01:
            self._render_clouds(inv, cam_pos, sun_dir, sun_color, cloud_color, sky_cfg, time)

        (target if target is not None else ctx.screen).use()
        ctx.viewport = (0, 0, self.width, self.height)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)

        prog = self.program
        set_uniform(prog, "u_inv_view_proj", inv)
        set_uniform(prog, "u_view_proj", view_proj)
        set_uniform(prog, "u_cam_pos", tuple(float(v) for v in cam_pos))
        set_uniform(prog, "u_sun_dir", tuple(float(v) for v in sun_dir))
        set_uniform(prog, "u_sun_color", sun_color)
        set_uniform(prog, "u_sky_zenith", zenith)
        set_uniform(prog, "u_sky_horizon", horizon)
        set_uniform(prog, "u_cloud_color", cloud_color)
        set_uniform(prog, "u_rayleigh", float(sky_cfg.get("RayleighStrength", 1.0)))
        set_uniform(prog, "u_mie", float(sky_cfg.get("MieStrength", 0.55)))
        set_uniform(prog, "u_cloud_opacity", float(sky_cfg.get("CloudOpacity", 0.9)))
        set_uniform(prog, "u_sky_opacity", float(sky_cfg.get("SkyOpacity", 1.0)))
        set_uniform(prog, "u_beam_intensity", float(sky_cfg.get("BeamIntensity", 0.5)))
        set_uniform(prog, "u_exposure", exposure)
        set_uniform(prog, "u_tonemap", tonemap)
        set_uniform(prog, "u_time", time)
        set_uniform(prog, "u_fade", fade)
        if self.cloud_tex is not None:
            self.cloud_tex.use(4)
            set_uniform(prog, "u_cloud_tex", 4)
        self.vao.render(vertices=3)

    def release(self) -> None:
        if self.cloud_fbo is not None:
            self.cloud_fbo.release()
            self.cloud_fbo = None
        if self.cloud_tex is not None:
            self.cloud_tex.release()
            self.cloud_tex = None
