"""阶段12：批量生成——从 CSV/JSON 读多组参数，一次导出一批 STEP。

参数文件按扩展名解析：
- .json：对象数组，每行一个参数集；列表/嵌套参数（如 shaft 的 segments、
  l_bracket 的 holes）只能用 JSON；
- .csv：首行为表头，每列一个参数，值一律转成数字（CSV 只支持标量参数）。

两处保留列名：name（可选，输出文件名）；其余列都作为该零件构造函数的
关键字参数。--part 取值与各零件子命令同名（flange/shaft/bushing/washer/
gear/vpulley/lbracket/bearing/bolt/nut）。

校验（入口一次）：part 在注册表内；每行的未知参数、缺失必填参数
按构造函数签名检查；CSV 值必须能转为数字。某行几何校验失败时报出
行号并终止（不跳过、不吞错）。
"""

import csv
import inspect
import json
import re
from pathlib import Path

from .bearing_housing import build_bearing_housing
from .bushing import build_bushing, build_washer
from .common import require
from .flange import build_flange
from .gear import build_gear
from .hex_fastener import build_hex_bolt, build_hex_nut
from .l_bracket import build_l_bracket
from .stepped_shaft import build_stepped_shaft
from .v_pulley import build_vpulley

BUILDERS = {
    "flange": build_flange,
    "shaft": build_stepped_shaft,
    "bushing": build_bushing,
    "washer": build_washer,
    "gear": build_gear,
    "vpulley": build_vpulley,
    "lbracket": build_l_bracket,
    "bearing": build_bearing_housing,
    "bolt": build_hex_bolt,
    "nut": build_hex_nut,
}

_INT_RE = re.compile(r"^[+-]?\d+$")


def check_row_keys(builder, row, where):
    """按构造函数签名检查行参数：未知键、缺失必填键。"""
    sig = inspect.signature(builder)
    known = set(sig.parameters)
    unknown = set(row) - known
    require(not unknown,
            f"{where}：未知参数 {sorted(unknown)}，"
            f"可用参数 {sorted(known)}")
    required = {n for n, p in sig.parameters.items()
                if p.default is p.empty}
    missing = required - set(row)
    require(not missing, f"{where}：缺少必填参数 {sorted(missing)}")


def csv_row_to_params(row, where):
    """CSV 行：除保留列 name 外全部转成数字；返回 (name, 参数dict)。"""
    params = {}
    for key, value in row.items():
        if key == "name":
            continue
        text = (value or "").strip()
        if _INT_RE.match(text):
            params[key] = int(text)
        else:
            try:
                params[key] = float(text)
            except ValueError:
                raise ValueError(
                    f"{where}：列 {key} 的值 {text!r} 不是数字"
                    f"（CSV 模式仅支持标量数值参数）") from None
    return row.get("name") or None, params


def load_rows(params_path):
    """读参数文件，返回 [(行名或 None, 参数dict), ...]。"""
    path = Path(params_path)
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        require(isinstance(data, list) and data,
                "JSON 参数文件必须是包含至少一行的数组")
        return [(row.pop("name", None), row) for row in data]
    require(suffix == ".csv",
            f"参数文件 {path.name} 只支持 .csv 或 .json")
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [csv_row_to_params(row, f"第 {i + 1} 行")
                for i, row in enumerate(csv.DictReader(f))]


def add_parser(sub):
    p = sub.add_parser("batch", help="批量生成（从 CSV/JSON 参数导出一批 STEP）",
                       description="按参数文件逐行生成零件并导出 STEP。"
                                   "列表类参数（segments/holes/keyway）"
                                   "只能用 JSON。")
    p.add_argument("--part", required=True,
                   help=f"零件名，可选：{'/'.join(BUILDERS)}")
    p.add_argument("--params", required=True, help="参数文件（.csv 或 .json）")
    p.add_argument("--outdir", required=True, help="输出目录")
    p.add_argument("--stl", action="store_true",
                   help="同时导出同名 STL")
    p.set_defaults(func=run)


def run(args):
    from .common import export_part

    builder = BUILDERS.get(args.part)
    require(builder is not None,
            f"零件名 {args.part} 不存在，可选：{'/'.join(BUILDERS)}")
    rows = load_rows(args.params)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    for i, (name, params) in enumerate(rows, 1):
        where = f"第 {i} 行"
        check_row_keys(builder, params, where)
        try:
            part = builder(**params)
        except ValueError as e:
            raise ValueError(f"{where}：{e}") from None
        stem = name or f"{args.part}_{i:03d}"
        step = outdir / f"{stem}.step"
        export_part(part, step, outdir / f"{stem}.stl" if args.stl else None)
        print(f"{where} -> {step}（体积 {part.volume:.2f} mm^3）")
    print(f"共生成 {len(rows)} 个 {args.part}")
