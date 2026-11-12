"""各零件模块共用的小工具：参数校验、STEP/STL 导出。

只放被多个零件反复用到的东西；一次性的逻辑留在各自模块里。
"""

import math


def require(cond, msg):
    """条件不成立时抛 ValueError（CLI 统一捕获后报参数错误）。"""
    if not cond:
        raise ValueError(msg)


def num(name, value):
    """校验 value 是有限正数，原样返回。"""
    require(isinstance(value, (int, float)) and not isinstance(value, bool),
            f"{name} 必须是数字（当前 {value!r}）")
    require(math.isfinite(value), f"{name} 不能是无穷或 NaN")
    require(value > 0, f"{name} 必须大于 0（当前 {value}）")
    return value


def is_int(name, value):
    """校验 value 是正整数。"""
    num(name, value)
    require(value == int(value), f"{name} 必须是整数（当前 {value}）")
    return int(value)


def export_part(part, step_path, stl_path=None):
    """导出 STEP（必选）和 STL（可选）。"""
    from build123d import export_step, export_stl

    export_step(part, step_path)
    if stl_path:
        export_stl(part, stl_path)
