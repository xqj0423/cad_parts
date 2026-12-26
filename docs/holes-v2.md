# STEP Witness 0.2 · Z 轴孔的几何合同

## 输入、输出与兼容性

安装后离线运行。仅处理可信的 STEP Part 21 文件。`inspect` 独立提取几何，成功表示在识别范围内。`verify` 对照设计图或独立测量，`verify-batch` 在一个目录中按文件主名配对，允许混用两个版本。命令的 stdout 始终为单个 JSON 报告，`--explain` 另在 stderr 输出人读摘要，参数语法错误由 argparse 处理。批量优先级依次为 error 2、unsupported 3、fail 1、pass 0。请把输出文件放在输入目录外。

未带 version 的规格继续使用 0.1 的两端盖整板通孔判定、必填体积、数值下限和旧报告结构。旧版的盲孔、阶梯孔仍拒判。相交错轴仍按旧规则失败。迁移时依据图纸补充开口基准 Z、孔型、贯穿属性、方向和每级尺寸，增加深度与方向公差。不要用 inspect 结果反填验收清单。空导入按文件错误处理。CLI 串行读取期间临时移除 OCCT 流打印器并在 finally 中恢复，避免损坏文件污染 stdout。不要在线程池中调用 CLI。

### Version 2 example / 独立图样

20 mm 板，上端面 Z=20，中心 Ø6 通孔，上侧 Ø12 沉孔深 4。下面的 16 是余下小径孔壁的长度。

```json
{
  "version": 2, "frame": "part-xy", "units": "mm",
  "position_tolerance_mm": 0.05, "diameter_tolerance_mm": 0.05,
  "depth_tolerance_mm": 0.05, "angle_tolerance_deg": 0.1,
  "holes": [{
    "x": 0, "y": 0, "z": 20, "opening": "+Z",
    "through": true, "type": "counterbore",
    "stages": [{"diameter": 12, "depth": 4}, {"diameter": 6, "depth": 16}]
  }]
}
```

- 上述键全部必填。根对象可成对增加 `volume_mm3` 和 `volume_tolerance_mm3`。还可独立成对增加 `outline` 和正数 `outline_tolerance_mm`，支持简单直边多边形或整圆，见 [外轮廓规格与判据](outline.md)。未指定时 `outline_status` 为 `not_verified`，指定后可为 `pass`、`fail` 或 `unsupported`。仅接受整数版本 2。拒绝未知键、重复键、布尔数值和非有限数。数值绝对值最多 1e15。文件最多 1,000,000 字节，最多 500 个孔，空数组表示要求零孔。尺寸、体积与各公差均为正，角度公差小于 90°。相邻同径应合并。
- 导入后的零件坐标系，不做找正。长度 mm，体积 mm³。`x,y,z` 是主开口中心，轴线为经过该点、方向 [0,0,1] 的直线。opening 为开口向外法向，`+Z` 或 `-Z`。从主开口逆法向进入，stages 按遇到的孔壁顺序排列。每段 depth 是轴向长度，总深为开口至出口或平底的距离。输出 diameter 为首段直径。
- 纯圆柱孔按以下规则命名。单段贯穿 `through` 统一从 +Z 读，单段平底 `blind` 从唯一开口读。两段贯穿 `counterbore` 从大端读。多段盲孔、三段及以上通孔均为 `stepped`，贯穿时从 +Z 读。两级盲孔也能表达沉台，其类型按此约定为 stepped。分类只描述形状，不能还原钻削方向、工艺或 CAD 特征树。
- 位置为每级轴心到图样 XY 的欧氏距离和开口 Z 绝对误差，两者分别与同一位置上限比较。直径、各段深度、总深与体积是双边绝对误差，方向是非负夹角上限，Z 轴合同内只有 0° 或 180°。类型、顺序、级数、贯穿状态要求一致。等于公差通过。v2 使用原始公差，不追加内核余量。规格各段先按数值的最短十进制表示转换为 Decimal，再求总深、作差和比较。XY 距离仍使用浮点 hypot。极小设计公差不保证 STEP 本身具备相应精度。
- 按 XY 容差建立二分图。先对所有同向候选配对，再在剩余两侧建立反向候选图以诊断装反。相向盲孔只有一个实测孔时，同向要求优先占用它，另一项报告缺孔。依次锁定只剩一个选择的要求，从其余集合删除该实测孔。冲突或无唯一解拒判，可能保守拒绝部分缺孔场景。无候选和剩余实测孔分别报告 missing、extra。仅余一对时补充两点距离，仍不认定身份。候选表空间 O(nm)。
- v2 的 issues 包含零基要求、实测和级索引，feature、location、expected、actual、deviation、tolerance 和 basis。尺寸偏差为实测减要求，开口方向偏差和距离为非负值，锥角偏差保留正负号。类别、缺失、无位置的整体量等不适用字段为 null。每级输出 x、y、faces、z_min、z_max 和相对主入口轴心的 axis_drift_mm。max_axis_drift_mm 为最大漂移。各级按图样位置公差核验，后续偏心超差报 stage_position。该检验不等同于 GD&T 同轴度判定。位置上限小于 1e-6 mm 时 warnings 提示确认源精度。evidence.entry_region 与 end_regions 保留完整平面区域的面号（锥柱直接交界处记录相接圆柱的面号），entry_face 和 end_faces 仅取代表面。面号仅对当前导入有效。无法建立可靠测量时使用顶层 reason，不虚构尺寸偏差。

### 锥形沉孔 countersink

沿用根键 `"version": 2`。将上例的 holes 数组元素换成下面的对象，即可核对厚 16 mm、孔心 (40, 30)、上侧 Ø20 × 90°、底孔 Ø10 的通孔。

```json
{
  "type": "countersink", "x": 40, "y": 30, "z": 16,
  "opening": "+Z", "through": true,
  "outer_diameter_mm": 20, "angle_deg": 90,
  "stages": [{"depth": 5}, {"diameter": 10, "depth": 11}]
}
```

- 主入口始终取大端。下端开口用 `-Z` 和下端面的 Z。平底盲孔用 `through: false`，第二段只写交界至平底的长度。必须恰有两段，第一段仅写轴向锥深，第二段写圆柱直径及长度。
- `angle_deg` 是大于 0° 且小于 180° 的全角，`outer_diameter_mm` 必须大于底孔直径。两项至少指定一项，均指定时分别核验。未列出的量只测量，不反推标称值。全角与开口方向分别使用 `angle_tolerance_deg`，两个直径使用 `diameter_tolerance_mm`。两段深度及其总和分别使用 `depth_tolerance_mm`。各项均含边界。
- `inspect` 在孔对象中给出 `angle_deg`、`outer_diameter_mm`、`cone_depth_mm`、`pilot_diameter_mm`。输出首段 diameter 为口径，交界高度取首段的 z_min（+Z）或 z_max（-Z）。同口径改为 120° 时，锥深约 2.886751 mm，圆柱长约 13.113249 mm。按上例核验将报告 angle_deg 偏大 30° 和两项 stage_depth 超差，总深仍为 16 mm。
- `patch_angles_deg` 按升序保留每个解析锥面分片的全角，重复值也保留。孔级 `angle_deg` 显示最大角。图样指定全角时，逐片按十进制标称值计算偏差，绝对偏差最大的一片决定验收结果。若并列取较大角。超差时 `issues` 中的 `actual` 和带符号的 `deviation` 对应该片，因此负向超差时该片可能是最小角。归并时所有分片的有符号斜率须同向，最大值与最小值之差须小于 1e-9，否则拒判。

**开口与净空边界。** 仅验证局部沉孔几何。开口探针在端面外沿轴线偏移 1e-5 mm 处检查单点。通过不保证孔口外侧无遮挡，也不保证螺钉可实际穿入。轴向净空检查不在本版合同内。

### 核验报告中的 warnings

输入规格仍为 v2（`"version": 2`）。完成 v2 比较后，报告的 `warnings` 是联合类型数组，无警告时为 `[]`。原有文本警告以字符串表示，也可与结构化警告对象混合出现。严格按 `string[]` 解析的下游程序需适配，逐项区分字符串和对象。

对已配对的锥形沉孔，仅指定口径或仅指定全角时，`code` 为 `unverified_dimension`，`feature` 为 `countersink`，`field` 标明未核验的 `angle_deg` 或 `outer_diameter_mm`。`expected_index` 和 `measured_index` 分别是规格和实测孔的零基索引。警告不改变判定或退出码。

例如，位置公差为 1e-7 mm 且首个沉孔仅指定口径时，报告可包含以下片段。

```json
{
  "warnings": [
    "position tolerance below topology join threshold; verify source precision",
    {
      "code": "unverified_dimension",
      "feature": "countersink",
      "expected_index": 0,
      "measured_index": 0,
      "field": "angle_deg"
    }
  ]
}
```

`--explain` 在 stderr 按顺序输出两条提示，stdout 保留 JSON。

```text
WARNING position tolerance below topology join threshold; verify source precision
WARNING countersink #0 angle_deg not verified (omitted from spec)
```

## 几何判据

1. `verify.load_step` 检查首尾后用 nanocct 的 STEPControl_Reader 读取几何。即使 ReadFile 成功，仍检查 PrintCheckLoad__str 与 PrintCheckTransfer__str 的失败记录。语法、引用和转换错误返回 2，部分根未转换返回 3。使用 Compound.cast 包装 OneShape，几何验证不保留 XCAF 名称与颜色。`holes.extract` 要求单个有效正体积实体、无附加面、单壳。内核为 Open CASCADE，经 nanocct 绑定。
2. `collect` 对轴向圆柱取曲面中心与法向。径向向量与外法向点积为负时材料应位于半径外侧。沿半径两侧取样，用 `BRepClass3d_SolidClassifier.Perform/State` 验证 IN/OUT。仅有法向而探针不符时拒判。轴方向正负不影响判别。
3. `components` 通过共享拓扑边合并分割面，检查同轴同径、轴向包围范围和完整侧面积 2πrh。轴中点必须为空。共轴但不共享边的圆柱不会因为间隙很小而被合并。
4. `planar_regions` 先按共享边连接法向一致的平面，消去公共拼缝，用原始顶点连接边界，验证闭合、顶点度数及净面积。侧面内环及不可靠的重建拒判。`endpoints` 追踪水平区域内外线框。孔口为平面内环，平底为无内环的圆盘，台肩的外环接大孔、唯一内环接小孔。圆周长度、轴心、端面方向、轴心材料状态均须一致。未归属的内环只有在全由已验证外凸圆柱围成时才作为凸台根部接受。其余拒判。沿台肩连接遍历，另一端开口即贯穿，平底必须在材料一侧取到 IN。剩余孤立壁拒判。
5. 内核点分类容差 1e-7 mm，径向和端部探针偏置 1e-5 mm，拓扑尺寸连接阈值 1e-6 mm，轴偏斜分量阈值 1e-9。侧面积相对容差 1e-7、绝对容差 1e-8 mm²。孔半径或段长不大于两倍探针偏置时拒判。上述值与图纸公差独立。
6. 对解析圆锥内壁验证 Z 轴及径向材料。按共享边合并同轴、同斜率、同一半径变化规律的分片。用参考半径及带符号半角求两端半径 R、r，按 π(R+r)√(h²+(R−r)²) 检查完整侧面积。大端必须是平面内环，小端须与唯一同轴圆柱共享整圈圆边，检查圆心、半径、周长和轴心空隙。双端锥口、独立锥面、外凸锥面、锥后多级孔或圆角过渡均拒判。

## 边界

只验证可解析的局部孔形、列明尺寸、可选体积及指定的两端 XY 外环。支持直立外凸圆角和圆柱凸台，孔口环面圆角、斜面、其他锥孔、钻尖、非 Z 圆柱、自由曲面、侧孔、分支、封闭壳、非圆内环和部分分割端面可能整件拒判。离散探针不能证明任意尺度的连续材料，极薄壁、窄间隙、异常裁剪、参数中点落在裁剪域外时需要人工复核。不能保证发现 STEP 读取器丢弃的实体或所有文件语法错误。不要据此批准完整三维轮廓、GD&T、材料、工艺或整件等价。
