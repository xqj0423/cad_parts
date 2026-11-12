"""阶段3：轴套 / 衬套、垫圈。

两者几何相同（圆管），只是长度/厚度的量级不同：
- bushing：内径 id、外径 od、长度 length，轴向沿 +Z，从 z=0 起；
- washer：内径 id、外径 od、厚度 thickness。
校验（入口一次）：各尺寸为正数且 id < od。尺寸为用户输入示例，
不声称符合任何国标。
"""

from build123d import Align, Cylinder

from .common import num, require


def _tube(id_, od, height, what):
    """共用造型：外径 od、内孔 id_、高度 height 的圆管，z 从 0 到 height。"""
    id_ = num(f"{what}内径 id", id_)
    od = num(f"{what}外径 od", od)
    height = num(f"{what}高度", height)
    require(id_ < od, f"内径 {id_} 必须小于外径 {od}")
    part = Cylinder(od / 2, height,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    part -= Cylinder(id_ / 2, height,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    return part


def build_bushing(id_, od, length):
    """轴套/衬套：内径、外径、长度。"""
    return _tube(id_, od, num("长度 length", length), "衬套")


def build_washer(id_, od, thickness):
    """垫圈：内径、外径、厚度。"""
    return _tube(id_, od, num("厚度 thickness", thickness), "垫圈")


def _add_common_args(p, height_name, height_help, default_step):
    p.add_argument("--id", type=float, required=True, help="内径 mm")
    p.add_argument("--od", type=float, required=True, help="外径 mm")
    p.add_argument(height_name, type=float, required=True, help=height_help)
    p.add_argument("--step", default=default_step, help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")


def _run(part, args, label):
    from .common import export_part

    export_part(part, args.step, args.stl)
    print(f"{label}体积 {part.volume:.2f} mm^3 -> {args.step}")


def add_parser(sub):
    p = sub.add_parser("bushing", help="轴套/衬套（内外径、长度）",
                       description="生成轴套/衬套并导出 STEP（可选 STL）。")
    _add_common_args(p, "--length", "长度 mm", "bushing.step")
    p.set_defaults(func=run_bushing)

    p = sub.add_parser("washer", help="垫圈（内外径、厚度）",
                       description="生成垫圈并导出 STEP（可选 STL）。")
    _add_common_args(p, "--thickness", "厚度 mm", "washer.step")
    p.set_defaults(func=run_washer)


def run_bushing(args):
    _run(build_bushing(args.id, args.od, args.length), args, "衬套")


def run_washer(args):
    _run(build_washer(args.id, args.od, args.thickness), args, "垫圈")
