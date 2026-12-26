# 从机械剖视图读懂 STEP Witness

先画一个轴向剖面。实体用斜线表示，孔内留白。想一想，图上两条平行线是外轴的轮廓，还是内孔的轮廓？只知道直径无法回答这个问题。

## 各阶段阅读路线

| 阶段 | 机械问题与知识 | API、决策与失效条件 | 从这里读 |
|---|---|---|---|
| 0 | 等体积零件能否装配？先核孔距 | import_step 和 volume 可筛尺寸，移孔不改变体积 | verify.py 的 _walls，test_verify.py |
| 1 | 用基准面、轴向剖面和分段标注表达设计 | Box、Cylinder 和布尔差构造实物，独立写图样。后一次切除可能吞掉前一级 | scripts/hole_cases.py 的 cases |
| 2 | 识别凸台、台肩与隔壁 | Face.normal_at、共享 Edge、BRepClass3d_SolidClassifier 相互复核。圆角改变面类型，中心探针也可能落在材料边界 | holes.py 的 collect → endpoints → extract |
| 3 | 一张图纸上的孔只允许验收一次 | 对已测坐标建立候选关系，不再调用内核。容差区交叠时可能无唯一解 | spec_v2.py 的 associate 和 compare |
| 4 | 复核错件和等价件 | export_step 后用 STEPControl_Reader 回读，检查实际拆面。相同内核可能共享误差 | tests/test_holes_v2.py，scripts/score_holes.py |
| 5 | 传递公差、方向和证据 | 把数值和面序号写入 JSON，重新导出后序号可能变化 | examples/v2/C1.json，holes-v2.md |
| 6 | 工程交付能否稳定接入其他程序 | 子进程检查退出码和 JSON。Message.DefaultMessenger_s 管理本进程诊断流，避免并发更改 | verify.py 的 kernel_output，test_process |

## 一道容易漏掉的方孔

画一个外方框和一个内方框，再用中线把两个框一起切成左右半块。每个半块都只有一条凹进去的外轮廓，单独统计内环会得到零。打开 `holes.py` 的 `planar_regions`，观察哪些边被两个平面共享，哪些边只出现一次。消掉拼缝后，应重新得到一条外圈和一条内圈。用 `tests/test_review_regressions.py` 的 window、notch 和 split_bore 三例对照。方孔需要拒判，外缘缺口仍属于外轮廓，分割的圆孔应恢复为一个孔。

## B-Rep 的层次

Solid 是实体，Shell 是包围材料的面壳。Face 是裁剪后的有向曲面，底层无限圆柱面只给半径和轴。Wire 是边界环，Edge 是有起止范围的曲线，Vertex 是拓扑顶点。同一条边可被相邻面反向使用。一个孔可能被导出为两个半圆柱面，也可能沿高度切成几段。按面数计孔会重复。

### 最小实验

在仓库根目录、已安装依赖的 Python 中运行。

```python
from build123d import GeomType, import_step

model = import_step("examples/v2/C1.step")
for f in model.faces().filter_by(GeomType.CYLINDER):
    a = f.axis_of_rotation.position
    p, n = f.center(), f.normal_at()
    dot = (p.X-a.X)*n.X + (p.Y-a.Y)*n.Y
    print(f.radius, f.bounding_box().size.Z, "内壁候选" if dot < 0 else "外壁候选")
```

剖面中沿 +X 看半径。右侧孔壁的实体外法向指向孔内，点积为负。外轴的法向指向空气，点积为正。再沿半径的两侧用材料探针验证，内孔小半径一侧应为 OUT、大半径一侧应为 IN。曲面参数方向可以反转，实际材料位置仍有物理意义。

### 盲孔与阶梯孔

打开 examples/v2/B1.json。上表面 Z=20，向下到 Z=12 的平底，所以深度为 |20−12|=8 mm。探针在底面下方要碰到材料。若另一个孔从下方开到 11.999，两孔之间仍有 0.001 mm 隔壁。把同轴投影直接拼起来会错误地报告贯穿。

再看 C1，上段 Ø12 从 20 到 16，下段 Ø6 从 16 到 0。Z=16 处的环面是平面台肩，外圈邻接大孔壁，内圈邻接小孔壁。孔深为 4+16=20。台肩中央仍然是空的。沿邻接关系继续走即可处理三级孔。若台肩没有共享圆边，须检查偏心、封闭或未连接的可能性。

## 五道独立练习

1. **面类型统计**。为输入文件输出面类型直方图。提示：遍历 faces。验收：C1 的两个圆柱面和两端平面、侧面、台肩都被计入，总数与导入结果一致。
2. **凸台实验**。自建一件同时带凸台和孔的零件，显示法向及内外取样。提示：用径向单位向量。验收：翻转模型后两个候选的内外类别不变，边界点单列。
3. **薄壁测量**。输出相向盲孔间最薄轴向壁厚。提示：先确认端面角色。验收：W0 与 W2 分别读出 0.001、1 mm，遇到通孔不输出虚假厚度。
4. **剖面尺寸链**。从测量报告生成带累计深度的文字剖面。提示：区分开口符号与读图方向。验收：S1 累计深度为 3、8、20 mm，C5 从下方读。
5. **匹配审计器**。展示候选边和消除过程。提示：保留每一步的可选集合。验收：打乱实测顺序不改变结论，强制匹配样例正确分配，U6 不随意选孔。
