# cad_parts · STEP Witness

Check the holes in a STEP plate against independent design requirements. Runs locally with Python and Open CASCADE via build123d. No SOLIDWORKS installation, AI model or network service is needed after installation.

![Verification output for an equal-volume hole displacement](https://raw.githubusercontent.com/xqj0423/cad_parts/main/docs/witness.png)

Two real SOLIDWORKS plates have the same volume. One through hole moved 7 mm. The volume check passes on both. The hole check identifies a missing center at (75, 15) and an extra one at (82, 15).

The repository is **cad_parts**. The Python distribution is `cadparts-witness` (wheel prefix `cadparts_witness`), with import name and CLI `cadparts`. The four [CC0 1.0 controls](https://github.com/xqj0423/cad_parts/blob/main/examples/witness/README.md) are SOLIDWORKS 2026 SP03.2 STEP AP214 exports from Dutchman #1975. Code is MIT licensed.

[BRep Witness Benchmark](https://github.com/xqj0423/brep-witness-bench) uses STEP Witness as a baseline for plate checks and reports which cases fall outside its scope.

**Prefer `cadparts verify-batch` for multiple files.** A fresh Python process loads the CAD kernel and dependencies each time. A [local wheel benchmark](https://github.com/xqj0423/cad_parts/blob/main/docs/verification.md) measured about 6 seconds for one file under load, mostly startup. Batch mode pays that cost once. GitHub Actions runs on Linux with Python 3.12 and 3.13.

## XY outline check / 外轮廓校验（源码版，未发布）

After installing this checkout with `python -m pip install .`, try the notched plate below. Supply a drawing polygon or circle and an independent tolerance in mm. A pass applies only to specified checks. Without a reference, `outline_status` is `not_verified`.

```sh
cadparts verify examples/outline/nominal.step --spec examples/outline/nominal.json --explain
```

孔系、包围盒和体积完全相同，缺口也可能开错边。用 [独立图样](https://github.com/xqj0423/cad_parts/blob/main/examples/outline/nominal.json) 指定两端的 XY 多边形或整圆。未给图样时，外轮廓标为未验证。详见 [判据、10 件对照与 62 件逐例复验](https://github.com/xqj0423/cad_parts/blob/main/docs/outline.md)。端面通过不证明整件三维一致。

## 0.2 · Inspect and verify / 孔特征提取与验收

Use Python 3.12 or 3.13. Install once in a virtual environment. All checks run offline. Start from a drawing or independent dimensions. The inspector reports observed geometry and does not generate acceptance criteria.

```sh
python -m pip install .
cadparts inspect examples/v2/C1.step --explain
cadparts verify examples/v2/C1.step --spec examples/v2/C1.json --explain
cadparts verify-batch examples/v2
```

The v2 contract covers a single valid solid with planar openings and Z-axis through, flat-bottom blind, counterbored, countersunk and stepped holes. Use mm in the imported frame. The opening normal points outwards. List diameter and incremental axial depth from entry to exit or floor. A two-stage through hole starts at the larger end. Other through holes start at +Z. Position limits apply to radial XY at every stage and separately to absolute entry Z. The reader rejects reported STEP load and transfer failures. See [review regressions](https://github.com/xqj0423/cad_parts/blob/main/docs/recheck-v2.md). Diameter, stage and total depth use inclusive bilateral tolerances. Direction is checked in degrees. Optional volume requires a tolerance. Ambiguity, isolated cones and unsupported surfaces require review. JSON goes to stdout, optional summaries to stderr.

A [v2 countersink](https://github.com/xqj0423/cad_parts/blob/main/docs/holes-v2.md#锥形沉孔-countersink) starts at the wider mouth on either face. Specify the cone depth, pilot diameter and pilot length, plus the included angle (`angle_deg`), mouth diameter (`outer_diameter_mm`), or both. For a Ø20 mouth and Ø10 pilot, changing 90° to 120° reduces the cone depth from 5 to 2.887 mm. Verification checks every cone patch. If the drawing omits the angle or mouth diameter, the report flags the omitted dimension as unverified.

**Scope.** The check covers local countersink geometry. It probes the axis 1e-5 mm outside each opening. Axial clearance is outside this contract. A pass does not guarantee an unobstructed approach or that a screw can be inserted.

以上三条命令依次提取孔、核对独立图样、批量验收，示例均应返回 0。C1 为 Ø12 深 4、余下 Ø6 长 16 的柱形沉孔。其他示例含平底盲孔、三级阶梯孔和分割通孔。`--explain` 可配合 stdout 重定向使用。无版本号清单保留原有通孔规则。下文旧版示例及容差下限只适用于无版本号清单。

[算法、规格、公差与迁移](https://github.com/xqj0423/cad_parts/blob/main/docs/holes-v2.md) · [修复后验收](https://github.com/xqj0423/cad_parts/blob/main/docs/recheck-v2.md) · [初版基线与复现](https://github.com/xqj0423/cad_parts/blob/main/docs/acceptance-v2.md) · [学习指南与五道练习](https://github.com/xqj0423/cad_parts/blob/main/docs/learn-holes.md)


## Legacy contract / Install and run the control pair

Use Python 3.12 or 3.13 in a virtual environment.

Install the CLI and Python package from PyPI:

```sh
python -m pip install cadparts-witness
cadparts --help
```

The PyPI distribution ships the `cadparts` package and CLI only. To run the four CC0 control STEP files (`examples/witness/`), clone the repository or download the fixtures from GitHub, then run from the repository root:

```sh
git clone https://github.com/xqj0423/cad_parts.git
cd cad_parts
python -m pip install .
cadparts verify examples/witness/A.step --spec examples/witness/A.json
cadparts verify examples/witness/B1.step --spec examples/witness/A.json
cadparts verify-batch examples/witness
```

For the three cadparts commands, expect exit codes 0, 1 and 0. The second command deliberately checks the wrong revision. The batch uses each file's own spec. Save reports outside the input folder. [Actual failure report](https://github.com/xqj0423/cad_parts/blob/main/docs/wrong-revision.json) · [Fixture origins](https://github.com/xqj0423/cad_parts/blob/main/examples/witness/README.md) · [Existing mechanical part generators](https://github.com/xqj0423/cad_parts/blob/main/docs/generators.md)

## Legacy contract / Your own file

Copy [A.json](https://github.com/xqj0423/cad_parts/blob/main/examples/witness/A.json). Set the target volume, absolute tolerances and all nominal through holes in the imported part's XY frame. Use millimeters, including for diameter. Every entry is required. Use original design data or an independent measurement for expectations. Export includes no automatic alignment or best fit.

| Exit | JSON status | Meaning |
|---|---|---|
| 0 | pass | Every listed check passed |
| 1 | fail | Missing or extra hole, axis mismatch between opposed segments, diameter or volume mismatch |
| 2 | error | File or spec problem. CLI syntax errors also exit 2 via argparse |
| 3 | unsupported | Geometry or matching needs manual review |

Indices are zero-based. Position uses Euclidean XY distance. A hole outside the tolerance radius yields missing and extra entries without guessing a feature identity. Overlapping nominal circles and intersecting tolerance zones are rejected. Native input units are converted by the STEP importer. The spec must use mm. The checker does not audit the original unit declaration.

Batch mode reads one directory without recursion. Each stem needs exactly one .step or .stp and one .json. Exit priority is error, unsupported, fail, pass. JSON output goes to stdout. Process trusted files only.

## Legacy effective tolerances

Each positive tolerance uses **max(requested, floor)**. Equality passes. No extra allowance is added. The floors are 1e-10 mm for XY position and diameter and 1e-9 mm³ for volume. Deltas use the shortest decimal representations of the inputs before conversion back to floating point. XY error is the Euclidean norm. These floors describe numeric comparisons, not STEP precision.

Each file report with a valid spec includes the applied values, including in batch mode. For A.json the field is

```json
{"effective_tolerances": {"position_tolerance_mm": 0.01, "diameter_tolerance_mm": 0.01, "volume_tolerance_mm3": 0.001}}
```

## Legacy coverage

- One valid solid, two flat caps normal to Z, vertical sides, full circular Z-through bores (500 is a spec limit, not a tested capacity). Both axial and circumferential splits are supported. Walls are grouped by normalized axis direction (1e-9), center at the bottom plane and radius (1e-6 mm). Merged axial intervals must span both caps without gaps larger than 1e-6 mm. Full lateral area and cap openings are checked separately. These kernel allowances do not increase design tolerances.
- Blind, stepped, sloped, partial and ambiguous bores are outside scope. Some models outside the contract may import incompletely. This is a check of the imported shape, not a complete STEP validator.
- A pass says nothing about unlisted dimensions, outline equivalence, material, manufacturability or compliance. Keep the CAD review and manufacturing sign-off.

## v0.1 中文快速开始

有效容差取用户设定值与数值下限的较大者，等于容差时通过。孔位和直径下限为 1e-10 mm，体积下限为 1e-9 mm³。清单有效时，每件 JSON 报告的 effective_tolerances 给出实际值。轴向相接和周向分割的圆柱面可合并，薄隔板、阶梯孔返回 unsupported，相交但轴线错位的对钻孔返回 fail。

多件推荐 verify-batch，单件新进程在有并发负载时曾测得约 6 秒，主要耗时在 Python 与 CAD 内核启动。GitHub Actions 已在 Linux（Python 3.12 / 3.13）远端运行并通过。可直接通过 `python -m pip install cadparts-witness` 安装包与 `cadparts` 命令；如需复现四件 CC0 对照 STEP 文件（`examples/witness/`），请克隆 GitHub 仓库后在根目录执行上方三条 `cadparts` 命令。第二条故意用 A 的验收清单检查 B1，退出码 1 表示抓到了错孔。第三条用各自配套的 JSON 回读四件 SOLIDWORKS 模型的导出文件。清单应来自设计值或独立测量。仅支持单实体、平行于 Z 轴的圆形通孔。报告中的缺孔和多孔只描述坐标差异，不推断加工原因。

[Local measurements](https://github.com/xqj0423/cad_parts/blob/main/docs/verification.md) · [Testing and contributions](https://github.com/xqj0423/cad_parts/blob/main/CONTRIBUTING.md) · [Roadmap](https://github.com/xqj0423/cad_parts/blob/main/ROADMAP.md) · [Changes](https://github.com/xqj0423/cad_parts/blob/main/CHANGELOG.md) · [MIT](https://github.com/xqj0423/cad_parts/blob/main/LICENSE)
