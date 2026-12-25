# cad_parts 今晚工作计划（ZCode GLM-5.3-Flash）

owner: Codex 助手 · 写于 2026-11-10 16:01（北京时间） · 依据：用户 15:56 选定 build123d 项目，16:00 要求「多搞点，300m 的 token 要完成」

## 总规则（每个阶段都适用）
- 只在 /workspace/team/机械工具/cad_parts/ 内改文件；用 .venv/bin/python 和 .venv/bin/python -m pytest；不 pip install、不联网、不 git push。
- 不碰 bolt_calc、gear_calc、shaft_calc、key_calc 等其他项目（只读可以），不改任何 paper*.md。
- 每个零件：参数在入口校验一次；CLI 子命令；导出 STEP（可选 STL）；测试用手算公式核对体积（或质量、包围盒），并检查 STEP 能重新导入。
- 尺寸都是用户输入的示例，不声称符合某国标，除非注明出处。
- 简单直接：不做 GUI，不为只用一次的逻辑抽 helper。
- 每完成一个阶段：跑全部测试，把结果追加到 test_log.txt，在本文件对应阶段后写「完成 + 时间」，然后接着做下一阶段。
- 额度用完或到 09:00 就停，在本文件末尾写清做到哪一步。

## 阶段
1. 包骨架 + 法兰盘（外径、内孔、厚度、螺栓孔分布圆、孔数、孔径；孔不得重叠、不得越界）。
2. 阶梯轴（多段直径×长度，端部倒角可选，可选键槽：宽、深、长、所在段）。
3. 轴套 / 衬套、垫圈（内外径、长度/厚度）。
4. 直齿圆柱齿轮（模数、齿数、齿宽、压力角 20°、内孔；渐开线齿廓自己按公式生成；测试核对分度圆、齿顶圆直径，体积介于齿根圆柱和齿顶圆柱之间）。
5. V 带轮（槽数、槽形尺寸作为输入参数、轮缘外径、轮毂）。
6. L 形支架 / 安装板（长宽厚、孔阵列、圆角）。
7. 简化轴承座（底板 + 座孔 + 安装孔，尺寸全部输入）。
8. 简化六角头螺栓和螺母（不建螺纹，用 d、s、k、m、L 输入；注明为简化模型）。
9. 装配：轴 + 齿轮 + 轴套 + 轴承座，导出一个装配 STEP；测试各零件位置不干涉（包围盒或布尔求交体积≈0）。
10. 质量属性报告：给定密度，输出体积、质量、质心，命令行和 JSON 都能输出。
11. 二维投影出图：用 build123d 把零件投影导出 SVG/DXF（主视图 + 俯视图），不要求完整标注。
12. 批量生成：从 CSV/JSON 读多组参数，一次导出一批 STEP。
13. 与 shaft_calc 衔接：读取 shaft_calc 示例输出里的各段直径/长度（只读，不改 shaft_calc），生成对应阶梯轴模型。
14. 中文 README：用途、安装环境、每个子命令的参数和示例、局限；examples/ 下放每种零件一个示例 STEP 和生成命令。
15. 自查：所有 CLI 各跑一遍；清理无用代码；最终测试日志。

## 进度记录
- 阶段1 包骨架+法兰盘：完成 2026-11-11 08:19（pytest 10 passed，test_log.txt 已追加）
- 阶段2 阶梯轴：完成 2026-11-11 08:26（累计 pytest 18 passed，test_log.txt 已追加）
- 阶段3 轴套/衬套、垫圈：完成 2026-11-11 08:29（累计 pytest 24 passed，test_log.txt 已追加）
- 阶段4 直齿圆柱齿轮：完成 2026-11-11 08:39（累计 pytest 33 passed，test_log.txt 已追加）
- 阶段5 V带轮：完成 2026-11-11 08:43（累计 pytest 39 passed，test_log.txt 已追加）
- 阶段6 L形支架：完成 2026-11-11 08:49（累计 pytest 45 passed，test_log.txt 已追加）
- 阶段7 轴承座：已由 Codex（gpt-6.1-terra）于 2026-11-11 晚上修复，座孔居中贯通、相交体积公式改为正交圆柱积分，并调整校验测试与入口校验；全量测试 52 passed，夜间任务无需重做阶段7。阶段8–15 仍未做。
  - 复核（2026-11-12 00:00，ZCode）：修复确认为改正了模型/公式——`bore_intersect_volume` 的积分式 8r²∫₀^{π/2}√(R²−r²sin²θ)cos²θdθ 与凸台/座孔正交圆柱几何严格对应，r=R 退化 16R³/3 正确；测试容差 rel=1e-6 为紧容差，非放宽。阶段7 不动。
- 阶段8 简化六角头螺栓和螺母：完成 2026-11-12 00:03（累计 pytest 59 passed，test_log.txt 已追加；examples/bolt.step、examples/nut.step 已导出）
- 阶段9 装配：完成 2026-11-12 00:16（累计 pytest 63 passed，6 对零件布尔求交体积均≈0，不干涉；examples/assembly.step 已导出）
- 阶段10 质量属性报告：完成 2026-11-12 00:24（累计 pytest 67 passed，CLI 读 STEP、打印+JSON 双输出；示例 examples/assembly_mass.json）
- 阶段11 二维投影出图：完成 2026-11-12 00:42（累计 pytest 71 passed，主视图+俯视图 SVG 与合并 DXF；示例 examples/bearing_drawing_*.svg、bearing_drawing.dxf）
- 阶段12 批量生成：完成 2026-11-12 01:02（累计 pytest 78 passed，CSV/JSON 双格式、列表参数仅 JSON、行号报错；示例 examples/batch_example.csv → examples/batch/）
- 阶段13 shaft_calc 衔接：完成 2026-11-12 08:21（累计 pytest 83 passed，test_log.txt 已追加）。只读解析 shaft_calc/examples/results.md（未改 shaft_calc）：按「## 实例」分节，每节取首个 d=…mm 与首个 l=/L=…mm 配成一轴段，实例4/5/6 → Φ40×500 + Φ30×400 + Φ40×400；新增 cadparts/shaft_import.py 与 from-shaft-calc 子命令，examples/shaft_from_calc.step 已导出。
- 阶段13 补充测试覆盖：完成 2026-11-12 08:26（新增 4 个测试：平移件质心/质量换算、装配 STEP 质量等于各零件之和、from-shaft-calc --stl、batch JSON 生成轴承座；最终 pytest 87 passed in 64.02s）
- 阶段14 中文 README：完成 2026-11-12 04:12（新建 README.md：用途/环境/14 个子命令参数与示例/局限；examples/ 每种零件一个示例 STEP，全部改由 README 所载命令重新生成；补齐 drawing、mass、batch 示例文件）
- 阶段15 自查：完成 2026-11-12 04:12（14 个子命令各跑一遍全部退出码 0，产物在 cad_parts/_selfcheck_out/；AST 扫描清理 l_bracket.py 遗留未用 import math/Box；最终全量 pytest 78 passed in 61.23s，test_log.txt 已追加）

## 收尾状态（2026-11-12 08:26，ZCode GLM-5.3-Flash）

- 阶段 1–15 全部完成（阶段13 于 08:21 经用户批准补做、08:26 补充覆盖完成；阶段7 修复复核通过后未改动其模型与测试）。
- 最终全量测试：87 passed in 64.02s（补充覆盖后实测）。
- 新增文件：cadparts/hex_fastener.py、assembly.py、mass_props.py、drawing.py、batch.py、shaft_import.py 及对应 tests/test_*.py；README.md；examples/ 下每种零件一个示例 STEP（含 assembly、bolt、nut、shaft_from_calc）、assembly_mass.json、bearing_drawing_*.svg/.dxf、batch_example.csv、batch/。
- cad_parts/_selfcheck_out/ 为阶段15 自查产物（补做 from-shaft-calc 后该子命令另有 CLI 测试覆盖），保留备查，可整目录删除。
- 未做、未验证事项：drawing 投影无遮挡优先级与标注；from-shaft-calc 只认 `## 实例`+`d=`/`l=/L=` 文本格式（sweeps CSV 未覆盖）；所有模型为简化模型，尺寸为示例输入，不声称符合国标。
