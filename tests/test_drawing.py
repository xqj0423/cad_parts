"""阶段11 二维投影出图测试：投影方向核对、SVG/DXF 产物、CLI。"""

import subprocess
import sys
from pathlib import Path

import pytest
from build123d import Align, Box, Pos

from cadparts.common import export_part
from cadparts.drawing import project_views, view_extent, write_dxf, write_view_svg

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def offcenter_box():
    """偏离原点的长方体 20(x)×10(y)×30(z)。"""
    return Pos(50, 0, 100) * Box(20, 10, 30,
                                 align=(Align.CENTER,) * 3)


def test_projection_directions(offcenter_box):
    views = project_views(offcenter_box)
    # 主视图：view 宽 = 零件 X，view 高 = 零件 Z
    assert view_extent(views["front"]) == pytest.approx((20, 30))
    # 俯视图：view 宽 = 零件 X，view 高 = 零件 Y
    assert view_extent(views["top"]) == pytest.approx((20, 10))


def test_svg_and_dxf_files(offcenter_box, tmp_path):
    views = project_views(offcenter_box)
    svg = tmp_path / "box_front.svg"
    write_view_svg(views["front"], svg)
    text = svg.read_text(encoding="utf-8")
    assert "<svg" in text and "<line" in text  # build123d 导出的边是 line 元素

    dxf = tmp_path / "box.dxf"
    write_dxf(views["front"], views["top"], dxf)
    import ezdxf
    doc = ezdxf.readfile(str(dxf))
    msp = doc.modelspace()
    front = [e for e in msp if e.dxf.layer == "front"]
    top = [e for e in msp if e.dxf.layer == "top"]
    assert len(front) > 0 and len(top) > 0

    def y_range(entities):
        from ezdxf import bbox
        ext = bbox.extents(entities)
        return ext.extmin.y, ext.extmax.y
    f_min, f_max = y_range(front)
    t_min, t_max = y_range(top)
    # 俯视图整体在主视图上方（上移量 = 两半高之和 + 10 间隙）
    assert t_min > f_max + 5


def test_cli(offcenter_box, tmp_path):
    step = tmp_path / "box.step"
    export_part(offcenter_box, step)
    svg_prefix = tmp_path / "box"
    dxf = tmp_path / "box.dxf"
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "drawing", "--step", str(step),
         "--svg", str(svg_prefix), "--dxf", str(dxf)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "box_front.svg").exists()
    assert (tmp_path / "box_top.svg").exists()
    assert dxf.exists()


def test_cli_requires_output(tmp_path):
    from cadparts.common import export_part

    step = tmp_path / "box.step"
    export_part(Box(10, 10, 10), step)
    r = subprocess.run(
        [sys.executable, "-m", "cadparts", "drawing", "--step", str(step)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert r.returncode == 1
    assert "--svg" in r.stderr
