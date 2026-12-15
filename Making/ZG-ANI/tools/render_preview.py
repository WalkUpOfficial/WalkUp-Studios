"""离屏渲染一帧，存成 PNG。用来验证"显卡真的把这一帧算出来了"，也方便逐帧检查画面。

    python tools/render_preview.py --time 7.6 --out preview.png --size 1600x900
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

log = get_logger("zg.preview")


def parse_size(text: str) -> tuple[int, int]:
    w, h = text.lower().split("x")
    return int(w), int(h)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--time", type=float, default=7.6, help="画面时间点（秒）")
    parser.add_argument("--out", default="preview.png")
    parser.add_argument("--size", default="1600x900")
    args = parser.parse_args()

    width, height = parse_size(args.size)

    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)

    app = QtGui.QGuiApplication([])  # noqa: F841  离屏 surface 需要一个 QGuiApplication
    surface = QtGui.QOffscreenSurface()
    surface.setFormat(fmt)
    surface.create()
    if not surface.isValid():
        raise RuntimeError("离屏 surface 创建失败")

    qt_ctx = QtGui.QOpenGLContext()
    qt_ctx.setFormat(fmt)
    if not qt_ctx.create():
        raise RuntimeError("Qt OpenGL 上下文创建失败")
    if not qt_ctx.makeCurrent(surface):
        raise RuntimeError("makeCurrent 失败")

    ctx = moderngl.create_context(require=330)
    log.info("上下文已就绪: %s", ctx.info.get("GL_RENDERER", "?"))

    color = ctx.texture((width, height), 4)
    depth = ctx.depth_texture((width, height))
    fbo = ctx.framebuffer(color_attachments=[color], depth_attachment=depth)

    config = Config(ROOT / "ResourceBundle" / "PBR.json")
    renderer = Renderer(ctx, (width, height), config, ROOT / "ResourceBundle")
    renderer.render(args.time, target=fbo)

    raw = fbo.read(components=3)
    image = Image.frombytes("RGB", (width, height), raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    image.save(out_path)
    log.info("已输出 %s（%dx%d，t=%.2fs）", out_path, width, height, args.time)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
