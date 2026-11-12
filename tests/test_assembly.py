"""阶段9 装配测试：位置不干涉（布尔求交）、重导入、CLI。"""

import itertools
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.assembly import build_assembly

ROOT = Path(__file__).resolve().parent.parent


def test_no_interference():
    """任意两零件布尔求交体积为 0（各配合有 0.1~0.2 mm 间隙）。"""
    _, located = build_assembly()
    for a_name, b_name in itertools.combinations(located, 2):
        inter = located[a_name] & located[b_name]
        assert inter.volume == pytest.approx(0.0, abs=1e-6), \
            f"{a_name} 与 {b_name} 干涉"


def test_bounding_box():
    from cadparts.assembly import AXIS_Z, GEAR, HOUSING, SHAFT, SHAFT_X
    from cadparts.gear import build_gear

    compound, located = build_assembly()
    bb = compound.bounding_box()
    # X 方向由底板（x=-底板长/2=-50）和轴末端（SHAFT_X+总长=120）决定
    shaft_len = sum(l for _, l in SHAFT["segments"])
    assert bb.size.X == pytest.approx(
        SHAFT_X + shaft_len + HOUSING["base_length"] / 2)
    # Y/Z 方向由齿轮决定：Rot(0,90,0) 把齿轮局部 Y→世界 Y、局部 X→世界 Z
    gear_local = build_gear(**GEAR).bounding_box()
    assert bb.size.Y == pytest.approx(gear_local.size.Y)
    assert bb.size.Z == pytest.approx(gear_local.size.X)
    assert bb.min.Z == pytest.approx(AXIS_Z - gear_local.size.X / 2)


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    compound, located = build_assembly()
    step = tmp_path / "assembly.step"
    export_part(compound, step)
    back = import_step(str(step))
    assert len(back.solids()) == 4
    expect_total = sum(p.volume for p in located.values())
    assert back.volume == pytest.approx(expect_total, rel=1e-6)


def test_cli(tmp_path):
    step = tmp_path / "cli_assembly.step"
    r = subprocess.run([sys.executable, "-m", "cadparts", "assembly",
                        "--step", str(step)],
                       cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "4 个零件" in r.stdout
    back = import_step(str(step))
    assert len(back.solids()) == 4
