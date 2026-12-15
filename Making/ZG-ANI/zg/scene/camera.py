from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..gfx import mathutil


@dataclass
class CameraState:
    eye: tuple[float, float, float]
    target: tuple[float, float, float]
    fov: float = 48.0
    fade: float = 1.0


@dataclass
class Camera:
    state: CameraState = field(default_factory=lambda: CameraState((0.0, 30.0, 180.0), (0.0, 24.0, 0.0)))
    near: float = 0.5
    far: float = 8000.0
    up: tuple[float, float, float] = (0.0, 1.0, 0.0)

    def view(self) -> np.ndarray:
        return mathutil.look_at(self.state.eye, self.state.target, self.up)

    def projection(self, aspect: float) -> np.ndarray:
        return mathutil.perspective(self.state.fov, aspect, self.near, self.far)

    def view_projection(self, aspect: float) -> np.ndarray:
        return self.projection(aspect) @ self.view()

    @property
    def position(self) -> np.ndarray:
        return np.asarray(self.state.eye, dtype=np.float64)
