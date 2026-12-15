from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

Vec3 = tuple[float, float, float]


def merge_into(target: dict[str, MeshData], extra: dict[str, MeshData]) -> dict[str, MeshData]:
    """把 extra 按材质并进 target。

    天安门、地面、广场用的是同一套材质名（marble / red_wall / roof_tile …），
    直接用 dict.update() 会互相覆盖，只剩最后一份几何，城池会凭空少掉一半。
    """
    for name, data in extra.items():
        if not data.triangle_count:
            continue
        prev = target.get(name)
        if prev is None or not prev.triangle_count:
            target[name] = data
            continue
        base = prev.vertex_count
        target[name] = MeshData(
            positions=np.concatenate([prev.positions, data.positions]),
            normals=np.concatenate([prev.normals, data.normals]),
            uvs=np.concatenate([prev.uvs, data.uvs]),
            indices=np.concatenate([prev.indices, data.indices + base]),
        )
    return target


@dataclass
class MeshData:
    positions: np.ndarray
    normals: np.ndarray
    uvs: np.ndarray
    indices: np.ndarray

    @property
    def vertex_count(self) -> int:
        return int(self.positions.shape[0])

    @property
    def triangle_count(self) -> int:
        return int(self.indices.shape[0] // 3)


def _norm(v: Vec3) -> Vec3:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / length, v[1] / length, v[2] / length)


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


@dataclass
class MeshBuilder:
    """累积三角面，最后 merge 成一份 MeshData。

    单位是米，UV 直接按世界尺寸铺（1 UV = 1 米 × tile 缩放），
    这样同一份材质在不同尺寸的构件上纹理密度一致。
    """

    positions: list[float] = field(default_factory=list)
    normals: list[float] = field(default_factory=list)
    uvs: list[float] = field(default_factory=list)
    indices: list[int] = field(default_factory=list)
    uv_scale: float = 0.5

    def _push(self, pos: Vec3, nrm: Vec3, uv: tuple[float, float]) -> int:
        index = len(self.positions) // 3
        self.positions.extend(pos)
        self.normals.extend(nrm)
        self.uvs.extend(uv)
        return index

    def add_quad(self, p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, nrm: Vec3 | None = None,
                 uv0=(0.0, 0.0), uv1=(1.0, 0.0), uv2=(1.0, 1.0), uv3=(0.0, 1.0)) -> None:
        if nrm is None:
            nrm = _norm(_cross(_sub(p1, p0), _sub(p3, p0)))
        i0 = self._push(p0, nrm, uv0)
        i1 = self._push(p1, nrm, uv1)
        i2 = self._push(p2, nrm, uv2)
        i3 = self._push(p3, nrm, uv3)
        self.indices.extend([i0, i1, i2, i0, i2, i3])

    def add_triangle(self, p0: Vec3, p1: Vec3, p2: Vec3, nrm: Vec3 | None = None) -> None:
        if nrm is None:
            nrm = _norm(_cross(_sub(p1, p0), _sub(p2, p0)))
        i0 = self._push(p0, nrm, (0.0, 0.0))
        i1 = self._push(p1, nrm, (1.0, 0.0))
        i2 = self._push(p2, nrm, (0.5, 1.0))
        self.indices.extend([i0, i1, i2])

    def add_box(self, center: Vec3, size: Vec3, skip_bottom: bool = True) -> None:
        cx, cy, cz = center
        sx, sy, sz = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
        x0, x1 = cx - sx, cx + sx
        y0, y1 = cy - sy, cy + sy
        z0, z1 = cz - sz, cz + sz
        s = self.uv_scale

        self.add_quad((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0),
                      nrm=(0.0, 1.0, 0.0), uv0=(0, 0), uv1=(size[0] * s, 0),
                      uv2=(size[0] * s, size[2] * s), uv3=(0, size[2] * s))
        if not skip_bottom:
            self.add_quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
                          nrm=(0.0, -1.0, 0.0))
        self.add_quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
                      nrm=(0.0, 0.0, 1.0), uv0=(0, 0), uv1=(size[0] * s, 0),
                      uv2=(size[0] * s, size[1] * s), uv3=(0, size[1] * s))
        self.add_quad((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0),
                      nrm=(0.0, 0.0, -1.0), uv0=(0, 0), uv1=(size[0] * s, 0),
                      uv2=(size[0] * s, size[1] * s), uv3=(0, size[1] * s))
        self.add_quad((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1),
                      nrm=(1.0, 0.0, 0.0), uv0=(0, 0), uv1=(size[2] * s, 0),
                      uv2=(size[2] * s, size[1] * s), uv3=(0, size[1] * s))
        self.add_quad((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0),
                      nrm=(-1.0, 0.0, 0.0), uv0=(0, 0), uv1=(size[2] * s, 0),
                      uv2=(size[2] * s, size[1] * s), uv3=(0, size[1] * s))

    def add_cylinder(self, center: Vec3, radius: float, height: float, segments: int = 16,
                     top: bool = True) -> None:
        cx, cy, cz = center
        y0, y1 = cy - height / 2.0, cy + height / 2.0
        for i in range(segments):
            a0 = 2.0 * math.pi * i / segments
            a1 = 2.0 * math.pi * (i + 1) / segments
            p0 = (cx + radius * math.cos(a0), y0, cz + radius * math.sin(a0))
            p1 = (cx + radius * math.cos(a1), y0, cz + radius * math.sin(a1))
            p2 = (cx + radius * math.cos(a1), y1, cz + radius * math.sin(a1))
            p3 = (cx + radius * math.cos(a0), y1, cz + radius * math.sin(a0))
            nrm = _norm((math.cos((a0 + a1) / 2.0), 0.0, math.sin((a0 + a1) / 2.0)))
            self.add_quad(p0, p1, p2, p3, nrm=nrm)
        if top:
            for i in range(segments):
                a0 = 2.0 * math.pi * i / segments
                a1 = 2.0 * math.pi * (i + 1) / segments
                self.add_triangle((cx, y1, cz), (cx + radius * math.cos(a0), y1, cz + radius * math.sin(a0)),
                                  (cx + radius * math.cos(a1), y1, cz + radius * math.sin(a1)),
                                  nrm=(0.0, 1.0, 0.0))

    def add_half_disc(self, center: Vec3, radius: float, normal_axis: str = "z",
                      segments: int = 24, facing: float = 1.0) -> None:
        """半圆面，用于拱门上半部。"""
        cx, cy, cz = center
        for i in range(segments):
            a0 = math.pi * i / segments
            a1 = math.pi * (i + 1) / segments
            x0 = cx + radius * math.cos(a0) * facing
            x1 = cx + radius * math.cos(a1) * facing
            y0 = cy + radius * math.sin(a0)
            y1 = cy + radius * math.sin(a1)
            if normal_axis == "z":
                self.add_triangle((cx, cy, cz), (x0, y0, cz), (x1, y1, cz), nrm=(0.0, 0.0, facing))
            else:
                self.add_triangle((cx, cy, cz), (cz, y0, x0), (cz, y1, x1), nrm=(facing, 0.0, 0.0))

    def add_grid_surface(self, corners: list[list[Vec3]], flip: bool = False) -> None:
        """把 (u × v) 的控制点网格铺成四边形面片，用于曲面屋顶。"""
        rows = len(corners)
        cols = len(corners[0])
        for r in range(rows - 1):
            for c in range(cols - 1):
                p0 = corners[r][c]
                p1 = corners[r][c + 1]
                p2 = corners[r + 1][c + 1]
                p3 = corners[r + 1][c]
                if flip:
                    self.add_quad(p0, p3, p2, p1)
                else:
                    self.add_quad(p0, p1, p2, p3)

    def add_segment(self, p0: Vec3, p1: Vec3, half_width: float, half_height: float) -> None:
        """沿 p0→p1 拉一根方料，屋脊、戗脊都靠它。"""
        axis = _norm(_sub(p1, p0))
        ref = (0.0, 1.0, 0.0) if abs(axis[1]) < 0.95 else (1.0, 0.0, 0.0)
        side = _norm(_cross(axis, ref))
        up = _norm(_cross(side, axis))
        corners = []
        for pa, sa, ua in ((p0, -1, -1), (p0, 1, -1), (p0, 1, 1), (p0, -1, 1),
                           (p1, -1, -1), (p1, 1, -1), (p1, 1, 1), (p1, -1, 1)):
            corners.append(tuple(
                pa[i] + side[i] * half_width * sa + up[i] * half_height * ua for i in range(3)
            ))
        faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        for a, b, c, d in faces:
            self.add_quad(corners[a], corners[b], corners[c], corners[d])

    def add_ellipsoid(self, center: Vec3, radii: Vec3, segments: int = 10, rings: int = 6) -> None:
        """低面数椭球：树冠、灯罩、云块这类东西用它就够了。

        环不从极点开始（phi 取半格偏移），避免出现退化三角形和零法线。
        """
        cx, cy, cz = center
        rx, ry, rz = radii

        def point(r: int, s: int) -> Vec3:
            phi = math.pi * (r + 0.5) / rings
            a = 2.0 * math.pi * s / segments
            return (cx + rx * math.sin(phi) * math.cos(a),
                    cy + ry * math.cos(phi),
                    cz + rz * math.sin(phi) * math.sin(a))

        for r in range(rings - 1):
            for s in range(segments):
                s2 = (s + 1) % segments
                self.add_quad(point(r, s), point(r, s2), point(r + 1, s2), point(r + 1, s))

    def build(self) -> MeshData:
        return MeshData(
            positions=np.asarray(self.positions, dtype=np.float32).reshape(-1, 3),
            normals=np.asarray(self.normals, dtype=np.float32).reshape(-1, 3),
            uvs=np.asarray(self.uvs, dtype=np.float32).reshape(-1, 2),
            indices=np.asarray(self.indices, dtype=np.uint32),
        )
