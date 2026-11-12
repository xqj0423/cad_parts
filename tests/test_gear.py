"""阶段4 齿轮测试：分度圆/齿顶圆/齿根圆几何核对、体积上下界、
校验、STEP 重导入、CLI。几何核对用 is_inside 探针点。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.gear import build_gear, gear_dims

ROOT = Path(__file__).resolve().parent.parent

M, Z, W, BORE = 2.0, 20, 20.0, 15.0


def _pol(r, ang_deg):
    a = math.radians(ang_deg)
    return (r * math.cos(a), r * math.sin(a), W / 2)


def test_dims():
    d, db, da, df = gear_dims(M, Z, 20)
    assert d == pytest.approx(40)
    assert da == pytest.approx(44)
    assert df == pytest.approx(35)
    assert db == pytest.approx(40 * math.cos(math.radians(20)))


def test_bbox_tip_diameter():
    part = build_gear(M, Z, W, BORE)
    bb = part.bounding_box()
    # 齿 0 在 +X 方向：X 正向最大值 = 齿顶圆半径 22；z=20 为偶数，-X 亦然
    assert bb.max.X == pytest.approx(22, abs=1e-3)
    assert bb.min.X == pytest.approx(-22, abs=1e-3)
    assert bb.size.Z == pytest.approx(W)


def test_volume_between_root_and_tip_cylinders():
    part = build_gear(M, Z, W, BORE)
    v_lo = (math.pi * (35 / 2) ** 2 - math.pi * (BORE / 2) ** 2) * W * 0.99
    v_hi = (math.pi * (44 / 2) ** 2 - math.pi * (BORE / 2) ** 2) * W
    assert v_lo < part.volume < v_hi


def test_pitch_circle_geometry():
    """分度圆核对：齿 0 在 0° 方向，分度圆处半齿角 = pi/(2z) = 4.5°。
    分度圆上齿内应为实体，齿槽中线（9°）应为空；齿根圆下均为实体。"""
    part = build_gear(M, Z, W, BORE)
    rp = 20.0
    rf, rb_ = 35 / 2, 40 * math.cos(math.radians(20)) / 2
    # 分度圆：齿内（2°）实、齿槽中线（9°）空
    assert part.is_inside(_pol(rp, 2.0))
    assert not part.is_inside(_pol(rp, 9.0))
    # 齿根与基圆之间：齿内实、齿槽空
    r_mid = (rf + rb_) / 2
    assert part.is_inside(_pol(r_mid, 2.0))
    assert not part.is_inside(_pol(r_mid, 9.0))
    # 齿根圆以下：全为实体（齿槽不切入齿根圆）
    assert part.is_inside(_pol(rf - 0.5, 9.0))


def test_odd_teeth_bbox():
    z = 21
    part = build_gear(M, z, W, BORE)
    ra = (M * z + 2 * M) / 2          # 齿顶圆半径 23
    bb = part.bounding_box()
    lo = ra * math.cos(math.pi / z)
    for v in (bb.max.X, abs(bb.min.X), bb.max.Y, abs(bb.min.Y)):
        assert lo - 1e-3 <= v <= ra + 1e-3
    assert max(bb.max.X, abs(bb.min.X)) == pytest.approx(ra, abs=1e-3)


def test_pressure_angle_variant():
    """25° 压力角也能生成，齿形仍为齿顶窄、齿根宽。"""
    part = build_gear(2.0, 20, 10.0, 15.0, pressure_angle=25.0)
    v_lo = (math.pi * 17.5**2 - math.pi * 7.5**2) * 10.0 * 0.99
    v_hi = (math.pi * 22**2 - math.pi * 7.5**2) * 10.0
    assert v_lo < part.volume < v_hi


def test_validation_errors():
    with pytest.raises(ValueError):
        build_gear(-2, 20, 10, 15)
    with pytest.raises(ValueError):
        build_gear(2, 5, 10, 15)      # 齿数 < 6
    with pytest.raises(ValueError):
        build_gear(2, 20.5, 10, 15)   # 非整数齿数
    with pytest.raises(ValueError):
        build_gear(2, 20, 0, 15)
    with pytest.raises(ValueError):
        build_gear(2, 20, 10, 40)     # 内孔 >= 齿根圆
    with pytest.raises(ValueError):
        build_gear(2, 20, 10, 15, pressure_angle=50)
    with pytest.raises(ValueError):
        build_gear(2, 6, 10, 15, pressure_angle=45)  # 齿顶退化


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_gear(M, Z, W, BORE)
    step = tmp_path / "gear.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_gear.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "gear",
         "--module", "2", "--teeth", "20", "--width", "20",
         "--bore", "15", "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    out = import_step(str(step))
    v_lo = (math.pi * 17.5**2 - math.pi * 7.5**2) * 20 * 0.99
    v_hi = (math.pi * 22**2 - math.pi * 7.5**2) * 20
    assert v_lo < out.volume < v_hi
