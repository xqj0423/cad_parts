"""阶段13 shaft_calc 衔接测试：真实 results.md 解析、分段规则、体积、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.shaft_import import parse_shaft_calc_segments

ROOT = Path(__file__).resolve().parent.parent
REAL_REPORT = ROOT.parent / "shaft_calc" / "examples" / "results.md"

# 摘自 results.md 实例4/5/6 的格式样例（含 d 与 l/L 的各种排布）
FORMAT_SAMPLE = """\
## 实例2：危险截面弯扭合成强度校核（M=200000 N·mm，T=100000 N·mm，d=45 mm，单向运转 α=0.6，材料 45 调质）
（只有直径没有长度，应跳过）

## 实例4：扭转刚度校核（T=100000 N·mm，轴段长 l=500 mm，d=40 mm，许用 [φ]=0.5 °/m）
φ = T·l/(G·Ip) = 0.1425 °（全轴段），即 0.2850 °/m

## 实例5：简支轴弯曲刚度校核（L=400 mm，d=30 mm，载荷 1000 N@150 mm 与 800 N@300 mm；[y]=0.12 mm，[θ]=0.001 rad）
等截面简支轴（d=30 mm，E=210000 MPa）：
跨距 L=400 mm；反力 RA=825.0 N，RB=975.0 N

## 实例6：同实例5 载荷，轴径加大到 d=40 mm 后的弯曲刚度校核（[y]=0.2 mm，[θ]=0.001 rad）
等截面简支轴（d=40 mm，E=210000 MPa）：
跨距 L=400 mm；反力 RA=825.0 N，RB=975.0 N
"""


def test_parse_format_sample():
    """实例2 只有 d 被跳过；4/5/6 按顺序各出一段。"""
    assert parse_shaft_calc_segments(FORMAT_SAMPLE) == [
        (40.0, 500.0), (30.0, 400.0), (40.0, 400.0)]


@pytest.mark.skipif(not REAL_REPORT.exists(),
                    reason="shaft_calc 示例输出不存在（只读依赖）")
def test_parse_real_results_md():
    assert parse_shaft_calc_segments(
        REAL_REPORT.read_text(encoding="utf-8")) == [
        (40.0, 500.0), (30.0, 400.0), (40.0, 400.0)]


def test_build_volume():
    from cadparts.shaft_import import build_shaft_from_shaft_calc

    part, segments = build_shaft_from_shaft_calc(FORMAT_SAMPLE)
    expect = math.pi * (20**2 * 500 + 15**2 * 400 + 20**2 * 400)
    assert segments == [(40.0, 500.0), (30.0, 400.0), (40.0, 400.0)]
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_no_segments_raises():
    with pytest.raises(ValueError):
        parse_shaft_calc_segments("没有任何实例\n只有普通文字 d≥31.20 mm")


@pytest.mark.skipif(not REAL_REPORT.exists(),
                    reason="shaft_calc 示例输出不存在（只读依赖）")
def test_cli(tmp_path):
    step = tmp_path / "shaft_from_calc.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "from-shaft-calc",
         "--report", str(REAL_REPORT), "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "3 段" in r.stdout
    back = import_step(str(step))
    expect = math.pi * (20**2 * 500 + 15**2 * 400 + 20**2 * 400)
    assert back.volume == pytest.approx(expect, rel=1e-6)


@pytest.mark.skipif(not REAL_REPORT.exists(),
                    reason="shaft_calc 示例输出不存在（只读依赖）")
def test_cli_with_stl(tmp_path):
    step = tmp_path / "shaft_from_calc.step"
    stl = tmp_path / "shaft_from_calc.stl"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "from-shaft-calc",
         "--report", str(REAL_REPORT), "--step", str(step), "--stl", str(stl)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert stl.exists() and stl.stat().st_size > 0
