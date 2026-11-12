"""阶段3 轴套/衬套、垫圈测试：手算体积、校验、STEP 重导入、CLI。"""

import math
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import import_step

from cadparts.bushing import build_bushing, build_washer

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("build,height_name,height", [
    (build_bushing, "length", 40.0),
    (build_washer, "thickness", 2.0),
])
def test_volume_and_bbox(build, height_name, height):
    part = build(id_=20, od=30, **{height_name: height})
    expect = math.pi * (15**2 - 10**2) * height
    assert part.volume == pytest.approx(expect, rel=1e-6)
    bb = part.bounding_box()
    assert bb.size.X == pytest.approx(30)
    assert bb.size.Z == pytest.approx(height)


def test_validation_errors():
    with pytest.raises(ValueError):
        build_bushing(id_=30, od=30, length=40)
    with pytest.raises(ValueError):
        build_bushing(id_=40, od=30, length=40)
    with pytest.raises(ValueError):
        build_washer(id_=20, od=-30, thickness=2)
    with pytest.raises(ValueError):
        build_washer(id_=20, od=30, thickness=0)


@pytest.mark.parametrize("cmd,height_args,expect_vol", [
    ("bushing", ["--length", "40"], math.pi * (15**2 - 10**2) * 40),
    ("washer", ["--thickness", "2"], math.pi * (15**2 - 10**2) * 2),
])
def test_cli(tmp_path, cmd, height_args, expect_vol):
    step = tmp_path / f"{cmd}.step"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", cmd,
         "--id", "20", "--od", "30", *height_args, "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    back = import_step(str(step))
    assert back.volume == pytest.approx(expect_vol, rel=1e-6)


def test_step_reimport(tmp_path):
    from cadparts.common import export_part

    part = build_bushing(id_=20, od=30, length=40)
    step = tmp_path / "bushing.step"
    export_part(part, step)
    back = import_step(str(step))
    assert back.volume == pytest.approx(part.volume, rel=1e-6)
    assert len(back.solids()) == 1
