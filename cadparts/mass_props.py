"""阶段10：质量属性报告——给定密度，输出体积、质量、质心。

输入零件（build123d Shape 或 STEP 文件）与密度（g/cm^3，如钢 7.85），
输出体积（mm^3）、质量（g 与 kg）、质心（mm）。命令行读 STEP 文件，
可选 --json 输出 JSON 文件；打印与 JSON 内容一致。

校验（入口一次）：密度为有限正数。尺寸单位 mm，密度单位 g/cm^3，
质量 = 体积(mm^3) × 密度(g/cm^3) / 1000。
"""

import json

from build123d import CenterOf

from .common import num, require


def mass_report(part, density):
    """返回 dict：volume_mm3、density_g_cm3、mass_g、mass_kg、centroid_mm。"""
    density = num("密度 density", density)
    volume = part.volume
    require(volume > 0, f"零件体积必须为正（当前 {volume}），请检查几何")
    centroid = part.center(CenterOf.MASS)
    mass_g = volume * density / 1000.0
    return {
        "volume_mm3": volume,
        "density_g_cm3": density,
        "mass_g": mass_g,
        "mass_kg": mass_g / 1000.0,
        "centroid_mm": [centroid.X, centroid.Y, centroid.Z],
    }


def format_report(report):
    """把 mass_report 的 dict 格式成多行文本（与 JSON 字段一一对应）。"""
    c = report["centroid_mm"]
    return (f"体积   {report['volume_mm3']:.2f} mm^3\n"
            f"密度   {report['density_g_cm3']:.3f} g/cm^3\n"
            f"质量   {report['mass_g']:.3f} g（{report['mass_kg']:.6f} kg）\n"
            f"质心   ({c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f}) mm")


def add_parser(sub):
    p = sub.add_parser("mass", help="质量属性报告（体积/质量/质心）",
                       description="读 STEP 文件，按给定密度输出体积、质量、"
                                   "质心；打印结果并可选写 JSON。")
    p.add_argument("--step", required=True, help="输入 STEP 文件路径")
    p.add_argument("--density", type=float, required=True,
                   help="材料密度 g/cm^3（如钢 7.85）")
    p.add_argument("--json", default=None,
                   help="JSON 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from build123d import import_step

    part = import_step(args.step)
    report = mass_report(part, args.density)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        f_json = f" -> {args.json}"
    else:
        f_json = ""
    print(format_report(report) + f_json)
