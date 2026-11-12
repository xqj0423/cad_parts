"""阶段10 质量属性报告测试：手算质量/质心、JSON 输出、CLI。"""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from cadparts.common import export_part
from cadparts.flange import build_flange
from cadparts.mass_props import mass_report

ROOT = Path(__file__).resolve().parent.parent

FLANGE = dict(od=100, bore=30, thickness=10, bolt_circle=70,
              hole_count=6, hole_d=9)


@pytest.fixture
def flange_step(tmp_path):
    part = build_flange(**FLANGE)
    step = tmp_path / "flange.step"
    export_part(part, step)
    return part, step


def test_report_symmetric_flange():
    part = build_flange(**FLANGE)
    report = mass_report(part, 7.85)
    expect_v = (math.pi * (50**2 - 15**2)
                - 6 * math.pi * 4.5**2) * 10
    assert report["volume_mm3"] == pytest.approx(expect_v, rel=1e-6)
    assert report["mass_g"] == pytest.approx(expect_v * 7.85 / 1000, rel=1e-6)
    assert report["mass_kg"] == pytest.approx(report["mass_g"] / 1000)
    # 全轴对称件质心在轴线上、半厚处
    assert report["centroid_mm"] == pytest.approx([0.0, 0.0, 5.0], abs=1e-6)


def test_density_validation():
    part = build_flange(**FLANGE)
    for bad in (0, -7.85, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            mass_report(part, bad)


def test_cli_with_json(flange_step, tmp_path):
    part, step = flange_step
    out_json = tmp_path / "report.json"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "mass", "--step", str(step),
         "--density", "7.85", "--json", str(out_json)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["volume_mm3"] == pytest.approx(part.volume, rel=1e-6)
    assert report["density_g_cm3"] == 7.85
    assert report["mass_kg"] == pytest.approx(
        part.volume * 7.85 / 1e6, rel=1e-6)
    # 打印内容与 JSON 一致（质量行）
    mass_line = [ln for ln in r.stdout.splitlines() if "质量" in ln][0]
    assert f"{report['mass_g']:.3f} g" in mass_line


def test_cli_without_json(flange_step):
    _, step = flange_step
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "mass", "--step", str(step),
         "--density", "2.7"],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "质心" in r.stdout


def test_report_translated_box(tmp_path):
    """质心随零件实际位置移动（装配/STEP 坐标系一致性）。"""
    from build123d import Align, Box, Pos

    box = Pos(10, -5, 2) * Box(4, 2, 2,
                               align=(Align.CENTER,) * 3)
    report = mass_report(box, 1.0)
    assert report["centroid_mm"] == pytest.approx([10.0, -5.0, 2.0], abs=1e-9)
    assert report["mass_g"] == pytest.approx(16.0 * 1.0 / 1000, rel=1e-6)


def test_report_assembly_mass_is_sum(tmp_path):
    """多实体 STEP：质量等于各零件质量之和（同一密度）。"""
    from build123d import import_step

    from cadparts.assembly import build_assembly
    from cadparts.common import export_part

    compound, located = build_assembly()
    step = tmp_path / "assembly.step"
    export_part(compound, step)
    report = mass_report(import_step(str(step)), 7.85)
    expect = sum(p.volume for p in located.values()) * 7.85 / 1000
    assert report["mass_g"] == pytest.approx(expect, rel=1e-6)
