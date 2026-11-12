"""阶段2：阶梯轴。

参数：segments 为 [(直径 d_i, 长度 l_i), ...]，沿 +X 依次排列，轴起点 x=0。
可选端部倒角 chamfer（45°，两端各一个）；可选一个键槽 keyway =
dict(width=宽, depth=深, length=长, seg=所在段序号，从 1 开始)，
键槽在所在段轴向上居中，从 +Z 顶面切入，深度从圆柱面量起。

校验（入口一次）：段非空、直径/长度为正；倒角 c < 首末段半径；
键槽所在段有效、0 < depth < 该段半径、width < 该段直径、
length <= 该段长度。尺寸为用户输入示例，不声称符合任何国标。
"""

import math

from build123d import Align, Axis, Box, Cylinder, Pos, Rot

from .common import is_int, num, require


def build_stepped_shaft(segments, chamfer=None, keyway=None):
    """构造阶梯轴。segments: [(d, l), ...]；chamfer: float 或 None；
    keyway: dict(width, depth, length, seg) 或 None。"""
    require(len(segments) >= 1, "至少需要一个轴段")
    segs = []
    for i, (d, l) in enumerate(segments, 1):
        require(isinstance(d, (int, float)) and isinstance(l, (int, float)),
                f"第 {i} 段的直径和长度必须是数字")
        segs.append((num(f"第 {i} 段直径", d), num(f"第 {i} 段长度", l)))

    radii = [d / 2 for d, _ in segs]
    starts = []
    x = 0.0
    for _, l in segs:
        starts.append(x)
        x += l
    total_len = x

    if chamfer is not None:
        c = num("倒角 chamfer", chamfer)
        end_r = min(radii[0], radii[-1])
        require(c < end_r, f"倒角 {c} 必须小于端部半径 {end_r}")
    if keyway is not None:
        w = num("键槽宽 width", keyway["width"])
        t = num("键槽深 depth", keyway["depth"])
        lk = num("键槽长 length", keyway["length"])
        seg_i = is_int("键槽所在段 seg", keyway["seg"])
        require(1 <= seg_i <= len(segs),
                f"键槽所在段 {seg_i} 超出范围 1..{len(segs)}")
        r = radii[seg_i - 1]
        seg_len = segs[seg_i - 1][1]
        require(t < r, f"键槽深 {t} 必须小于所在段半径 {r}")
        require(w < 2 * r, f"键槽宽 {w} 必须小于所在段直径 {2 * r}")
        require(lk <= seg_len, f"键槽长 {lk} 不能超过所在段长度 {seg_len}")

    part = None
    for (d, l), x0 in zip(segs, starts):
        seg = Pos(x0, 0, 0) * Rot(0, 90, 0) * Cylinder(
            d / 2, l, align=(Align.CENTER, Align.CENTER, Align.MIN))
        part = seg if part is None else part + seg

    # 可选端部倒角（两端，45°，等边倒角）
    if chamfer is not None:
        end_edges = (part.edges().filter_by_position(Axis.X, -1e-6, 1e-6)
                     + part.edges().filter_by_position(
                         Axis.X, total_len - 1e-6, total_len + 1e-6))
        require(len(end_edges) == 2, "端面倒角边定位失败")
        from build123d import chamfer
        part = chamfer(end_edges, length=c)

    # 可选键槽（单个，从 +Z 顶面切入）
    if keyway is not None:
        xc = starts[seg_i - 1] + seg_len / 2
        # 切槽盒：z 从 r-t 到 r+0.5（顶上多留 0.5 保证切穿曲面），轴向居中
        part -= Pos(xc, 0, r - t) * Box(
            lk, w, t + 0.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def keyway_removed_area(r, w, t):
    """键槽截面面积（YZ 截面）：仅当槽底平面 z=r-t 在全宽范围内都低于
    圆柱面时成立，即 w/2 <= sqrt(r^2-(r-t)^2)。供测试手算核对。"""
    f = lambda y: (y / 2) * math.sqrt(r * r - y * y) + (r * r / 2) * math.asin(y / r)
    return 2 * f(w / 2) - w * (r - t)


def add_parser(sub):
    p = sub.add_parser("shaft", help="阶梯轴（多段直径×长度，可选倒角/键槽）",
                       description="生成阶梯轴并导出 STEP（可选 STL）。"
                                   "轴沿 +X 方向，从 x=0 开始。")
    p.add_argument("--seg", nargs=2, type=float, action="append", required=True,
                   metavar=("直径", "长度"), help="轴段 直径×长度 mm，可多次给出")
    p.add_argument("--chamfer", type=float, default=None,
                   help="端部倒角边长 mm（45°，两端，可选）")
    p.add_argument("--keyway", nargs=4, action="append", default=None,
                   type=float,
                   metavar=("宽", "深", "长", "所在段"),
                   help="键槽参数：宽 深 长 所在段(从1起)，只支持一个键槽")
    p.add_argument("--step", default="shaft.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    keyway = None
    if args.keyway:
        require(len(args.keyway) == 1, "只支持一个键槽")
        w, t, lk, seg = args.keyway[0]
        keyway = dict(width=w, depth=t, length=lk, seg=seg)
    part = build_stepped_shaft([tuple(s) for s in args.seg],
                               chamfer=args.chamfer, keyway=keyway)
    export_part(part, args.step, args.stl)
    print(f"阶梯轴体积 {part.volume:.2f} mm^3 -> {args.step}")
