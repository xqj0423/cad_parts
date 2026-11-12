"""阶段9：装配示例——轴承座 + 轴套 + 阶梯轴 + 直齿圆柱齿轮。

全部零件沿 X 轴同轴布置，轴线高度 z = 25（轴承座座孔轴线）：

- 轴承座：阶段7 示例尺寸（底板 100×60×10，凸台 Φ40×30，座孔 Φ20，
  安装孔 Φ9 边距 10），原点在底板中心下方；
- 轴套：Φ19.8/Φ16.2×30，装入座孔，轴向居中（x∈[-15, 15]）；
- 轴：Φ16×160，x∈[-40, 120]，穿过轴套并外伸；
- 齿轮：m=2、z=30（齿顶圆 Φ64）、宽 20、孔 Φ16.2，装在轴外伸端
  x∈[60, 80]，与底板投影（x≤50）错开。

各配合留 0.1~0.2 mm 间隙，位置不干涉（测试用布尔求交核对）。
尺寸为演示用示例值，不声称符合任何国标。
"""

from build123d import Compound, Pos, Rot

from .bearing_housing import build_bearing_housing
from .bushing import build_bushing
from .common import require
from .gear import build_gear
from .stepped_shaft import build_stepped_shaft

# 装配尺寸常量（mm）。改这些值时须保持下面的配合校验成立。
HOUSING = dict(base_length=100, base_width=60, base_thickness=10,
               boss_od=40, boss_height=30, bore_d=20,
               mount_hole_d=9, mount_inset=10)
BUSHING = dict(id_=16.2, od=19.8, length=30)
SHAFT = dict(segments=[(16.0, 160.0)])
GEAR = dict(module=2.0, teeth=30, width=20.0, bore=16.2)
AXIS_Z = 25.0          # 座孔轴线高度 = 底板厚 10 + 凸台高 30/2
BUSHING_X = -15.0      # 轴套起点（长 30，居中于座孔）
SHAFT_X = -40.0        # 轴起点
GEAR_X = 60.0          # 齿轮端面起点（宽 20）


def build_assembly():
    """构造装配体，返回 (Compound, 各零件定位后的 dict)。"""
    housing = build_bearing_housing(**HOUSING)
    bushing = build_bushing(**BUSHING)
    shaft = build_stepped_shaft(**SHAFT)
    gear = build_gear(**GEAR)

    # 配合校验（装配参数入口一次）：间隙配合、位置错开
    d_shaft = SHAFT["segments"][0][0]
    require(BUSHING["od"] < HOUSING["bore_d"],
            f"轴套外径 {BUSHING['od']} 必须小于座孔 {HOUSING['bore_d']}")
    require(d_shaft < BUSHING["id_"],
            f"轴径 {d_shaft} 必须小于轴套内径 {BUSHING['id_']}")
    require(d_shaft < GEAR["bore"],
            f"轴径 {d_shaft} 必须小于齿轮孔径 {GEAR['bore']}")
    require(GEAR_X > HOUSING["base_length"] / 2,
            "齿轮必须完全在底板投影之外")

    located = {
        "轴承座": housing,
        "轴套": Pos(BUSHING_X, 0, AXIS_Z) * Rot(0, 90, 0) * bushing,
        "轴": Pos(SHAFT_X, 0, AXIS_Z) * shaft,
        "齿轮": Pos(GEAR_X, 0, AXIS_Z) * Rot(0, 90, 0) * gear,
    }
    compound = Compound(children=list(located.values()))
    return compound, located


def add_parser(sub):
    p = sub.add_parser("assembly", help="装配示例（轴承座+轴套+轴+齿轮）",
                       description="生成阶段9 装配示例并导出装配 STEP。"
                                   "尺寸固定为模块内的演示示例值。")
    p.add_argument("--step", default="assembly.step", help="STEP 输出路径")
    p.add_argument("--stl", default=None, help="STL 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    compound, located = build_assembly()
    export_part(compound, args.step, args.stl)
    print(f"装配体含 {len(located)} 个零件 -> {args.step}")
    for name, part in located.items():
        print(f"  {name}: 体积 {part.volume:.2f} mm^3")
