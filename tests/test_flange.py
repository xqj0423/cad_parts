"""阶段1 法兰盘测试：手算体积、参数校验、STEP 重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.flange import build_flange

ROOT = Path(__file__).resolve().parent.parent


def test_volume_hand_calc():
    part = build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                        hole_count=6, hole_d=8)
    expect = (math.pi * (50**2 - 15**2) - 6 * math.pi * 4**2) * 10
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_single_hole_ok():
    part = build_flange(od=100, bore=30, thickness=10, bolt_circle=40,
                        hole_count=1, hole_d=8)
    expect = (math.pi * (50**2 - 15**2) - math.pi * 4**2) * 10
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_bbox():
    part = build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                        hole_count=6, hole_d=8)
    bb = part.bounding_box()
    assert bb.size.X == pytest.approx(100)
    assert bb.size.Y == pytest.approx(100)
    assert bb.size.Z == pytest.approx(10)


def test_hole_out_of_bounds_rejected():
    # 分布圆 96：48 + 4 = 52 > 外径半径 50
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=10, bolt_circle=96,
                     hole_count=6, hole_d=8)
    # 分布圆 38：19 - 4 = 15 = 内孔半径，与内孔相切
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=10, bolt_circle=38,
                     hole_count=6, hole_d=8)


def test_hole_overlap_rejected():
    # 相邻孔中心弦距 = 80*sin(30°) = 40 < 孔径 45
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                     hole_count=6, hole_d=45)


def test_bore_not_smaller_rejected():
    with pytest.raises(ValueError):
        build_flange(od=30, bore=30, thickness=10, bolt_circle=20,
                     hole_count=4, hole_d=5)
    with pytest.raises(ValueError):
        build_flange(od=30, bore=40, thickness=10, bolt_circle=20,
                     hole_count=4, hole_d=5)


def test_bad_params_rejected():
    with pytest.raises(ValueError):
        build_flange(od=-100, bore=30, thickness=10, bolt_circle=80,
                     hole_count=6, hole_d=8)
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=0, bolt_circle=80,
                     hole_count=6, hole_d=8)
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                     hole_count=6.5, hole_d=8)
    with pytest.raises(ValueError):
        build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                     hole_count=0, hole_d=8)


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_flange(od=100, bore=30, thickness=10, bolt_circle=80,
                        hole_count=6, hole_d=8)
    step = tmp_path / "flange.step"
    stl = tmp_path / "flange.stl"
    export_part(part, step, stl)
    assert step.exists() and stl.exists()
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_flange.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "flange",
         "--od", "100", "--bore", "30", "--thickness", "10",
         "--bolt-circle", "80", "--hole-count", "6", "--hole-d", "8",
         "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert step.exists()
    back = import_step(str(step))
    expect = (math.pi * (50**2 - 15**2) - 6 * math.pi * 4**2) * 10
    assert back.volume == pytest.approx(expect, rel=1e-6)


def test_cli_rejects_bad_params(tmp_path):
    step = tmp_path / "bad.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "flange",
         "--od", "100", "--bore", "30", "--thickness", "10",
         "--bolt-circle", "96", "--hole-count", "6", "--hole-d", "8",
         "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 1
    assert "参数错误" in r.stderr
    assert not step.exists()
