"""阶段11：二维投影出图——把零件（或装配 STEP）投影为主视图 + 俯视图。

投影用 build123d 的 project_to_viewport（无遮挡判断，只区分可见边 /
隐藏边两组线），不要求尺寸标注。输出：
- SVG：主视图（从前方 -Y 看，view y = 零件 z）、俯视图（从 +Z 俯瞰，
  view y = 零件 y），各写一个文件，隐藏线用更细的线宽；
- DXF（可选）：两个视图放入 front / top 两个图层，俯视图整体上移，
  避免与主视图重叠。

输入为 STEP 文件路径（复用任何子命令导出的结果）。校验（入口一次）：
--svg 与 --dxf 至少给一个。
"""

from build123d import ExportDXF, ExportSVG, Pos


def project_views(part):
    """返回 {"front": (可见边, 隐藏边), "top": (可见边, 隐藏边)}，
    投影面已展平到 z=0、以零件包围盒中心为视图原点。"""
    c = part.center()
    front = part.project_to_viewport((c.X, c.Y - 1000, c.Z),
                                     viewport_up=(0, 0, 1), look_at=c)
    top = part.project_to_viewport((c.X, c.Y, c.Z + 1000),
                                   viewport_up=(0, 1, 0), look_at=c)
    return {"front": front, "top": top}


def view_extent(edges):
    """一组投影边的 (宽, 高)（视图平面内 X/Y 范围）。"""
    boxes = [e.bounding_box() for e in edges[0] + edges[1]]
    return (max(b.max.X for b in boxes) - min(b.min.X for b in boxes),
            max(b.max.Y for b in boxes) - min(b.min.Y for b in boxes))


def write_view_svg(edges, path):
    """单个视图写一个 SVG：可见/隐藏两个图层。"""
    exporter = ExportSVG(margin=10)
    exporter.add_layer("visible")
    exporter.add_layer("hidden", line_weight=0.05)
    exporter.add_shape(edges[0], layer="visible")
    exporter.add_shape(edges[1], layer="hidden")
    exporter.write(path)


def write_dxf(front, top, path):
    """两视图写一个 DXF：图层 front / top，俯视图上移避开主视图。"""
    dy = view_extent(front)[1] / 2 + view_extent(top)[1] / 2 + 10
    exporter = ExportDXF()
    exporter.add_layer("front")
    exporter.add_layer("top")
    exporter.add_shape(front[0] + front[1], layer="front")
    exporter.add_shape([Pos(0, dy, 0) * e for e in top[0] + top[1]],
                       layer="top")
    exporter.write(path)


def add_parser(sub):
    p = sub.add_parser("drawing", help="二维投影出图（主视图+俯视图 SVG，可选 DXF）",
                       description="读 STEP 文件，投影为主视图和俯视图并导出 "
                                   "SVG（隐藏线细化）；可选合并导出一个 DXF。"
                                   "不含尺寸标注。")
    p.add_argument("--step", required=True, help="输入 STEP 文件路径")
    p.add_argument("--svg", default=None, metavar="前缀",
                   help="SVG 输出前缀，生成 前缀_front.svg / 前缀_top.svg")
    p.add_argument("--dxf", default=None, help="DXF 输出路径（可选）")
    p.set_defaults(func=run)


def run(args):
    from build123d import import_step

    from .common import require

    require(args.svg is not None or args.dxf is not None,
            "必须至少给出 --svg 或 --dxf 之一")
    part = import_step(args.step)
    views = project_views(part)

    written = []
    if args.svg:
        write_view_svg(views["front"], f"{args.svg}_front.svg")
        write_view_svg(views["top"], f"{args.svg}_top.svg")
        written += [f"{args.svg}_front.svg", f"{args.svg}_top.svg"]
    if args.dxf:
        write_dxf(views["front"], views["top"], args.dxf)
        written.append(args.dxf)
    print("已导出：" + "、".join(written))
