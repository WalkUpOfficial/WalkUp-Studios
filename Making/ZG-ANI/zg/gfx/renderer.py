"""总渲染器：阴影 → 天空 → 逐材质 PBR 主渲染。窗口和离屏预览共用这一套。"""

from __future__ import annotations

import math
from pathlib import Path

import moderngl
import numpy as np

from ..config import Config
from ..log import get_logger
from ..model.assembly import build_tiananmen
from ..model.site import build_site
from ..model.primitives import merge_into
from ..model.terrain import build_ground, build_far_mountains
from ..model.dims import DIMS
from ..scene.camera import Camera
from ..scene.motion import OpeningShot
from . import mathutil
from .colors import parse_color
from .glsl import set_uniform
from .material import MaterialTable
from .mesh import GpuMesh
from .shader import build_program
from .shadow import ShadowMap
from .sky import SkyRenderer
from .texture_set import TextureLibrary

log = get_logger(__name__)

SCENE_CENTER = (0.0, 12.0, 90.0)   # 阴影锥要罩住河道、桥和一排排树
SCENE_RADIUS = 300.0
TEX_UNIT_BASE = 1                  # 0 号单元被阴影图占了


def _mix(a, b, k: float):
    return tuple(a[i] * (1.0 - k) + b[i] * k for i in range(3))


class Renderer:
    def __init__(self, ctx, size: tuple[int, int], config: Config, bundle_dir: Path,
                 progress=None) -> None:
        self.ctx = ctx
        self.width, self.height = size
        self.config = config
        self.bundle_dir = Path(bundle_dir)

        def report(text: str, value: float, hint: str = "") -> None:
            log.info("[加载 %3d%%] %s", int(value * 100), text)
            if progress is not None:
                progress(text, value, hint)

        # —— 硬件渲染管线 ——
        report("编译着色器", 0.12, "pbr / sky / depth")
        self.pbr_program = build_program(ctx, "pbr.vert", "pbr.frag")
        report("建立天空与阴影管线", 0.24, "2048² 深度图")
        self.sky = SkyRenderer(ctx, (self.width, self.height), float(config.get("Sky.CloudScale", 0.5)))
        self.shadow = ShadowMap(ctx, int(config.get("PBR.ShadowMapSize", 2048)))

        # —— 几何 ——
        report("装配天安门几何", 0.36, "须弥座 · 券门 · 斗拱 · 重檐")
        parts = build_tiananmen(DIMS)
        report("生成远景地形", 0.46, "72 × 72 网格")
        parts = merge_into(parts, build_ground())
        report("堆起地平线上的远山", 0.50, "3.2 / 6.4 / 10 km 三层山脊")
        report("铺设广场、金水河与五座桥", 0.52, "河岸栏杆 · 汉白玉拱桥")
        parts = merge_into(parts, build_site())
        parts = merge_into(parts, build_far_mountains())
        report("上传网格到显卡", 0.62, f"{len(parts)} 个材质批次")
        self.meshes: list[tuple[str, GpuMesh]] = []
        self.door_meshes: dict[str, GpuMesh] = {}
        for name, data in parts.items():
            mesh = GpuMesh(ctx, data, name, self.pbr_program, self.shadow.program)
            if name == "door_left":
                self.door_meshes["left"] = mesh
            elif name == "door_right":
                self.door_meshes["right"] = mesh
            else:
                self.meshes.append((name, mesh))
        total_tris = sum(m.index_count // 3 for _, m in self.meshes)
        log.info("场景共 %d 个材质批次，%d 个三角面", len(self.meshes), total_tris)

        # —— 主门开合状态：angle 0 = 关，max = 全开 ——
        self.door_open = False
        self.door_angle = 0.0
        self.door_max = math.radians(100.0)
        self.door_speed = 2.4
        self._door_half_w = DIMS["arches"][0]["width"] / 2.0
        self._door_y0 = DIMS["terrace_height"]
        self._door_z = DIMS["podium_depth"] / 2.0

        report("加载材质包", 0.78, str(config.get("Materials", "materials/default")))
        self.materials = MaterialTable(self.bundle_dir, str(config.get("Materials", "materials/default")))

        # —— PBR 贴图（1024² 五张一套，三平面投影 + 视差 + 法线扰动） ——
        report("载入 PBR 贴图集", 0.84, "albedo / normal / roughness / height / ao")
        self.textures = TextureLibrary(self.bundle_dir, float(config.get("PBR.Texture.Anisotropy", 8.0)))
        self.textures.prepare(ctx)
        self.tex_params = {
            "enabled": float(config.get("PBR.Texture.Enabled", 1.0)),
            "normal": float(config.get("PBR.Texture.NormalStrength", 1.35)),
            "rough": float(config.get("PBR.Texture.RoughnessBlend", 0.85)),
            "albedo": float(config.get("PBR.Texture.AlbedoBlend", 0.92)),
            "parallax": float(config.get("PBR.Texture.Parallax", 1.0)),
            "depth": float(config.get("PBR.Texture.ParallaxScale", 1.0)),
            "ao": float(config.get("PBR.Texture.AOStrength", 0.9)),
        }
        log.info("PBR 贴图开关 %.0f，法线强度 %.2f，视差 %.0f（倍率 %.2f）",
                 self.tex_params["enabled"], self.tex_params["normal"],
                 self.tex_params["parallax"], self.tex_params["depth"])

        # —— 光照与色调 ——
        elevation = float(config.get("Sky.SunElevation", 16.0))
        azimuth = float(config.get("Sky.SunAzimuth", 148.0))
        self.sun_dir = mathutil.sun_direction(elevation, azimuth)
        warmth = max(0.0, min(1.0, 1.0 - elevation / 30.0))
        self.sun_color = _mix((1.0, 0.97, 0.92), (1.0, 0.58, 0.28), warmth * 0.9)

        zenith = parse_color(config.get("SkyBackGroundColor", "lightblue"), (0.41, 0.68, 0.79))
        self.zenith = _mix(zenith, (0.055, 0.16, 0.44), 0.38)
        self.horizon = _mix(self.zenith, (1.0, 0.97, 0.90), 0.42)
        self.cloud_color = parse_color(config.get("SkyCloudColor", "white"), (1.0, 1.0, 1.0))

        self.exposure = float(config.get("PBR.Exposure", 1.05))
        self.env_intensity = float(config.get("PBR.EnvIntensity", 1.0))
        self.tonemap = 1 if str(config.get("PBR.ToneMap", "ACES")).upper() == "ACES" else 0
        self.shadow_softness = float(config.get("PBR.ShadowSoftness", 1.4))
        self.spec_occlusion = 1.0 if config.get("PBR.SpecularOcclusion", True) else 0.0
        self.sky_cfg = dict(config.section("Sky"))
        _coverage = float(config.get("Sky.CloudCoverage", 0.42))
        self.sky_cfg["CloudOpacity"] = 0.0 if _coverage <= 0.0 else (
            min(1.0, float(config.get("SkyCouldOpacity", 0.9))) if not config.get("DebugCloudAlpha") else -1.0)
        self.sky_cfg["SkyOpacity"] = float(config.get("SkyBackGroundOpacity", 1.0))
        log.info("云配置 %s | debug=%s", {k: v for k, v in self.sky_cfg.items() if k.startswith("Cloud")}, config.get("DebugCloudAlpha"))

        self.camera = Camera()
        self.motion = OpeningShot(float(config.get("Motion.Duration", 7.5)),
                                  float(config.get("Motion.FadeIn", 1.2)))
        self.ground_color = self.materials.get("ground").albedo
        report("准备光照与开场镜头", 0.88, "阳光 · ACES · 推进运镜")
        self._log_summary()

    def _log_summary(self) -> None:
        log.info("太阳方向 (%.2f, %.2f, %.2f)，曝光 %.2f，色调映射 %s",
                 *self.sun_dir, self.exposure, "ACES" if self.tonemap else "Reinhard")
        log.info("GL: %s | %s", self.ctx.info.get("GL_VERSION", "?"), self.ctx.info.get("GL_RENDERER", "?"))

    def resize(self, width: int, height: int) -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self.sky.resize(self.width, self.height)

    def _draw_meshes(self) -> None:
        program = self.pbr_program
        view_proj = self.camera.view_projection(self.width / max(self.height, 1))
        set_uniform(program, "u_view_proj", view_proj)
        set_uniform(program, "u_model", np.eye(4))
        p = self.tex_params
        for name, mesh in self.meshes:
            material = self.materials.get(name)
            self._bind_material(program, material, p)
            mesh.draw(depth_pass=False)

        # 主门双扇门板：独立 model 矩阵，绕铰链旋转
        for side, mesh in self.door_meshes.items():
            material = self.materials.get("door_left" if side == "left" else "door_right")
            self._bind_material(program, material, p)
            set_uniform(program, "u_model", self._door_model(-1 if side == "left" else 1))
            mesh.draw(depth_pass=False)

    def _bind_material(self, program, material, p: dict) -> None:
        set_uniform(program, "u_albedo", material.albedo)
        set_uniform(program, "u_metallic", material.metallic)
        set_uniform(program, "u_roughness", material.roughness)
        set_uniform(program, "u_emissive", material.emissive)
        set_uniform(program, "u_detail", material.detail)
        set_uniform(program, "u_pattern", material.pattern)
        tex = self.textures.get(material.tex) if material.tex else None
        if tex is not None and p["enabled"] > 0.5:
            tex.bind(program, TEX_UNIT_BASE)
            set_uniform(program, "u_has_tex", 1.0)
            set_uniform(program, "u_tex_scale", material.tex_scale)
            set_uniform(program, "u_tex_depth", material.tex_depth * p["depth"])
            set_uniform(program, "u_tex_normal_strength", p["normal"])
            set_uniform(program, "u_tex_rough_blend", p["rough"])
            set_uniform(program, "u_tex_albedo_blend", p["albedo"])
            set_uniform(program, "u_tex_parallax", p["parallax"])
            set_uniform(program, "u_tex_ao_strength", p["ao"])
        else:
            self.textures.bind_neutral(program, TEX_UNIT_BASE)
            set_uniform(program, "u_has_tex", 0.0)
        set_uniform(program, "u_leaf_clip", 1.0 if material.leaf_clip else 0.0)

    def _door_model(self, side: int) -> np.ndarray:
        hinge = np.array([side * self._door_half_w, self._door_y0, self._door_z], dtype=np.float64)
        theta = side * self.door_angle
        c, s = math.cos(theta), math.sin(theta)
        R = np.eye(4)
        R[0, 0] = c
        R[0, 2] = s
        R[2, 0] = -s
        R[2, 2] = c
        T = np.eye(4)
        T[:3, 3] = hinge
        Ti = np.eye(4)
        Ti[:3, 3] = -hinge
        return T @ R @ Ti

    def update_door(self, dt: float) -> None:
        target = self.door_max if self.door_open else 0.0
        if self.door_angle < target:
            self.door_angle = min(target, self.door_angle + self.door_speed * dt)
        else:
            self.door_angle = max(target, self.door_angle - self.door_speed * dt)

    def toggle_door(self) -> bool:
        self.door_open = not self.door_open
        return self.door_open

    def render(self, time_seconds: float, target=None, viewport: tuple[int, int] | None = None,
               state=None) -> None:
        """state 传了就用调用方的相机（走路模式），没传就播开场镜头。"""
        ctx = self.ctx
        if viewport:
            self.resize(*viewport)
        target = target if target is not None else ctx.screen
        target.use()
        ctx.viewport = (0, 0, self.width, self.height)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE)   # 屋面、屋顶内侧要双面可见，法线在 shader 里翻
        ctx.disable(moderngl.BLEND)
        ctx.clear(0.02, 0.03, 0.05)

        if state is None:
            state = self.motion.sample(time_seconds)
        self.camera.state = state
        aspect = self.width / max(self.height, 1)

        # 1) 阴影
        light_vp = self.shadow.light_matrix(self.sun_dir, SCENE_CENTER, SCENE_RADIUS)
        self.shadow.render(ctx, [m for _, m in self.meshes], light_vp)
        # 门板单独投影（随铰链旋转）
        for side, mesh in self.door_meshes.items():
            set_uniform(self.shadow.program, "u_model",
                        self._door_model(-1 if side == "left" else 1))
            mesh.draw(depth_pass=True)

        # 2) 天空（不写深度）
        target.use()
        ctx.viewport = (0, 0, self.width, self.height)
        ctx.disable(moderngl.DEPTH_TEST)
        self.sky.render(
            self.camera.view_projection(aspect),
            self.camera.position,
            self.sun_dir,
            self.sun_color,
            self.zenith,
            self.horizon,
            self.cloud_color,
            self.sky_cfg,
            self.exposure,
            self.tonemap,
            time_seconds,
            state.fade,
            target,
        )

        # 3) 主体
        ctx.enable(moderngl.DEPTH_TEST)
        program = self.pbr_program
        set_uniform(program, "u_cam_pos", tuple(float(v) for v in self.camera.position))
        set_uniform(program, "u_sun_dir", tuple(float(v) for v in self.sun_dir))
        set_uniform(program, "u_sun_color", self.sun_color)
        set_uniform(program, "u_sky_zenith", self.zenith)
        set_uniform(program, "u_sky_horizon", self.horizon)
        set_uniform(program, "u_ground_color", self.ground_color)
        set_uniform(program, "u_light_vp", light_vp)
        set_uniform(program, "u_shadow_enabled", 1.0)
        set_uniform(program, "u_shadow_softness", self.shadow_softness)
        set_uniform(program, "u_shadow_texel", (1.0 / self.shadow.size, 1.0 / self.shadow.size))
        set_uniform(program, "u_env_intensity", self.env_intensity)
        set_uniform(program, "u_exposure", self.exposure)
        set_uniform(program, "u_tonemap", self.tonemap)
        set_uniform(program, "u_spec_occlusion", self.spec_occlusion)
        set_uniform(program, "u_fade", state.fade)
        set_uniform(program, "u_time", time_seconds)
        self.shadow.depth_texture.use(0)
        set_uniform(program, "u_shadow_map", 0)
        self._draw_meshes()

    def release(self) -> None:
        for _, mesh in self.meshes:
            mesh.release()
