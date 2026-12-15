"""着色器加载器：支持 //#include 内联，编译失败时把行号和源码打出来。"""

from __future__ import annotations

import re
from pathlib import Path

from ..log import get_logger

log = get_logger(__name__)

SHADER_DIR = Path(__file__).resolve().parent / "shaders"
_INCLUDE_RE = re.compile(r'^\s*//#include\s+(\S+)\s*$', re.MULTILINE)


def _resolve_includes(source: str, depth: int = 0) -> str:
    if depth > 8:
        raise RuntimeError("include 嵌套太深，检查 shader 里的 //#include")

    def repl(match: re.Match) -> str:
        name = match.group(1)
        path = SHADER_DIR / name
        if not path.exists() and not path.suffix:
            path = SHADER_DIR / f"{name}.glsl"
        if not path.exists():
            raise RuntimeError(f"找不到 include 文件: {path}")
        return _resolve_includes(path.read_text(encoding="utf-8"), depth + 1)

    return _INCLUDE_RE.sub(repl, source)


def load_source(name: str) -> str:
    path = SHADER_DIR / name
    if not path.exists():
        raise RuntimeError(f"着色器不存在: {path}")
    return _resolve_includes(path.read_text(encoding="utf-8"))


def _fail(stage: str, name: str, exc: Exception, source: str) -> None:
    lines = source.splitlines()
    numbered = "\n".join(f"{i + 1:4d}| {line}" for i, line in enumerate(lines))
    log.error("着色器编译失败 [%s] %s\n%s\n%s", stage, name, exc, numbered)


def build_program(ctx, vert_name: str, frag_name: str | None):
    vert_src = load_source(vert_name)
    frag_src = load_source(frag_name) if frag_name else None
    try:
        program = ctx.program(vertex_shader=vert_src, fragment_shader=frag_src)
    except Exception as exc:  # moderngl.Error
        _fail("vertex", vert_name, exc, vert_src)
        if frag_src:
            _fail("fragment", frag_name or "", exc, frag_src)
        raise
    log.info("着色器就绪: %s%s", vert_name, f" + {frag_name}" if frag_name else "（仅深度）")
    return program
