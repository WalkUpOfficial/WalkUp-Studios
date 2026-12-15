"""uniform 赋值的安全包装：被编译器优化掉的 uniform 不会报错。"""

from __future__ import annotations

import numpy as np

from .mathutil import to_gl_bytes


def set_uniform(program, name: str, value) -> None:
    try:
        member = program[name]
    except KeyError:
        return
    if isinstance(value, np.ndarray) and value.shape == (4, 4):
        member.write(to_gl_bytes(value))
    elif isinstance(value, (tuple, list)) and len(value) == 3:
        member.value = (float(value[0]), float(value[1]), float(value[2]))
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        member.value = (float(value[0]), float(value[1]))
    else:
        member.value = value
