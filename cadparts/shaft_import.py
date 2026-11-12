"""阶段13：读取 shaft_calc 示例输出，生成对应阶梯轴（只读，不改 shaft_calc）。

shaft_calc 的示例输出（examples/results.md）按 `## 实例N：` 分节，每个实例
描述一根**单截面**（等截面）轴。本模块把每个同时给出直径与长度的实例
取为一根轴段（按出现顺序拼接成阶梯轴）：

- 直径：节内第一个 `d = 数字 mm`（含 `等截面简支轴（d=30 mm…）` 等）；
- 长度：节内第一个 `l = 数字 mm` 或 `L = 数字 mm`（含 `跨距 L=400 mm`、
  `轴段长 l=500 mm`）；只有直径没有长度的节（如按强度反求最小直径）
  无法定段，跳过。

校验（入口一次）：解析出的轴段数 >= 1。直径/长度正数由
build_stepped_shaft 复核。输出为演示示例，不声称符合任何国标。
"""

import re

from .common import require
from .stepped_shaft import build_stepped_shaft

_D_RE = re.compile(r"(?<![A-Za-z_])d\s*=\s*(\d+(?:\.\d+)?)\s*mm")
_L_RE = re.compile(r"(?<![A-Za-z_\[])[lL]\s*=\s*(\d+(?:\.\d+)?)\s*mm")
_SECTION_RE = re.compile(r"(?m)^## ")


def parse_shaft_calc_segments(text):
    """解析 shaft_calc 输出文本，返回 [(直径, 长度), ...]（按出现顺序）。

    以 `## 实例` 分节；节内同时找到 d 与 l/L 才算一段。"""
    segments = []
    for chunk in _SECTION_RE.split(text)[1:]:
        d = _D_RE.search(chunk)
        l = _L_RE.search(chunk)
        if d and l:
            segments.append((float(d.group(1)), float(l.group(1))))
    require(segments, "输出文本中没有可用的轴段（每个实例需同时给出 "
                      "d=…mm 与 l=/L=…mm）")
    return segments


def build_shaft_from_shaft_calc(text):
    """按解析出的轴段构造阶梯轴（沿 +X，从 x=0 起）。"""
    segments = parse_shaft_calc_segments(text)
    return build_stepped_shaft(segments), segments


def add_parser(sub):
    p = sub.add_parser("from-shaft-calc",
                       help="读 shaft_calc 示例输出生成阶梯轴（只读衔接）",
                       description="解析 shaft_calc 的输出文本（如 "
                                   "shaft_calc/examples/results.md），把每个"
                                   "给出直径和长度的实例取为一根轴段，"
                                   "生成对应阶梯轴并导出 STEP。")
    p.add_argument("--report", required=True,
                   help="shaft_calc 输出文本路径（如 results.md）")
    p.add_argument("--step", default="shaft_from_calc.step",
                   help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    text = open(args.report, encoding="utf-8").read()
    part, segments = build_shaft_from_shaft_calc(text)
    export_part(part, args.step, args.stl)
    seg_text = " + ".join(f"Φ{d:g}×{l:g}" for d, l in segments)
    print(f"从 shaft_calc 输出解析出 {len(segments)} 段：{seg_text}")
    print(f"阶梯轴体积 {part.volume:.2f} mm^3 -> {args.step}")
