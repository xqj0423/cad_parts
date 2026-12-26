# STEP Witness 0.2 初版验收记录

此页记录 3059c31 的历史数据与代码行号。审查发现的错误放行和后续修复见[重新验收](recheck-v2.md)。

2026-12-26 · Windows 11 build 26100，CPython 3.12.16，build123d 0.15.0，nanocct 8.0.2.2，pytest 9.2.0。build123d 当前直接依赖 nanocct，产品环境没有安装 OCP 模块。离线使用本地 uv 缓存创建独立环境。未操作 SOLIDWORKS 会话、未上传或发布。未运行远端 CI、Linux 或 Python 3.13。默认分支均为 main，开发前用 ls-remote 核对 HEAD。

## 结论与代码

从 cad_parts `13406dd8272d1cbe4f2a58530b581dc18e01b9f0` 建立 `feature/witness-v02` 工作树。旧版仅验证两平端盖板上的整厚 Z 通孔和体积。新版在同一 CLI 增加独立提取、四种孔型、双向开口、分段尺寸、局部平面基准、材料证据、唯一配对和逐项偏差。无版本号清单保留原规则。版本为本地 0.2.0 候选。

| 读码入口 | 内容 |
|---|---|
| [verify.py](../cadparts/verify.py) 69、125、242、258、274、295、318、376 行 | 清单、旧算法、导入、验证、CLI、错误、人读报告与批处理 |
| [holes.py](../cadparts/holes.py) 39、58、127、195 行 | 共享边分组、法向与材料、孔口和端部、轴向遍历 |
| [spec_v2.py](../cadparts/spec_v2.py) 16、66、97 行 | 图样约束、配对与偏差。共用数值操作见 [contract.py](../cadparts/contract.py) |
| [算法与迁移](holes-v2.md)、[学习指南](learn-holes.md) | 图纸约定、公差、限制、各阶段机械问题和五道练习 |

推荐亲自从 C1 的孔壁开始，逐次打印共享边、平面内外环和每次分类结果，再读配对。后续 PySide6 建议在单独工作进程调用 load_step 和 extract，保留同一 solid 的 faces 顺序。用文件摘要和导入批次标记面号寿命，按 measured_index、stage、faces 高亮，按 x/y/z 和 end_z 画剖切线。独立保留 JSON 证据，导入失败或拒判时只显示可核实信息。暂无 GUI。

## 测试和反例

开发前 pytest 退出 0，124 通过、3 跳过、4 警告，122.79 秒。原始检查无失败。新增 68 项。最终全套退出 0，192 通过、3 跳过、4 警告，129.85 秒。两次均缺外部 shaft_calc 报告，跳过 test_shaft_import.py 的 40、62、77 行，drawing.py 的 21、23 行调用弃用接口。原有断言未改。中途一次全套有 1 项失败，原生 STEP 语法诊断混入 stdout，改为 CLI 期间临时停用流打印器后通过真实子进程回归。独立测试覆盖退出码 0/1/2/3，旧新混合批次含拒判时为 3。全量故障示例批次含无效文件为 2，逐件比对 46/46 相符。

[逐件期望、结果、尺寸、原因与耗时](v2-trials.json) · [独立尺寸和切削配方](../scripts/hole_cases.py) · [永久回归](../tests/test_holes_v2.py)

共 45 份有效 STEP 往返及 1 份无效输入。T 通孔 6、B 盲孔 6、C 沉孔 6、S 阶梯 6、F 凸台及圆角 5、W 隔壁 4、L 边界 6、U 异常 7。25 pass、13 fail、7 unsupported、1 error，均符合事前标签。部分模型特意几何等价。它们由同一 OCCT 内核写入和读回，不能用于估计真实生产准确率。

| 反例 | 预期 | 实测 |
|---|---|---|
| B1 与 B4 等体积 | 通过、失败 | 均约 39773.805329 mm³，Ø6 深 8 通过，Ø12 深 2 报直径和深度差 |
| B3 同数量异类型 | 失败 | 单盲孔被测出，贯穿、类型和深度不符 |
| C2、C3、C4 | 均失败 | 方向差 180°、首径 +0.12 超出 ±0.05 mm、两级深度不符 |
| W0–W3 | 各两盲孔 | 通过，W0 从两面读出 11.999 和 8 mm，余壁 0.001 mm |
| F1–F5 | 前四通过、最后拒判 | 外凸台无误报，直立边圆角通过，孔口环面拒判 |
| S2 顺序交换 | 失败 | Ø10、14、6，前两段直径不符。已断言三级均保留 |
| T2、C6 | 等价通过 | 两截圆柱壁合为一孔，改变切削顺序的沉孔通过 |
| L0–L5 | 三对边界分别通过、失败 | 直径、XY 和深度差 0.05 通过，0.05001 失败 |
| T6 | 米制还原后通过 | Ø10、深 20 mm |
| U1–U7 | U5 错误，其余拒判 | 封闭腔、局部缺口、环腔、侧孔、匹配歧义、方腔均拒判。U5 退出 2 |

## 关联基准

数据源为 xqj0423 的 [BRep Witness Benchmark](https://github.com/xqj0423/brep-witness-bench/tree/efe080a85f96841fd1714ce2ebd0d6c63c22636c)，数据与文档 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，代码 Apache-2.0。此处对清单和标签作投影、汇总，未复制其检测器或原始 STEP。产品代码沿用 MIT。公开的 30 标准件、5 等价件、27 错件包含既有 SOLIDWORKS 导出。按 manifest 校验 STEP、设计规格和变体元数据 SHA-256。未调用基准验证器，也未重跑其整套 CI。

[本地协议](../scripts/score_holes.py) 从独立 specification.json 取体积、图样、位置等公差，按 case_meta 关联参考件，不读取候选实测值作为预期。旧投影每轴取最下段直径和 XY，新投影按段中心自上而下，顶面为首段中心加半深，适用于本数据集的名义开口。两版均检查体积，限值取绝对和相对换算的较大值。非 Z 参考 E03、E04 在规格转换时拒判，两版实际送检各 60 件。官方适配器只派发部分通孔件，本表是本地全量协议。工具与基准同用 OCCT，数据公开且开发时可见，结果不代表盲测或纯孔算法单独贡献。

| 指标 | [开发前](base62.json) | [v2](v2-62.json) |
|---|---:|---:|
| TP / FP / TN / FN | 17 / 0 / 18 / 1 | 19 / 0 / 22 / 1 |
| 已判定 Precision / Recall / F1 | 100% / 94.44% / 97.14% | 100% / 95.00% / 97.44% |
| 判定覆盖率 | 36/62，58.06% | 42/62，67.74% |
| unsupported 总计（工具 + 转换） | 26（24 + 2） | 20（18 + 2） |
| 解析错误 | 0 | 0 |
| 全部错件检出率 | 17/27，62.96% | 19/27，70.37% |

错件为正类，fail 为预测正类。拒判不计入四格，仍计入覆盖率和全部错件检出率的分母。旧规格在新代码复跑 62 条记录完全一致。增加的正确判定为 B02、B03、E02、F04 和 ADV18、F04 错深件。ADV16 等体积换形仍漏检，孔与体积约束没有规定外形。另有 7 件错件拒判，分别为 ADV09、12、13、19、21、F02 和 F05 变体。详见逐件原因。锥形沉孔、钻尖与任意轴线未实现。

[留出结果](freecad.json) 来自既有 FreeCAD 导出目录，开发调试未使用这七个候选文件。4 正确件通过，3 错件失败，包括偏移 0.01、7、10 mm。设计与公开控制件有重合，属于跨导出器复核，FreeCAD 同用 OCCT。未新增原生 SOLIDWORKS 导出。

## 五次计时

单位 ms，每格为中位数 [最小值, 最大值]。各行五次无意外失败。没有清理文件缓存或锁定 CPU，不能推断加速。旧版四件为 examples/witness，新版四件为 examples/v2。热进程不含 JSON 输出，cli_batch 含进程、内核加载及输出。分段与整体独立计时。

| 路径 | [旧版基线](base-time.json) | [兼容路径复跑](legacy-after.json) | [v2](v2-trials.json) |
|---|---:|---:|---:|
| Python 空进程 | — | — | 67.276 [51.478, 80.856] |
| 新进程单件 | 3329.424 [3189.334, 3441.125] | 3033.860 [2993.154, 3111.411] | 3668.211 [3433.928, 3890.270] |
| 四件导入（旧路径含体积） | 35.553 [33.525, 36.604] | 30.894 [29.918, 32.010] | 25.213 [23.777, 39.636] |
| 几何 | 24.012 [22.663, 24.450] | 20.550 [20.184, 21.067] | 15.772 [12.912, 23.648] |
| 匹配 | 0.257 [0.238, 0.313] | 0.219 [0.214, 0.246] | 0.142 [0.110, 0.192] |
| 热进程四件（v2 含读清单） | 59.051 [56.747, 60.387] | 51.284 [49.655, 53.509] | 54.771 [35.254, 64.923] |
| 新进程四件批量 | — | — | 3672.680 [3361.935, 4036.261] |

新进程批量和单件均约 3.67 秒。固定启动及依赖加载开销占主导，热路径主要耗在导入与几何。没有单独剖析每个依赖。

## 复现与 Git 变更

在仓库根目录执行。已有 .venv 可直接从第三行开始。新环境需先备好依赖缓存或联网安装。脚本输出使用新的文件名和目录，避免覆盖。可选的 FreeCAD 文件未随仓库分发。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install . -r requirements.txt
$p = '.\.venv\Scripts\python.exe'
& $p -m cadparts inspect examples/v2/C1.step --explain
& $p -m cadparts verify examples/v2/C1.step --spec examples/v2/C1.json
& $p -m cadparts verify-batch examples/v2
& $p -m pytest -q -rs
& $p -m scripts.hole_cases _selfcheck_out/new-cases
& $p -m scripts.measure_v2 _selfcheck_out/trials.json
& $p -m scripts.benchmark_witness examples/witness
$b = '../brep-rc-review/rc5-prep/brep-witness-bench'
& $p -m scripts.score_holes $b 1 _selfcheck_out/legacy.json
& $p -m scripts.score_holes $b 2 _selfcheck_out/current.json
& $p -m scripts.check_exporter $b ../brep-rc-review/rc5-prep/stage-c-cross-exporter/freecad_steps _selfcheck_out/exporter.json
```

修改 CI、版本元数据、verify.py、README、CHANGELOG、ROADMAP。新增三个算法与规格模块、四个测试及评估脚本、一个 pytest 模块、四对示例、本报告、算法说明、学习指南和六份 JSON 记录。分支之外的原工作树与基准仓库保持干净。
