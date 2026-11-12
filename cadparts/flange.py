"""阶段1：平法兰盘。

参数：外径 od、内孔 bore、厚度 thickness、螺栓孔分布圆直径 bolt_circle
（BCD）、孔数 hole_count、孔径 hole_d。孔沿分布圆均布，全部轴向通孔。

校验（入口一次）：
- 各尺寸为正数；bore < od；孔数为正整数；
- 孔不越界：孔完整落在法兰体内（既不碰内孔，也不超出外径）；
- 孔不重叠：相邻孔中心弦距必须大于孔径。
尺寸为用户输入的示例值，不声称符合任何国标。
"""

import math

from build123d import Align, Cylinder, Pos

from .common import is_int, num, require


def build_flange(od, bore, thickness, bolt_circle, hole_count, hole_d):
    """构造法兰盘，返回 build123d 零件（z 从 0 到 thickness）。"""
    od = num("外径 od", od)
    bore = num("内孔 bore", bore)
    thickness = num("厚度 thickness", thickness)
    bolt_circle = num("螺栓孔分布圆直径 bolt_circle", bolt_circle)
    hole_count = is_int("孔数 hole_count", hole_count)
    hole_d = num("孔径 hole_d", hole_d)

    require(bore < od, f"内孔 {bore} 必须小于外径 {od}")

    od_r, bore_r = od / 2, bore / 2
    bcr = bolt_circle / 2
    hr = hole_d / 2

    # 孔不越界（与内孔、外径相切也算越界，避免退化边）
    require(bcr - hr > bore_r,
            f"螺栓孔侵入内孔：分布圆半径 {bcr} - 孔半径 {hr} = {bcr - hr} "
            f"必须大于内孔半径 {bore_r}")
    require(bcr + hr < od_r,
            f"螺栓孔超出外径：分布圆半径 {bcr} + 孔半径 {hr} = {bcr + hr} "
            f"必须小于外径半径 {od_r}")

    # 孔不重叠（孔数 1 时无相邻孔，跳过）
    if hole_count > 1:
        chord = bolt_circle * math.sin(math.pi / hole_count)
        require(chord > hole_d,
                f"螺栓孔重叠：相邻孔中心距（弦长）{chord:.3f} 必须大于孔径 {hole_d}")

    part = Cylinder(od_r, thickness,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    part -= Cylinder(bore_r, thickness,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    for i in range(hole_count):
        ang = 2 * math.pi * i / hole_count
        part -= Pos(bcr * math.cos(ang), bcr * math.sin(ang), 0) * Cylinder(
            hr, thickness, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def add_parser(sub):
    p = sub.add_parser("flange", help="平法兰盘（外径/内孔/厚度/螺栓孔）",
                       description="生成平法兰盘并导出 STEP（可选 STL）。")
    p.add_argument("--od", type=float, required=True, help="外径 mm")
    p.add_argument("--bore", type=float, required=True, help="内孔直径 mm")
    p.add_argument("--thickness", type=float, required=True, help="厚度 mm")
    p.add_argument("--bolt-circle", type=float, required=True,
                   help="螺栓孔分布圆直径 BCD mm")
    p.add_argument("--hole-count", type=int, required=True, help="螺栓孔数量")
    p.add_argument("--hole-d", type=float, required=True, help="螺栓孔直径 mm")
    p.add_argument("--step", default="flange.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    part = build_flange(args.od, args.bore, args.thickness, args.bolt_circle,
                        args.hole_count, args.hole_d)
    export_part(part, args.step, args.stl)
    print(f"法兰盘体积 {part.volume:.2f} mm^3 -> {args.step}")
