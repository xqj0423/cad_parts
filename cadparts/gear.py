"""阶段4：直齿圆柱齿轮（简化渐开线齿廓）。

参数：模数 module、齿数 teeth、齿宽 width、内孔 bore、压力角
pressure_angle（度，默认 20°）。齿廓按标准渐开线公式自行生成：

- 分度圆直径   d  = m * z
- 基圆直径     db = d * cos(alpha)
- 齿顶圆直径   da = d + 2m（齿顶高 ha = m）
- 齿根圆直径   df = d - 2.5m（齿根高 hf = 1.25m）
- 任意半径 r（>= db）处的半齿角 theta(r) = pi/(2z) + inv(alpha) - inv(arccos(db/r))，
  其中 inv(x) = tan(x) - x；db 以下到齿根之间用径向直线简化。

齿廓用折线逼近（无齿根过渡圆角、无侧隙修形），属于简化模型。
校验（入口一次）：模数/齿宽/内孔为正、齿数为 >=6 的整数、
内孔直径 < 齿根圆直径、齿顶与齿槽不退化。
"""

import math

from build123d import Align, Cylinder, Polyline, extrude, make_face

from .common import is_int, num, require


def gear_dims(module, teeth, pressure_angle_deg):
    """返回分度圆/基圆/齿顶圆/齿根圆直径，供 CLI 打印与测试核对。"""
    d = module * teeth
    db = d * math.cos(math.radians(pressure_angle_deg))
    da = d + 2 * module
    df = d - 2.5 * module
    return d, db, da, df


def _polar(r, ang):
    return (r * math.cos(ang), r * math.sin(ang), 0.0)


def involute_profile_points(module, teeth, pressure_angle_deg,
                            n_flank=10, n_tip=6, n_root=6):
    """生成整圈齿廓折线点（一个齿放在 0 角度方向，逆时针）。"""
    inv = lambda a: math.tan(a) - a
    alpha = math.radians(pressure_angle_deg)
    d, db, da, df = gear_dims(module, teeth, pressure_angle_deg)
    rp, rb_, ra, rf = d / 2, db / 2, da / 2, df / 2
    theta_db = math.pi / (2 * teeth) + inv(alpha)

    def theta(r):
        """半径 r 处的半齿角（弧度）。r <= db 时为径向段角度。"""
        if r <= rb_ + 1e-12:
            return theta_db
        return math.pi / (2 * teeth) + inv(alpha) - inv(math.acos(rb_ / r))

    pts = []
    r_start = max(rf, rb_)
    theta_root = theta(rf)
    gap = 2 * math.pi / teeth - 2 * theta_root
    for i in range(teeth):
        phi = 2 * math.pi * i / teeth
        if rf < rb_:
            pts.append(_polar(rf, phi - theta_db))  # 齿根到基圆的径向段起点
        for k in range(n_flank + 1):                # 左侧齿面（上行）
            r = r_start + (ra - r_start) * k / n_flank
            pts.append(_polar(r, phi - theta(r)))
        for k in range(1, n_tip):                   # 齿顶圆弧（不含端点）
            pts.append(_polar(ra, phi - theta(ra) + 2 * theta(ra) * k / n_tip))
        for k in range(n_flank, -1, -1):            # 右侧齿面（下行）
            r = r_start + (ra - r_start) * k / n_flank
            pts.append(_polar(r, phi + theta(r)))
        if rf < rb_:
            pts.append(_polar(rf, phi + theta_db))  # 径向段终点
        for k in range(1, n_root + 1):              # 齿根圆弧（不含端点）
            pts.append(_polar(rf, phi + theta_root + gap * k / (n_root + 1)))
    return pts


def build_gear(module, teeth, width, bore, pressure_angle=20.0):
    """构造齿轮，轴沿 +Z，z 从 0 到 width，齿 0 位于 +X 方向。"""
    module = num("模数 module", module)
    teeth = is_int("齿数 teeth", teeth)
    require(teeth >= 6, f"齿数 {teeth} 至少为 6（简化齿廓限制）")
    width = num("齿宽 width", width)
    bore = num("内孔 bore", bore)
    pressure_angle = num("压力角 pressure_angle", pressure_angle)
    require(pressure_angle < 45,
            f"压力角 {pressure_angle}° 过大（需小于 45°）")

    d, db, da, df = gear_dims(module, teeth, pressure_angle)
    require(bore < df, f"内孔 {bore} 必须小于齿根圆直径 {df:.3f}")

    # 齿形不退化：齿顶仍有宽度、齿槽仍存在
    inv = lambda a: math.tan(a) - a
    alpha = math.radians(pressure_angle)
    rb_, ra, rf = db / 2, da / 2, df / 2
    require(rf < ra, "齿根圆必须小于齿顶圆")
    theta_da = (math.pi / (2 * teeth) + inv(alpha)
                - inv(math.acos(min(1.0, rb_ / ra))))
    theta_root = (math.pi / (2 * teeth) + inv(alpha)
                  - inv(math.acos(min(1.0, rb_ / max(rf, rb_)))))
    require(theta_da > 0,
            "齿顶退化：该模数/齿数/压力角组合下齿顶宽度为 0")
    require(2 * math.pi / teeth - 2 * theta_root > 0,
            "齿槽退化：该模数/齿数/压力角组合下齿槽宽度为 0")

    pts = involute_profile_points(module, teeth, pressure_angle)
    face = make_face(Polyline(*pts, close=True))
    gear = extrude(face, amount=width)
    gear -= Cylinder(bore / 2, width,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    return gear


def add_parser(sub):
    p = sub.add_parser("gear", help="直齿圆柱齿轮（简化渐开线齿廓）",
                       description="生成直齿圆柱齿轮并导出 STEP（可选 STL）。"
                                   "齿廓为自算渐开线折线逼近的简化模型。")
    p.add_argument("--module", type=float, required=True, help="模数 mm")
    p.add_argument("--teeth", type=int, required=True, help="齿数（>=6）")
    p.add_argument("--width", type=float, required=True, help="齿宽 mm")
    p.add_argument("--bore", type=float, required=True, help="内孔直径 mm")
    p.add_argument("--pressure-angle", type=float, default=20.0,
                   help="压力角（度，默认 20）")
    p.add_argument("--step", default="gear.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    part = build_gear(args.module, args.teeth, args.width, args.bore,
                      args.pressure_angle)
    export_part(part, args.step, args.stl)
    d, db, da, df = gear_dims(args.module, args.teeth, args.pressure_angle)
    print(f"齿轮体积 {part.volume:.2f} mm^3；分度圆 d={d:.2f}，"
          f"齿顶圆 da={da:.2f}，齿根圆 df={df:.2f} -> {args.step}")
