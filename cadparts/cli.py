"""cadparts 命令行入口：python -m cadparts <子命令> ..."""

import argparse
import sys

# 每个零件模块提供 add_parser(sub) 与 run(args)；
# 新阶段完成后在此追加模块名即可。
PART_MODULES = [
    "flange",
    "stepped_shaft",
    "bushing",
    "gear",
    "v_pulley",
    "l_bracket",
    "bearing_housing",
    "hex_fastener",
    "assembly",
    "mass_props",
    "drawing",
    "batch",
    "shaft_import",
]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="cadparts",
        description="机械零件参数化 CAD 工具（build123d）。尺寸均为示例输入，"
                    "不声称符合任何国标。")
    sub = parser.add_subparsers(dest="command", required=True, metavar="子命令")
    import importlib

    for name in PART_MODULES:
        module = importlib.import_module(f".{name}", __package__)
        module.add_parser(sub)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except ValueError as e:
        print(f"参数错误：{e}", file=sys.stderr)
        return 1
    return 0
