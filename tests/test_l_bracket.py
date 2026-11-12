"""阶段6 L形支架测试：手算体积（含圆角、孔阵列）、校验、重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.l_bracket import build_l_bracket

ROOT = Path(__file__).resolve().parent.parent

P = dict(length=80, width=50, thickness=8, height=60,
         holes=dict(nx=2, ny=2, hole_d=6.6, sx=30, sy=30), fillet_r=6.0)


def _expect(p):
    v = p["width"] * p["thickness"] * (p["length"] + p["height"] - p["thickness"])
    v += p["width"] * p["fillet_r"] ** 2 * (1 - math.pi / 4)
    v -= (p["holes"]["nx"] * p["holes"]["ny"] * math.pi
          * (p["holes"]["hole_d"] / 2) ** 2 * p["thickness"])
    return v


def test_volume_all_features():
    part = build_l_bracket(**P)
    assert part.volume == pytest.approx(_expect(P), rel=1e-6)
    bb = part.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((80, 50, 60))


def test_volume_plain():
    p = dict(length=80, width=50, thickness=8, height=60)
    part = build_l_bracket(**p)
    assert part.volume == pytest.approx(
        50 * 8 * (80 + 60 - 8), rel=1e-6)


def test_default_height_equals_length():
    part = build_l_bracket(length=40, width=30, thickness=5)
    bb = part.bounding_box()
    assert (bb.size.X, bb.size.Y, bb.size.Z) == pytest.approx((40, 30, 40))
    assert part.volume == pytest.approx(30 * 5 * (40 + 40 - 5), rel=1e-6)


def test_validation_errors():
    with pytest.raises(ValueError):
        build_l_bracket(length=80, width=50, thickness=80)  # 板厚 >= 长
    with pytest.raises(ValueError):
        build_l_bracket(**dict(P, fillet_r=55))             # 圆角超出可用区
    with pytest.raises(ValueError):
        build_l_bracket(**dict(P, holes=dict(nx=2, ny=2, hole_d=6.6,
                                             sx=5, sy=30)))   # 孔重叠
    with pytest.raises(ValueError):
        build_l_bracket(**dict(P, holes=dict(nx=2, ny=2, hole_d=6.6,
                                             sx=30, sy=60)))  # 孔越界
    with pytest.raises(ValueError):
        build_l_bracket(length=20, width=50, thickness=8, height=60,
                        holes=dict(nx=1, ny=1, hole_d=6.6, sx=0, sy=0))
        # 孔心 10，孔边 6.7 < 板厚 8，侵入立板下方
    with pytest.raises(ValueError):
        build_l_bracket(**dict(P, holes=dict(nx=1.5, ny=2, hole_d=6.6,
                                             sx=30, sy=30)))


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_l_bracket(**P)
    step = tmp_path / "lbracket.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1


def test_cli(tmp_path):
    step = tmp_path / "cli_lbracket.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "lbracket",
         "--length", "80", "--width", "50", "--thickness", "8",
         "--height", "60", "--holes", "2", "2", "6.6", "30", "30",
         "--fillet", "6", "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    assert back.volume == pytest.approx(_expect(P), rel=1e-6)
