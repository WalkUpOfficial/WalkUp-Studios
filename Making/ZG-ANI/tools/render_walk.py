"""验证行走系统：先算一段物理（不碰 GL），再用玩家相机离屏出一帧。

    python tools/render_walk.py --seconds 3 --out preview_walk.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import moderngl  # noqa: E402
from PIL import Image  # noqa: E402
from PyQt6 import QtGui  # noqa: E402

from zg.config import Config  # noqa: E402
from zg.gfx.renderer import Renderer  # noqa: E402
from zg.log import get_logger  # noqa: E402
from zg.scene.player import PlayerController, TICK_DT  # noqa: E402

log = get_logger("zg.walk")


def simulate(seconds: float, start_z: float = 150.0, pitch: float = -0.02) -> PlayerController:
    player = PlayerController(position=(0.0, 0.0, start_z), yaw=3.14159, pitch=pitch)
    keys = {"forward": True}
    t = 0.0
    while t < seconds:
        player.update(keys, t)
        t += TICK_DT
    log.info("走了 %.1fs 后脚底位置: (%.2f, %.2f, %.2f)，在地面=%s",
             seconds, *player.position, player.on_ground)
    return player


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--out", default="preview_walk.png")
    parser.add_argument("--size", default="1280x720")
    parser.add_argument("--start-z", type=float, default=150.0)
    parser.add_argument("--pitch", type=float, default=-0.02)
    args = parser.parse_args()

    player = simulate(args.seconds, args.start_z, args.pitch)

    w, h = (int(v) for v in args.size.lower().split("x"))
    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)

    app = QtGui.QGuiApplication([])  # noqa: F841
    surface = QtGui.QOffscreenSurface()
    surface.setFormat(fmt)
    surface.create()
    qt_ctx = QtGui.QOpenGLContext()
    qt_ctx.setFormat(fmt)
    qt_ctx.create()
    qt_ctx.makeCurrent(surface)

    ctx = moderngl.create_context(require=330)
    color = ctx.texture((w, h), 4)
    depth = ctx.depth_texture((w, h))
    fbo = ctx.framebuffer(color_attachments=[color], depth_attachment=depth)

    config = Config(ROOT / "ResourceBundle" / "PBR.json")
    renderer = Renderer(ctx, (w, h), config, ROOT / "ResourceBundle")
    renderer.render(0.0, target=fbo, state=player.camera_state())

    raw = fbo.read(components=3)
    image = Image.frombytes("RGB", (w, h), raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    image.save(out)
    log.info("第一人称成片: %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
