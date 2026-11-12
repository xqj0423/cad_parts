"""阶段7：简化轴承座（无轴承内圈/密封等细节）。

参数：底板 base_length × base_width × base_thickness（居中于原点，
z∈[0, T]）；凸台 boss_od（圆柱，轴沿 +Z，z∈[T, T+boss_height]）；
座孔 bore_d（水平，沿 X 轴，穿过凸台，孔轴线高度 z = T + boss_height/2）；
安装孔 mount_hole_d，4 个，位置 (±(L/2-inset), ±(W/2-inset))，竖直贯通底板。

校验（入口一次）：尺寸为正；凸台不超出底板投影；座孔直径 < 凸台外径且
孔半径 < 凸台高的一半（孔完整在凸台内）；安装孔在底板内且不碰凸台。
尺寸为用户输入示例，不声称符合任何国标。
"""

import math

from build123d import Align, Box, Cylinder, Pos, Rot

from .common import num, require


def build_bearing_housing(base_length, base_width, base_thickness, boss_od,
                          boss_height, bore_d, mount_hole_d, mount_inset):
    """构造简化轴承座。"""
    bl = num("底板长 base_length", base_length)
    bw = num("底板宽 base_width", base_width)
    bt = num("底板厚 base_thickness", base_thickness)
    boss_od = num("凸台外径 boss_od", boss_od)
    boss_h = num("凸台高 boss_height", boss_height)
    bore_d = num("座孔直径 bore_d", bore_d)
    dm = num("安装孔径 mount_hole_d", mount_hole_d)
    inset = num("安装孔边距 mount_inset", mount_inset)

    require(boss_od <= min(bl, bw),
            f"凸台外径 {boss_od} 不能超过底板短边 {min(bl, bw)}")
    require(bore_d < boss_od, f"座孔 {bore_d} 必须小于凸台外径 {boss_od}")
    require(bore_d / 2 < boss_h / 2,
            f"座孔半径 {bore_d / 2} 必须小于凸台高的一半 {boss_h / 2}（孔完整在凸台内）")
    require(inset > dm / 2, f"安装孔边距 {inset} 必须大于孔半径 {dm / 2}")
    cx, cy = bl / 2 - inset, bw / 2 - inset
    require(math.hypot(cx, cy) > boss_od / 2 + dm / 2,
            f"安装孔（距中心 {math.hypot(cx, cy):.2f}）与凸台"
            f"（外径半径 {boss_od / 2}）过近")

    # 底板 + 凸台
    part = Pos(0, 0, 0) * Box(bl, bw, bt,
                              align=(Align.CENTER, Align.CENTER, Align.MIN))
    part += Cylinder(boss_od / 2, boss_h,
                     align=(Align.CENTER, Align.CENTER, Align.MIN)).moved(
        Pos(0, 0, bt))
    # 座孔：沿 X 轴水平穿过凸台
    part -= Pos(0, 0, bt + boss_h / 2) * Rot(0, 90, 0) * Cylinder(
        bore_d / 2, bl, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    # 4 个安装孔，竖直贯通底板
    for sx in (-1, 1):
        for sy in (-1, 1):
            part -= Pos(sx * cx, sy * cy, -0.1) * Cylinder(
                dm / 2, bt + 0.2,
                align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def bore_intersect_volume(boss_od, bore_d):
    """座孔与凸台（视为无限长圆柱）相交部分的体积：
    两正交圆柱（半径 R=凸台、r=座孔，轴线相交）的斯坦纳体积。
    供测试手算核对。"""
    R = boss_od / 2
    r = bore_d / 2
    require(r <= R, "座孔半径必须不超过凸台半径")
    if r == R:
        return 16 * R**3 / 3
    # y = r sin(theta)，用辛普森法积分，避免原积分在端点的平方根奇异性。
    n = 1024
    h = math.pi / (2 * n)
    values = []
    for i in range(n + 1):
        theta = i * h
        values.append(math.sqrt(R**2 - (r * math.sin(theta))**2)
                      * r**2 * math.cos(theta)**2)
    return 8 * h / 3 * (values[0] + values[-1]
                         + 4 * sum(values[1:-1:2]) + 2 * sum(values[2:-1:2]))


def add_parser(sub):
    p = sub.add_parser("bearing", help="简化轴承座（底板+座孔+安装孔）",
                       description="生成简化轴承座并导出 STEP（可选 STL）。"
                                   "无轴承内圈、密封等细节。")
    p.add_argument("--base", nargs=3, type=float, required=True,
                   metavar=("长", "宽", "厚"), help="底板 尺寸 mm")
    p.add_argument("--boss", nargs=2, type=float, required=True,
                   metavar=("外径", "高"), help="凸台 外径×高 mm")
    p.add_argument("--bore", type=float, required=True, help="座孔直径 mm")
    p.add_argument("--mount-hole", nargs=2, type=float, required=True,
                   metavar=("孔径", "边距"),
                   help="安装孔 孔径与距底板边缘的边距 mm，共 4 个")
    p.add_argument("--step", default="bearing.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    bl, bw, bt = args.base
    boss_od, boss_h = args.boss
    dm, inset = args.mount_hole
    part = build_bearing_housing(bl, bw, bt, boss_od, boss_h, args.bore,
                                 dm, inset)
    export_part(part, args.step, args.stl)
    print(f"轴承座体积 {part.volume:.2f} mm^3 -> {args.step}")
