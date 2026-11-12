"""阶段2 阶梯轴测试：手算体积（含倒角、键槽）、校验、STEP 重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.stepped_shaft import build_stepped_shaft, keyway_removed_area

ROOT = Path(__file__).resolve().parent.parent


def test_plain_volume():
    part = build_stepped_shaft([(40, 50), (30, 60)])
    expect = math.pi * (20**2 * 50 + 15**2 * 60)
    assert part.volume == pytest.approx(expect, rel=1e-6)
    bb = part.bounding_box()
    assert bb.size.X == pytest.approx(110)
    assert bb.size.Z == pytest.approx(40)


def test_chamfer_volume():
    c = 2.0
    part = build_stepped_shaft([(40, 50), (30, 60)], chamfer=c)
    expect = (math.pi * (20**2 * 50 + 15**2 * 60)
              - math.pi * c**2 * (20 - c / 3)
              - math.pi * c**2 * (15 - c / 3))
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_keyway_volume():
    w, t, lk = 8.0, 5.0, 30.0
    part = build_stepped_shaft([(40, 50), (30, 60)],
                               keyway=dict(width=w, depth=t, length=lk, seg=1))
    a = keyway_removed_area(20, w, t)
    expect = math.pi * (20**2 * 50 + 15**2 * 60) - a * lk
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_keyway_on_second_segment_volume():
    w, t, lk = 6.0, 3.0, 40.0
    part = build_stepped_shaft([(40, 50), (30, 60)],
                               keyway=dict(width=w, depth=t, length=lk, seg=2))
    a = keyway_removed_area(15, w, t)
    expect = math.pi * (20**2 * 50 + 15**2 * 60) - a * lk
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_chamfer_plus_keyway_volume():
    c, w, t, lk = 1.5, 8.0, 5.0, 30.0
    part = build_stepped_shaft([(40, 50), (30, 60)], chamfer=c,
                               keyway=dict(width=w, depth=t, length=lk, seg=1))
    expect = (math.pi * (20**2 * 50 + 15**2 * 60)
              - math.pi * c**2 * (20 - c / 3)
              - math.pi * c**2 * (15 - c / 3)
              - keyway_removed_area(20, w, t) * lk)
    assert part.volume == pytest.approx(expect, rel=1e-6)


def test_validation_errors():
    with pytest.raises(ValueError):
        build_stepped_shaft([])
    with pytest.raises(ValueError):
        build_stepped_shaft([(0, 50)])
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, -50)])
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, 50)], chamfer=20.0)  # 倒角 >= 端部半径
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, 50)], keyway=dict(width=8, depth=5,
                                                   length=30, seg=2))
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, 50)], keyway=dict(width=8, depth=20,
                                                   length=30, seg=1))
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, 50)], keyway=dict(width=80, depth=5,
                                                   length=30, seg=1))
    with pytest.raises(ValueError):
        build_stepped_shaft([(40, 50)], keyway=dict(width=8, depth=5,
                                                   length=51, seg=1))


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_stepped_shaft([(40, 50), (30, 60)], chamfer=2,
                               keyway=dict(width=8, depth=5, length=30, seg=1))
    step = tmp_path / "shaft.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_shaft.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "shaft",
         "--seg", "40", "50", "--seg", "30", "60",
         "--chamfer", "2", "--keyway", "8", "5", "30", "1",
         "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    expect = (math.pi * (20**2 * 50 + 15**2 * 60)
              - math.pi * 4 * (20 - 2 / 3)
              - math.pi * 4 * (15 - 2 / 3)
              - keyway_removed_area(20, 8, 5) * 30)
    assert back.volume == pytest.approx(expect, rel=1e-6)


def test_cli_rejects_fractional_keyway_segment(tmp_path):
    step = tmp_path / "invalid_shaft.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "shaft",
         "--seg", "40", "50", "--seg", "30", "60",
         "--keyway", "8", "5", "30", "2.5", "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode != 0
    assert not step.exists()
