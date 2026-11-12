"""阶段8：简化六角头螺栓和螺母。

简化模型：不建螺纹（光杆/光孔代替），头部/螺母为正六棱柱，无头部倒角、
无垫圈面、无倒角端。参数沿用行业惯用记号：
- bolt：d 公称直径（光杆直径）、s 对边宽度、k 头部高度、L 杆长。
  头部 z∈[0, k]（正六棱柱，对边距 s），杆 z∈[k, k+L]，轴沿 +Z。
- nut：d 螺纹公称直径（简化为通孔直径）、s 对边宽度、m 螺母厚度。
  正六棱柱 z∈[0, m]，中心通孔 d，轴沿 +Z。

校验（入口一次）：各尺寸为正；d < s（杆/孔必须容于六角轮廓内）。
尺寸为用户输入示例，不声称符合任何国标。
"""

import math

from build123d import Align, Cylinder, Pos, RegularPolygon, extrude

from .common import num, require


def _hex_prism(across_flats, height):
    """对边距 across_flats、高 height 的正六棱柱，z 从 0 起。"""
    return extrude(RegularPolygon(across_flats / 2, 6, major_radius=False),
                   amount=height)


def _check(d, s):
    require(d < s, f"公称直径 {d} 必须小于对边宽度 {s}（简化模型要求）")


def hex_area(across_flats):
    """对边距 s 的正六边形面积 (sqrt(3)/2)s^2，供测试手算核对。"""
    return math.sqrt(3) / 2 * across_flats ** 2


def build_hex_bolt(d, s, k, L):
    """构造简化六角头螺栓，轴沿 +Z，头部在下（z∈[0,k]），杆在上。"""
    d = num("公称直径 d", d)
    s = num("对边宽度 s", s)
    k = num("头部高度 k", k)
    L = num("杆长 L", L)
    _check(d, s)

    part = _hex_prism(s, k)
    part += Pos(0, 0, k) * Cylinder(
        d / 2, L, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def build_hex_nut(d, s, m):
    """构造简化六角螺母，轴沿 +Z，z∈[0,m]，中心通孔 d。"""
    d = num("公称直径 d", d)
    s = num("对边宽度 s", s)
    m = num("螺母厚度 m", m)
    _check(d, s)

    part = _hex_prism(s, m)
    part -= Cylinder(d / 2, m,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def add_parser(sub):
    p = sub.add_parser("bolt", help="简化六角头螺栓（无螺纹）",
                       description="生成简化六角头螺栓并导出 STEP（可选 STL）。"
                                   "简化模型：不建螺纹，头部为正六棱柱，无倒角。")
    p.add_argument("--d", type=float, required=True, help="公称直径（杆径）mm")
    p.add_argument("--s", type=float, required=True, help="头部对边宽度 mm")
    p.add_argument("--k", type=float, required=True, help="头部高度 mm")
    p.add_argument("--L", type=float, required=True, help="杆长 mm")
    p.add_argument("--step", default="bolt.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run_bolt)

    p = sub.add_parser("nut", help="简化六角螺母（无螺纹）",
                       description="生成简化六角螺母并导出 STEP（可选 STL）。"
                                   "简化模型：不建螺纹，通孔代替螺纹孔。")
    p.add_argument("--d", type=float, required=True, help="公称直径（孔径）mm")
    p.add_argument("--s", type=float, required=True, help="对边宽度 mm")
    p.add_argument("--m", type=float, required=True, help="螺母厚度 mm")
    p.add_argument("--step", default="nut.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run_nut)


def run_bolt(args):
    from .common import export_part

    part = build_hex_bolt(args.d, args.s, args.k, args.L)
    export_part(part, args.step, args.stl)
    print(f"螺栓体积 {part.volume:.2f} mm^3 -> {args.step}")


def run_nut(args):
    from .common import export_part

    part = build_hex_nut(args.d, args.s, args.m)
    export_part(part, args.step, args.stl)
    print(f"螺母体积 {part.volume:.2f} mm^3 -> {args.step}")
