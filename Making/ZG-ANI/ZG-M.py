"""ZG-ANI 入口。

    python ZG-M.py

双击也能跑（用 pythonw 关联的话不会弹控制台）。
所有渲染参数在 ResourceBundle/PBR.json，材质在 ResourceBundle/materials/default/materials.json。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zg.app.window import run  # noqa: E402
from zg.log import get_logger  # noqa: E402

log = get_logger("zg.main")


def main() -> int:
    log.info("ZG-ANI 启动，资源目录 %s", ROOT / "ResourceBundle")
    try:
        return run(ROOT)
    except Exception:
        log.exception("启动失败")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
