"""阶段12 批量生成测试：CSV/JSON 读入、逐行导出、错误带行号。"""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.batch import load_rows
from cadparts.bearing_housing import build_bearing_housing
from cadparts.flange import build_flange

ROOT = Path(__file__).resolve().parent.parent


def test_load_rows_csv(tmp_path):
    csv_file = tmp_path / "rows.csv"
    csv_file.write_text(
        "name,od,bore,thickness,bolt_circle,hole_count,hole_d\n"
        "f_small,80,20,8,60,4,8\n"
        "f_big,100,30,10,70,6,9\n", encoding="utf-8")
    rows = load_rows(csv_file)
    assert rows[0][0] == "f_small"
    assert rows[0][1] == dict(od=80.0, bore=20.0, thickness=8.0,
                              bolt_circle=60.0, hole_count=4, hole_d=8.0)
    assert rows[1][0] == "f_big"
    assert rows[1][1]["od"] == 100.0 and rows[1][1]["hole_count"] == 6


def test_load_rows_json(tmp_path):
    json_file = tmp_path / "rows.json"
    json_file.write_text(json.dumps([
        {"name": "s1", "segments": [[20, 40], [30, 25]], "chamfer": 1.0},
    ]), encoding="utf-8")
    rows = load_rows(json_file)
    assert rows[0][0] == "s1"
    assert rows[0][1]["segments"] == [[20, 40], [30, 25]]


def test_load_rows_bad_suffix(tmp_path):
    bad = tmp_path / "rows.txt"
    bad.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rows(bad)


def test_batch_csv_cli(tmp_path):
    params = tmp_path / "rows.csv"
    params.write_text(
        "name,od,bore,thickness,bolt_circle,hole_count,hole_d\n"
        "f_small,80,20,8,60,4,8\n"
        "f_big,100,30,10,70,6,9\n", encoding="utf-8")
    outdir = tmp_path / "out"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "flange",
         "--params", str(params), "--outdir", str(outdir), "--stl"],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    expect = [
        build_flange(od=80, bore=20, thickness=8, bolt_circle=60,
                     hole_count=4, hole_d=8).volume,
        build_flange(od=100, bore=30, thickness=10, bolt_circle=70,
                     hole_count=6, hole_d=9).volume,
    ]
    for i, vol in enumerate(expect, 1):
        name = ("f_small", "f_big")[i - 1]
        back = import_step(str(outdir / f"{name}.step"))
        assert back.volume == pytest.approx(vol, rel=1e-6)
        assert (outdir / f"{name}.stl").exists()
    assert "共生成 2 个 flange" in r.stdout


def test_batch_json_shaft_cli(tmp_path):
    params = tmp_path / "rows.json"
    params.write_text(json.dumps([
        {"segments": [[20, 40], [30, 25]], "chamfer": 1.0},
        {"segments": [[15, 60]]},
    ]), encoding="utf-8")
    outdir = tmp_path / "out"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "shaft",
         "--params", str(params), "--outdir", str(outdir)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    v1 = import_step(str(outdir / "shaft_001.step")).volume
    c = 1.0
    # 倒角体积公式与阶段2 测试一致：每端去掉 π c^2 (r - c/3)
    expect1 = (math.pi * (10**2 * 40 + 15**2 * 25)
               - math.pi * c**2 * (10 - c / 3)
               - math.pi * c**2 * (15 - c / 3))
    assert v1 == pytest.approx(expect1, rel=1e-6)
    v2 = import_step(str(outdir / "shaft_002.step")).volume
    assert v2 == pytest.approx(math.pi * 7.5**2 * 60, rel=1e-6)


def test_batch_row_error_has_row_number(tmp_path):
    params = tmp_path / "rows.csv"
    params.write_text(
        "od,bore,thickness,bolt_circle,hole_count,hole_d\n"
        "80,20,8,60,4,8\n"
        "100,30,10,70,6,99\n", encoding="utf-8")  # 第2行孔径 99 越界
    outdir = tmp_path / "out"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "flange",
         "--params", str(params), "--outdir", str(outdir)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 1
    assert "第 2 行" in r.stderr


def test_batch_unknown_part_and_keys(tmp_path):
    params = tmp_path / "rows.csv"
    params.write_text("od,bore\n10,5\n", encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "nope",
         "--params", str(params), "--outdir", str(tmp_path / "o")],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 1
    assert "可选" in r.stderr

    params.write_text("od,bore,thickness,foo\n10,5,2,1\n", encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "bushing",
         "--params", str(params), "--outdir", str(tmp_path / "o")],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 1
    assert "未知参数" in r.stderr


def test_batch_json_bearing(tmp_path):
    """多参数零件（轴承座）走 JSON 批量。"""
    params = tmp_path / "rows.json"
    params.write_text(json.dumps([
        {"name": "bh", "base_length": 100, "base_width": 60,
         "base_thickness": 10, "boss_od": 40, "boss_height": 30,
         "bore_d": 20, "mount_hole_d": 9, "mount_inset": 10},
    ]), encoding="utf-8")
    outdir = tmp_path / "out"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "batch", "--part", "bearing",
         "--params", str(params), "--outdir", str(outdir)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    expect = build_bearing_housing(base_length=100, base_width=60,
                                   base_thickness=10, boss_od=40,
                                   boss_height=30, bore_d=20,
                                   mount_hole_d=9, mount_inset=10).volume
    back = import_step(str(outdir / "bh.step"))
    assert back.volume == pytest.approx(expect, rel=1e-6)
