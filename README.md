# cad_parts —— build123d 参数化机械零件库

用 [build123d](https://build123d.readthedocs.io/) 0.13（Python 3.13）生成常见机械零件，
导出 STEP（可选 STL）。全部尺寸为**命令行输入的示例值**，不声称符合任何国标；
齿轮、螺栓/螺母、V 带轮、轴承座等为**简化模型**（见各节局限）。

**English summary.** Parametric mechanical parts library built with `build123d` (Python 3.13), exporting STEP (and optional STL) plus 2D DXF/SVG orthographic projections and mass-property reports for flanges, stepped shafts, bushings/washers, involute spur gears, V-pulleys, L-brackets, simplified bearing housings, hex fasteners, and a multi-body assembly—verified by 87 `pytest` tests (analytic volume/bounding-box checks, STEP round-trip validation, and assembly interference checks).

## 环境

- Python 3.11–3.13（在 Python 3.13 + `build123d` 0.13 环境下完成全量测试）
- 安装依赖：
  ```bash
  python -m venv .venv
  # Linux / macOS: source .venv/bin/activate
  # Windows PowerShell: .venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- 在项目根目录（`cad_parts/`）下执行：
  ```bash
  python -m cadparts <子命令> ...
  python -m pytest -q          # 全量测试
  ```

## 子命令一览

| 子命令 | 零件 | 模块 |
|---|---|---|
| `flange` | 平法兰盘 | 阶段1 |
| `shaft` | 阶梯轴（可选倒角/键槽） | 阶段2 |
| `bushing` / `washer` | 轴套衬套 / 垫圈 | 阶段3 |
| `gear` | 直齿圆柱齿轮（渐开线） | 阶段4 |
| `vpulley` | V 带轮 | 阶段5 |
| `lbracket` | L 形支架/安装板 | 阶段6 |
| `bearing` | 简化轴承座 | 阶段7 |
| `bolt` / `nut` | 简化六角头螺栓 / 螺母 | 阶段8 |
| `assembly` | 装配示例（座+套+轴+齿轮） | 阶段9 |
| `mass` | 质量属性报告 | 阶段10 |
| `drawing` | 二维投影（主视图+俯视图） | 阶段11 |
| `batch` | 批量生成 | 阶段12 |
| `from-shaft-calc` | 读 shaft_calc 输出生成阶梯轴（只读衔接） | 阶段13 |

通用约定：几何参数校验只在**入口做一次**，不合法直接报错退出（返回码 1）；
`--step` 输出 STEP（必选），`--stl` 可选同时导出 STL。

### flange —— 平法兰盘

`--od` 外径、`--bore` 内孔、`--thickness` 厚度、`--bolt-circle` 螺栓孔分布圆直径、
`--hole-count` 孔数、`--hole-d` 孔径。孔沿分布圆均布、轴向通孔；
校验孔不越界（不碰内孔/外径）、相邻孔不重叠。

```bash
.venv/bin/python -m cadparts flange --od 100 --bore 30 --thickness 10 \
    --bolt-circle 70 --hole-count 6 --hole-d 9 --step examples/flange.step
```

### shaft —— 阶梯轴

`--seg 直径 长度`（可重复，沿 +X 依次排列，从 x=0 起）、
`--chamfer`（可选，两端 45° 倒角边长）、`--keyway 宽 深 长 所在段`（可选，
单个键槽，从 +Z 顶面切入、轴向居中）。

```bash
.venv/bin/python -m cadparts shaft --seg 40 50 --seg 30 60 --chamfer 2 \
    --keyway 8 5 30 1 --step examples/shaft.step
```

### bushing / washer —— 轴套衬套 / 垫圈

同为圆管：`--id` 内径、`--od` 外径；bushing 用 `--length`，washer 用 `--thickness`。

```bash
.venv/bin/python -m cadparts bushing --id 16 --od 20 --length 30 --step examples/bushing.step
.venv/bin/python -m cadparts washer  --id 10.5 --od 20 --thickness 2 --step examples/washer.step
```

### gear —— 直齿圆柱齿轮

`--module` 模数、`--teeth` 齿数（≥6）、`--width` 齿宽、`--bore` 内孔、
`--pressure-angle` 压力角（度，默认 20）。齿廓按标准渐开线公式自算：
分度圆 d=m·z、基圆 db=d·cosα、齿顶圆 da=d+2m、齿根圆 df=d−2.5m。
**局限**：折线逼近齿廓，无齿根过渡圆角、无侧隙修形。

```bash
.venv/bin/python -m cadparts gear --module 2 --teeth 30 --width 20 --bore 16.2 \
    --step examples/gear.step
```

### vpulley —— V 带轮

`--rim-od` 轮缘外径、`--width` 轮宽、`--bore` 轴孔、`--grooves` 槽数、
`--groove-top-width` 槽顶宽、`--groove-depth` 槽深、`--groove-angle` 槽角
（度，默认 34）、`--pitch` 槽距；`--hub-d`/`--hub-length` 轮毂（0 = 无）。
槽形尺寸全部由输入决定，不做国标取值。

```bash
.venv/bin/python -m cadparts vpulley --rim-od 100 --width 30 --bore 20 --grooves 2 \
    --groove-top-width 8 --groove-depth 8 --pitch 15 --hub-d 32 --hub-length 20 \
    --step examples/vpulley.step
```

### lbracket —— L 形支架/安装板

`--length` 底板长、`--width` 宽、`--thickness` 板厚、`--height` 立板高
（默认与底板长相等）、`--holes 列数 行数 孔径 列距 行距`（可选孔阵列）、
`--fillet` 内角圆角半径（可选）。

```bash
.venv/bin/python -m cadparts lbracket --length 80 --width 60 --thickness 6 --height 60 \
    --holes 3 2 6 30 25 --fillet 8 --step examples/lbracket.step
```

### bearing —— 简化轴承座

`--base 长 宽 厚` 底板（居中于原点，z∈[0,厚]）、`--boss 外径 高` 凸台、
`--bore` 座孔直径（水平沿 X 轴穿过凸台，轴线在凸台半高处）、
`--mount-hole 孔径 边距`（4 个安装孔，竖直贯通底板）。
**局限**：无轴承内圈/密封/油沟等细节。

```bash
.venv/bin/python -m cadparts bearing --base 100 60 10 --boss 40 30 --bore 20 \
    --mount-hole 9 10 --step examples/bearing.step
```

### bolt / nut —— 简化六角头螺栓 / 螺母

`--d` 公称直径、`--s` 对边宽度、`--k` 头部高度、`--L` 杆长（bolt）；
`--m` 螺母厚度（nut）。**简化模型**：不建螺纹（光杆/光孔代替），
头部与螺母为正六棱柱，无倒角、无垫圈面。

```bash
.venv/bin/python -m cadparts bolt --d 10 --s 17 --k 6.4 --L 40 --step examples/bolt.step
.venv/bin/python -m cadparts nut  --d 10 --s 17 --m 8  --step examples/nut.step
```

### assembly —— 装配示例

尺寸固定在 `cadparts/assembly.py` 内（轴承座 100×60×10/Φ40 凸台/Φ20 座孔 +
Φ19.8/Φ16.2 轴套 + Φ16×160 轴 + m=2 z=30 齿轮），各配合留 0.1~0.2 mm 间隙，
导出多实体装配 STEP。

```bash
.venv/bin/python -m cadparts assembly --step examples/assembly.step
```

### mass —— 质量属性报告

`--step` 输入 STEP、`--density` 密度（g/cm^3，如钢 7.85）、`--json`（可选）
输出 JSON。打印与 JSON 字段一致：体积 mm^3、质量 g/kg、质心 mm。

```bash
.venv/bin/python -m cadparts mass --step examples/assembly.step --density 7.85 \
    --json examples/assembly_mass.json
```

### drawing —— 二维投影出图

`--step` 输入 STEP、`--svg 前缀` 生成 `前缀_front.svg`（主视图）与
`前缀_top.svg`（俯视图，隐藏线细化）、`--dxf`（可选）两视图合并到一个 DXF
（图层 front / top，俯视图上移避开主视图）。**局限**：不含尺寸标注。

```bash
.venv/bin/python -m cadparts drawing --step examples/bearing.step \
    --svg examples/bearing_drawing --dxf examples/bearing_drawing.dxf
```

### batch —— 批量生成

`--part` 零件名（与子命令同名）、`--params` 参数文件（.csv 或 .json）、
`--outdir` 输出目录、`--stl` 同时导出 STL。CSV 每列一个参数（值一律为数字）；
JSON 为对象数组，支持列表参数（如 shaft 的 `segments`）。保留列名
`name` 可指定输出文件名；报错带行号，不跳过坏行。

```bash
.venv/bin/python -m cadparts batch --part flange --params examples/batch_example.csv \
    --outdir examples/batch --stl
```

### from-shaft-calc —— 与 shaft_calc 衔接（只读）

`--report` 输入 shaft_calc 的输出文本（如 `../shaft_calc/examples/results.md`，
只读不修改）、`--step` 输出。解析规则：按 `## 实例` 分节，每节取首个
`d=…mm` 与首个 `l=/L=…mm` 配成一轴段（`跨距 L=`、`轴段长 l=` 均可），
按出现顺序拼成阶梯轴；只有直径没有长度的节跳过。

```bash
.venv/bin/python -m cadparts from-shaft-calc --report ../shaft_calc/examples/results.md \
    --step examples/shaft_from_calc.step
```

## examples/ 文件清单

每种零件一个示例 STEP，均由本 README 中对应命令生成：

| 文件 | 生成命令 |
|---|---|
| `flange.step` | flange 节示例 |
| `shaft.step` | shaft 节示例 |
| `bushing.step` / `washer.step` | bushing/washer 节示例 |
| `gear.step` | gear 节示例 |
| `vpulley.step` | vpulley 节示例 |
| `lbracket.step` | lbracket 节示例 |
| `bearing.step` | bearing 节示例 |
| `bolt.step` / `nut.step` | bolt/nut 节示例 |
| `assembly.step` | assembly 节示例 |
| `shaft_from_calc.step` | from-shaft-calc 节示例（数据来自 ../shaft_calc/examples/results.md，只读） |
| `assembly_mass.json` | mass 节示例 |
| `bearing_drawing_front.svg` / `_top.svg` / `bearing_drawing.dxf` | drawing 节示例 |
| `batch_example.csv` → `batch/flange_[a-c].step` | batch 节示例 |

## 测试

```bash
.venv/bin/python -m pytest -q
```

覆盖：手算体积/包围盒核对、入口校验报错、探针点、STEP 重导入一致性、
每个子命令的 CLI 冒烟、装配不干涉（布尔求交）。历史结果见 [`docs/dev-notes/test_log.txt`](docs/dev-notes/test_log.txt)。

## 总体局限

- 所有模型为教学/演示用简化模型，尺寸由用户输入，不声称符合任何国标；
- 齿轮/螺栓/螺母/带轮/轴承座等不含工艺细节（圆角、退刀槽、螺纹、密封等）；
- drawing 投影不区分遮挡优先级，仅分可见/隐藏两组线，无标注；
- from-shaft-calc 只认 results.md 这类文本格式（`## 实例` 分节 + `d=`、`l=/L=`），
  sweeps CSV 未覆盖。

## 许可证

本项目采用 [MIT](LICENSE) 许可证开源。
