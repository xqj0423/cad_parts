"""阶段8 简化六角头螺栓/螺母测试：手算体积、校验、探针点、重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.hex_fastener import build_hex_bolt, build_hex_nut, hex_area

ROOT = Path(__file__).resolve().parent.parent


def test_bolt_volume_and_bbox():
    d, s, k, L = 10.0, 17.0, 6.4, 40.0
    part = build_hex_bolt(d, s, k, L)
    expect = hex_area(s) * k + math.pi * (d / 2) ** 2 * L
    assert part.volume == pytest.approx(expect, rel=1e-6)
    bb = part.bounding_box()
    assert bb.size.Z == pytest.approx(k + L)
    assert bb.size.Y == pytest.approx(s)          # 对边距沿 Y
    assert bb.size.X == pytest.approx(2 * s / math.sqrt(3))  # 对角距沿 X


def test_nut_volume_and_bbox():
    d, s, m = 10.0, 17.0, 8.0
    part = build_hex_nut(d, s, m)
    expect = (hex_area(s) - math.pi * (d / 2) ** 2) * m
    assert part.volume == pytest.approx(expect, rel=1e-6)
    bb = part.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx(
        (2 * s / math.sqrt(3), s, m))


def test_probe_points():
    bolt = build_hex_bolt(10.0, 17.0, 6.4, 40.0)
    assert bolt.is_inside((0, 0, 3))       # 头部
    assert bolt.is_inside((0, 0, 30))      # 杆
    assert not bolt.is_inside((0, 8.8, 3))  # 对边距之外（半宽 8.5，沿 Y 平边方向）
    assert not bolt.is_inside((0, 0, 47))   # 杆端之外（k+L=46.4）
    nut = build_hex_nut(10.0, 17.0, 8.0)
    assert nut.is_inside((0, 7, 4))        # 壁内（孔半径 5 < 7 < 半宽 8.5）
    assert not nut.is_inside((0, 0, 4))    # 孔内为空
    assert not nut.is_inside((0, 9.0, 4))  # 对边距之外


def test_validation_errors():
    with pytest.raises(ValueError):
        build_hex_bolt(18, 17, 6.4, 40)   # d >= s
    with pytest.raises(ValueError):
        build_hex_bolt(10, 17, 0, 40)     # k 非正
    with pytest.raises(ValueError):
        build_hex_bolt(10, -17, 6.4, 40)
    with pytest.raises(ValueError):
        build_hex_nut(17, 17, 8)          # d >= s
    with pytest.raises(ValueError):
        build_hex_nut(10, 17, -8)
    with pytest.raises(ValueError):
        build_hex_bolt(10, float("nan"), 6.4, 40)


@pytest.mark.parametrize("cmd,extra,step_name", [
    ("bolt", ["--d", "10", "--s", "17", "--k", "6.4", "--L", "40"], "bolt.step"),
    ("nut", ["--d", "10", "--s", "17", "--m", "8"], "nut.step"),
])
def test_cli(tmp_path, cmd, extra, step_name):
    step = tmp_path / step_name
    r = subprocess.run([sys.executable, "-m", "cadparts", cmd, *extra,
                        "--step", str(step)],
                       cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    assert len(back.solids()) == 1


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_hex_bolt(10.0, 17.0, 6.4, 40.0)
    step = tmp_path / "bolt.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1
