"""按指定机位离屏出图，调场景布局用。

    python tools/render_view.py --eye 0,420,330 --target 0,0,240 --fov 55 --out debug-top.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import moderngl  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PyQt6 import QtGui  # noqa: E402

from zg.config import Config  # noqa: E402
from zg.gfx.renderer import Renderer  # noqa: E402
from zg.log import get_logger  # noqa: E402
from zg.scene.camera import CameraState  # noqa: E402

log = get_logger("zg.view")


def _triple(text: str) -> tuple[float, float, float]:
    a, b, c = (float(v) for v in text.split(","))
    return (a, b, c)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eye", type=_triple, default=(0.0, 420.0, 330.0))
    parser.add_argument("--target", type=_triple, default=(0.0, 0.0, 240.0))
    parser.add_argument("--fov", type=float, default=55.0)
    parser.add_argument("--size", default="1200x800")
    parser.add_argument("--out", default="debug-view.png")
    parser.add_argument("--out-cloud", default="")
    parser.add_argument("--door-open", action="store_true")
    args = parser.parse_args()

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

    renderer = Renderer(ctx, (w, h), Config(ROOT / "ResourceBundle" / "PBR.json"),
                        ROOT / "ResourceBundle")
    if args.door_open:
        renderer.door_open = True
        renderer.door_angle = renderer.door_max
    state = CameraState(eye=args.eye, target=args.target, fov=args.fov, fade=1.0)
    renderer.render(0.0, target=fbo, state=state)

    if args.out_cloud:
        ct = renderer.sky.cloud_tex
        cw, ch = ct.size
        raw = ct.read()
        arr = np.frombuffer(raw, dtype=np.float16).reshape(ch, cw, 4)
        a = np.clip(arr[:, :, 3], 0, 1)
        rgb = np.clip(arr[:, :, :3], 0, 1)
        out_c = Path(args.out_cloud)
        if not out_c.is_absolute():
            out_c = ROOT / out_c
        Image.fromarray((np.dstack([rgb, a]) * 255).astype(np.uint8), "RGBA").save(out_c)
        log.info("云缓冲: %s", out_c)

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    raw = fbo.read(components=3)
    Image.frombytes("RGB", (w, h), raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(out)
    log.info("机位图: %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
