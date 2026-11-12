"""阶段6：L 形支架 / 安装板。

参数：底板长 length（X 向）、宽 width（Y 向）、板厚 thickness（两块板同厚）、
可选立板高 height（默认 = length）、可选底板孔阵列 holes =
dict(nx, ny, hole_d, sx, sy)（沿长/宽居中均布，竖直贯通底板）、
可选内角圆角 fillet（两板相交内角处的圆角半径）。

几何：底板 x∈[0,length], z∈[0,thickness]；立板 x∈[0,thickness],
z∈[0,height]；整体由二维 L 形轮廓沿 Y 拉伸 width 得到。

校验（入口一次）：尺寸为正；孔阵列间距 > 孔径（孔不重叠）、孔完整落在
底板可用区内（避开立板正下方与边缘）；圆角 0 < R < min(height, length) - thickness。
尺寸为用户输入示例，不声称符合任何国标。
"""

from build123d import Align, Cylinder, Polyline, Pos, extrude, fillet, make_face

from .common import is_int, num, require


def build_l_bracket(length, width, thickness, height=None, holes=None,
                    fillet_r=None):
    """构造 L 形支架。holes: dict(nx, ny, hole_d, sx, sy) 或 None；
    fillet_r: 内角圆角半径或 None。"""
    length = num("底板长 length", length)
    width = num("宽 width", width)
    thickness = num("板厚 thickness", thickness)
    if height is None:
        height = length
    height = num("立板高 height", height)
    require(thickness < min(length, height),
            f"板厚 {thickness} 必须小于底板长与立板高")

    if fillet_r is not None:
        r = num("内角圆角 fillet", fillet_r)
        require(r < min(height, length) - thickness,
                f"圆角 {r} 必须小于 min(height,length)-thickness = "
                f"{min(height, length) - thickness}")
    if holes is not None:
        nx = is_int("孔列数 nx", holes["nx"])
        ny = is_int("孔行数 ny", holes["ny"])
        require(nx >= 1 and ny >= 1, "孔阵列 nx、ny 至少为 1")
        hd = num("孔径 hole_d", holes["hole_d"])
        sx = holes["sx"]
        sy = holes["sy"]
        require(isinstance(sx, (int, float)) and sx >= 0, "列间距 sx 必须为非负数")
        require(isinstance(sy, (int, float)) and sy >= 0, "行间距 sy 必须为非负数")
        if nx > 1:
            require(sx > hd, f"列间距 {sx} 必须大于孔径 {hd}（孔不重叠）")
        if ny > 1:
            require(sy > hd, f"行间距 {sy} 必须大于孔径 {hd}（孔不重叠）")
        xs = [length / 2 + (i - (nx - 1) / 2) * sx for i in range(nx)]
        ys = [width / 2 + (j - (ny - 1) / 2) * sy for j in range(ny)]
        for x_i in xs:
            require(x_i - hd / 2 > thickness,
                    f"孔心 x={x_i:.2f} 距立板过近（孔边 {x_i - hd / 2:.2f} "
                    f"须大于板厚 {thickness}）")
            require(x_i + hd / 2 < length,
                    f"孔心 x={x_i:.2f} 超出底板长 {length}")
        for y_j in ys:
            require(y_j - hd / 2 > 0, f"孔心 y={y_j:.2f} 超出底板宽 {width}")
            require(y_j + hd / 2 < width,
                    f"孔心 y={y_j:.2f} 超出底板宽 {width}")

    # L 形轮廓（XZ 平面）沿 +Y 拉伸
    profile = [(0, 0, 0), (length, 0, 0), (length, 0, thickness),
               (thickness, 0, thickness), (thickness, 0, height),
               (0, 0, height)]
    face = make_face(Polyline(*profile, close=True))
    part = extrude(face, amount=width, dir=(0, 1, 0))

    # 内角圆角（加材料，填充内角）
    if fillet_r is not None:
        corner = []
        for e in part.edges():
            bb = e.bounding_box()
            if (abs(bb.min.X - thickness) < 1e-6
                    and abs(bb.max.X - thickness) < 1e-6
                    and abs(bb.min.Z - thickness) < 1e-6
                    and abs(bb.max.Z - thickness) < 1e-6):
                corner.append(e)
        require(len(corner) == 1, "内角边定位失败")
        part = fillet(corner, radius=r)

    # 底板孔阵列（竖直贯通底板）
    if holes is not None:
        for x_i in xs:
            for y_j in ys:
                part -= Pos(x_i, y_j, -0.1) * Cylinder(
                    hd / 2, thickness + 0.2,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def add_parser(sub):
    p = sub.add_parser("lbracket", help="L 形支架/安装板（孔阵列、内角圆角）",
                       description="生成 L 形支架并导出 STEP（可选 STL）。")
    p.add_argument("--length", type=float, required=True, help="底板长 mm")
    p.add_argument("--width", type=float, required=True, help="宽 mm")
    p.add_argument("--thickness", type=float, required=True, help="板厚 mm")
    p.add_argument("--height", type=float, default=None,
                   help="立板高 mm（默认与底板长相等）")
    p.add_argument("--holes", nargs=5, default=None, type=float,
                   metavar=("列数", "行数", "孔径", "列距", "行距"),
                   help="底板孔阵列参数（可选）")
    p.add_argument("--fillet", type=float, default=None,
                   help="内角圆角半径 mm（可选）")
    p.add_argument("--step", default="lbracket.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    holes = None
    if args.holes:
        nx, ny, hd, sx, sy = args.holes
        holes = dict(nx=nx, ny=ny, hole_d=hd, sx=sx, sy=sy)
    part = build_l_bracket(args.length, args.width, args.thickness,
                           height=args.height, holes=holes,
                           fillet_r=args.fillet)
    export_part(part, args.step, args.stl)
    print(f"L形支架体积 {part.volume:.2f} mm^3 -> {args.step}")
