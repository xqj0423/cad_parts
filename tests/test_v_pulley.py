"""阶段5 V带轮测试：Pappus 手算体积、校验、STEP 重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.v_pulley import build_vpulley, groove_ring_volume

ROOT = Path(__file__).resolve().parent.parent

P = dict(rim_od=100, width=40, bore=20, grooves=3, groove_top_width=10,
         groove_depth=8, groove_angle=34.0, pitch=13,
         hub_d=60, hub_length=10)


def _expect_volume(p):
    apex = p["groove_top_width"] - 2 * p["groove_depth"] * math.tan(
        math.radians(p["groove_angle"] / 2))
    has_hub = p.get("hub_d") and p.get("hub_length")
    total_h = p["width"] + (p["hub_length"] if has_hub else 0)
    v = (math.pi * (p["rim_od"] / 2) ** 2 * p["width"]
         + (math.pi * (p["hub_d"] / 2) ** 2 * p["hub_length"] if has_hub else 0)
         - math.pi * (p["bore"] / 2) ** 2 * total_h
         - p["grooves"] * groove_ring_volume(p["rim_od"], p["groove_top_width"],
                                             p["groove_depth"],
                                             p["groove_angle"]))
    return v


def test_volume_with_hub():
    part = build_vpulley(**P)
    assert part.volume == pytest.approx(_expect_volume(P), rel=1e-6)
    bb = part.bounding_box()
    assert bb.size.X == pytest.approx(100)
    assert bb.size.Z == pytest.approx(50)   # 40 轮缘 + 10 轮毂


def test_volume_without_hub():
    p = dict(P, hub_d=0, hub_length=0)
    part = build_vpulley(**p)
    assert part.volume == pytest.approx(_expect_volume(p), rel=1e-6)
    assert part.bounding_box().size.Z == pytest.approx(40)


def test_groove_ring_volume_pappus():
    """单槽环体积与数值积分核对：V = π ∫ 2r·w(r) dr。"""
    import numpy as np
    rim_od, bw, gd, ga = 100.0, 10.0, 8.0, 34.0
    half = math.tan(math.radians(ga / 2))
    rs = np.linspace(rim_od / 2 - gd, rim_od / 2, 200001)
    ws = bw - 2 * (rim_od / 2 - rs) * half
    num_v = math.pi * np.trapezoid(2 * rs * ws, rs)
    assert groove_ring_volume(rim_od, bw, gd, ga) == pytest.approx(num_v, rel=1e-6)


def test_validation_errors():
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, grooves=0))
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, grooves=2.5))
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, groove_depth=17))       # 槽底宽度 < 0
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, pitch=20))              # 槽组总宽 > 轮宽
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, pitch=10))              # 槽距 = 槽顶宽
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, bore=90))               # 槽底半径 < 轴孔半径
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, hub_d=60, hub_length=0))  # 轮毂参数不全
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, hub_d=110, hub_length=10))  # 轮毂 > 轮缘
    with pytest.raises(ValueError):
        build_vpulley(**dict(P, hub_d=15, hub_length=10))   # 轮毂 < 轴孔


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_vpulley(**P)
    step = tmp_path / "vpulley.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_vpulley.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "vpulley",
         "--rim-od", "100", "--width", "40", "--bore", "20",
         "--grooves", "3", "--groove-top-width", "10",
         "--groove-depth", "8", "--groove-angle", "34",
         "--pitch", "13", "--hub-d", "60", "--hub-length", "10",
         "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    assert back.volume == pytest.approx(_expect_volume(P), rel=1e-6)
