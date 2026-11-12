"""阶段5：V 带轮（简化）。

参数：轮缘外径 rim_od、轮宽 width、轴孔 bore、槽数 grooves、
槽形尺寸（槽顶宽 groove_top_width、槽深 groove_depth、槽角
groove_angle，度）、槽距 pitch（相邻槽中心距）、可选轮毂
（hub_d 轮毂直径、hub_length 轮毂从轮缘端面伸出的长度）。

几何：轴向沿 +Z；轮缘 z∈[0, width]；轮毂 z∈[width, width+hub_length]；
轴孔全高贯通；V 槽沿径向开口，在轮缘外圆处宽 groove_top_width，
向内按槽角收窄，深 groove_depth；槽沿轮宽居中均布。

校验（入口一次）：尺寸为正、槽不切穿（槽底宽度 > 0）、
槽底半径 > 轴孔半径、槽组完整落在轮宽内、槽距 > 槽顶宽、
轮毂直径不超过轮缘外径且大于轴孔。槽数 1 起整数。
尺寸为用户输入示例，不声称符合任何国标。
"""

import math

from build123d import Align, Axis, Cylinder, Polyline, Pos, make_face, revolve

from .common import is_int, num, require


def build_vpulley(rim_od, width, bore, grooves, groove_top_width,
                  groove_depth, groove_angle=34.0, pitch=13.0,
                  hub_d=0.0, hub_length=0.0):
    """构造 V 带轮，返回 build123d 零件（z 从 0 起）。"""
    rim_od = num("轮缘外径 rim_od", rim_od)
    width = num("轮宽 width", width)
    bore = num("轴孔 bore", bore)
    grooves = is_int("槽数 grooves", grooves)
    require(grooves >= 1, f"槽数 {grooves} 至少为 1")
    bw = num("槽顶宽 groove_top_width", groove_top_width)
    gd = num("槽深 groove_depth", groove_depth)
    ga = num("槽角 groove_angle", groove_angle)
    require(0 < ga < 120, f"槽角 {ga}° 需在 (0, 120) 内")
    pitch = num("槽距 pitch", pitch)
    half_ang = math.radians(ga / 2)
    apex_w = bw - 2 * gd * math.tan(half_ang)

    r_in = rim_od / 2 - gd
    require(apex_w > 0,
            f"槽形退化：槽底宽度 {apex_w:.3f} 必须 > 0（槽太深或槽角太小）")
    require(r_in > bore / 2,
            f"槽底半径 {r_in:.3f} 必须大于轴孔半径 {bore / 2}")
    require(pitch > bw, f"槽距 {pitch} 必须大于槽顶宽 {bw}（槽不互相并拢）")
    span = (grooves - 1) * pitch + bw
    require(span <= width,
            f"槽组总宽 {span} 必须不超过轮宽 {width}")

    has_hub = hub_length not in (None, 0) or hub_d not in (None, 0)
    hub_r = None
    if has_hub:
        require(hub_d and hub_length,
                "轮毂需同时给出 hub_d 和 hub_length")
        hub_d = num("轮毂直径 hub_d", hub_d)
        hub_length = num("轮毂长 hub_length", hub_length)
        require(hub_d <= rim_od, f"轮毂直径 {hub_d} 不能超过轮缘外径 {rim_od}")
        require(hub_d > bore, f"轮毂直径 {hub_d} 必须大于轴孔 {bore}")
        hub_r = hub_d / 2

    total_h = width + (hub_length if has_hub else 0)
    part = Cylinder(rim_od / 2, width,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    if has_hub:
        part += Pos(0, 0, width) * Cylinder(
            hub_r, hub_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    part -= Cylinder(bore / 2, total_h,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))

    # V 槽环：梯形轮廓（径向 X、轴向 Z）绕 Z 轴旋转一圈
    for i in range(grooves):
        c = width / 2 + (i - (grooves - 1) / 2) * pitch
        poly = Polyline(
            (rim_od / 2, 0, c - bw / 2),
            (rim_od / 2, 0, c + bw / 2),
            (r_in, 0, c + apex_w / 2),
            (r_in, 0, c - apex_w / 2),
            close=True)
        part -= revolve(make_face(poly), Axis.Z, 360)
    return part


def groove_ring_volume(rim_od, groove_top_width, groove_depth,
                       groove_angle_deg):
    """单个 V 槽环体积（Pappus 定理），供测试手算核对。"""
    half_ang = math.radians(groove_angle_deg / 2)
    apex = groove_top_width - 2 * groove_depth * math.tan(half_ang)
    area = groove_depth * (groove_top_width + apex) / 2
    r_bar = (rim_od / 2
             - groove_depth * (groove_top_width + 2 * apex)
             / (3 * (groove_top_width + apex)))
    return 2 * math.pi * r_bar * area


def add_parser(sub):
    p = sub.add_parser("vpulley", help="V 带轮（槽数/槽形/轮缘/轮毂）",
                       description="生成简化 V 带轮并导出 STEP（可选 STL）。")
    p.add_argument("--rim-od", type=float, required=True, help="轮缘外径 mm")
    p.add_argument("--width", type=float, required=True, help="轮宽 mm")
    p.add_argument("--bore", type=float, required=True, help="轴孔直径 mm")
    p.add_argument("--grooves", type=int, required=True, help="槽数（>=1）")
    p.add_argument("--groove-top-width", type=float, required=True,
                   help="槽顶宽（外圆处开口宽）mm")
    p.add_argument("--groove-depth", type=float, required=True, help="槽深 mm")
    p.add_argument("--groove-angle", type=float, default=34.0,
                   help="槽角（度，默认 34）")
    p.add_argument("--pitch", type=float, required=True,
                   help="槽距（相邻槽中心距）mm")
    p.add_argument("--hub-d", type=float, default=0.0,
                   help="轮毂直径 mm（0 = 无轮毂）")
    p.add_argument("--hub-length", type=float, default=0.0,
                   help="轮毂伸出长度 mm（0 = 无轮毂）")
    p.add_argument("--step", default="vpulley.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    part = build_vpulley(args.rim_od, args.width, args.bore, args.grooves,
                         args.groove_top_width, args.groove_depth,
                         args.groove_angle, args.pitch,
                         args.hub_d, args.hub_length)
    export_part(part, args.step, args.stl)
    print(f"V带轮体积 {part.volume:.2f} mm^3 -> {args.step}")
