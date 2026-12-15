"""把 MeshData 传到显卡并建 VAO。顶点布局：pos(3) nrm(3) uv(2)，共 8 个 float。

moderngl 的 VAO 和 program 绑定，所以阴影/主渲染各建一个 VAO，VBO 和 IBO 共用一份。
属性 location 在 GLSL 里写死成 0/1/2，两套程序的映射才一致。
"""

from __future__ import annotations

import numpy as np

from ..log import get_logger
from ..model.primitives import MeshData

log = get_logger(__name__)


class GpuMesh:
    def __init__(self, ctx, data: MeshData, name: str, pbr_program, depth_program) -> None:
        count = data.vertex_count
        interleaved = np.zeros((count, 8), dtype="f4")
        interleaved[:, 0:3] = data.positions
        interleaved[:, 3:6] = data.normals
        interleaved[:, 6:8] = data.uvs

        self.name = name
        self.vertex_count = count
        self.index_count = int(data.indices.size)
        self.vbo = ctx.buffer(interleaved.tobytes())
        self.ibo = ctx.buffer(data.indices.astype("u4").tobytes())
        layout = [(self.vbo, "3f 3f 2f", "in_position", "in_normal", "in_uv")]
        self.vao = ctx.vertex_array(pbr_program, layout, self.ibo)
        # 深度 pass 只要位置：单独一份紧凑缓冲，省得属性个数对不上
        self.vbo_depth = ctx.buffer(np.ascontiguousarray(data.positions).tobytes())
        self.vao_depth = ctx.vertex_array(
            depth_program, [(self.vbo_depth, "3f", "in_position")], self.ibo
        )
        log.info("上传网格 %-14s 顶点 %6d 三角面 %6d", name, self.vertex_count, data.triangle_count)

    def draw(self, depth_pass: bool = False) -> None:
        (self.vao_depth if depth_pass else self.vao).render()

    def release(self) -> None:
        for res in (self.vao, self.vao_depth, self.vbo, self.vbo_depth, self.ibo):
            try:
                res.release()
            except Exception:
                pass
