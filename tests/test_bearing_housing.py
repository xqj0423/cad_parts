"""阶段7 轴承座测试：斯坦纳体积手算、校验、探针点、重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.bearing_housing import bore_intersect_volume, build_bearing_housing

ROOT = Path(__file__).resolve().parent.parent

P = dict(base_length=100, base_width=60, base_thickness=10, boss_od=40,
         boss_height=30, bore_d=20, mount_hole_d=9, mount_inset=10)


def _expect(p):
    v = (p["base_length"] * p["base_width"] * p["base_thickness"]
         + math.pi * (p["boss_od"] / 2) ** 2 * p["boss_height"]
         - bore_intersect_volume(p["boss_od"], p["bore_d"])
         - 4 * math.pi * (p["mount_hole_d"] / 2) ** 2 * p["base_thickness"])
    return v


def test_volume():
    part = build_bearing_housing(**P)
    assert part.volume == pytest.approx(_expect(P), rel=1e-6)
    bb = part.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((100, 60, 40))


def test_probe_points():
    part = build_bearing_housing(**P)
    # 座孔内为空
    for x in (-10, 0, 10):
        assert not part.is_inside((x, 0, 25))
    # 凸台壁内为实
    assert part.is_inside((0, 15, 25))
    # 底板内为实
    assert part.is_inside((30, 20, 5))
    # 安装孔内为空
    assert not part.is_inside((-40, 20, 5))
    # 凸台顶面以下、座孔以上为实
    assert part.is_inside((0, 0, 38))


def test_bore_intersect_volume_steinmetz():
    """r = R 时退化为标准斯坦纳体 16R^3/3。"""
    R = 20.0
    assert bore_intersect_volume(2 * R, 2 * R) == pytest.approx(16 * R**3 / 3)


def test_validation_errors():
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, boss_od=70))     # 凸台 > 底板宽
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, bore_d=45))      # 座孔 >= 凸台外径
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, bore_d=34))      # 孔半径 > 凸台高一半
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, mount_inset=4))  # 边距 < 孔半径
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, mount_inset=30))
        # 孔位 (20,0)：距中心 20 < 20+4.5，离凸台过近
    with pytest.raises(ValueError):
        build_bearing_housing(**dict(P, base_thickness=0))


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_bearing_housing(**P)
    step = tmp_path / "bearing.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_bearing.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "bearing",
         "--base", "100", "60", "10", "--boss", "40", "30",
         "--bore", "20", "--mount-hole", "9", "10", "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    assert back.volume == pytest.approx(_expect(P), rel=1e-6)
