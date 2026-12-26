import json
import math
from pathlib import Path

import pytest
from build123d import Box, Cylinder, Pos, export_step, import_step

from cadparts import verify as v
from scripts.hole_cases import design
from scripts.outline_cases import CASES, drawing, write


@pytest.mark.parametrize("name", CASES)
def test_fixed_volume_box_and_holes(tmp_path, name):
    p = write(tmp_path, name)
    m = import_step(p)
    assert m.is_valid and len(m.solids()) == 1
    assert m.volume == pytest.approx((2360 - 18 * math.pi) * 10, abs=1e-6)
    bounds = m.bounding_box()
    assert tuple(bounds.min) == pytest.approx((-30, -20, 0))
    assert tuple(bounds.max) == pytest.approx((30, 20, 10))
    spec = drawing()
    del spec["outline"], spec["outline_tolerance_mm"]
    old = v.verify(p, spec)
    assert old["status"] == "pass" and old["outline_status"] == "not_verified"
    assert len(old["matches"]) == 2
    r = v.check_file(p, p.with_suffix(".json"))
    assert r["status"] == r["outline_status"] == CASES[name][1], r
    if r["status"] == "fail":
        (issue,) = r["issues"]
        assert issue["kind"] == "outline_position"
        assert issue["deviation"] > 0.05
    if name.endswith("limit"):
        assert r["outline_check"]["deviation"] == 0.05


def test_equivalent_vertex_lists(tmp_path):
    p = write(tmp_path, "nominal")
    d = drawing()
    pts = d["outline"]["vertices"]
    pts.insert(1, [1, -20])
    d["outline"]["vertices"] = list(reversed(pts[4:] + pts[:4]))
    assert v.verify(p, d)["status"] == "pass"


def test_shape_swap(tmp_path):
    p = tmp_path / "swap.step"
    export_step(Pos(40, 25, 10) * Cylinder(math.sqrt(4000 / math.pi), 20), p)
    spec = design()
    spec.update(
        volume_mm3=80000,
        volume_tolerance_mm3=0.001,
        outline_tolerance_mm=0.05,
        outline=dict(type="polygon", vertices=[[0, 0], [80, 0], [80, 50], [0, 50]]),
    )
    result = v.verify(p, spec)
    assert result["status"] == "fail"
    assert [r["kind"] for r in result["issues"]] == ["outline_type"]


@pytest.mark.parametrize(
    "x,r,status",
    [
        (0, 10, "pass"),
        (0.03, 10.02, "pass"),
        (0.03, 10.02001, "fail"),
        (-1, 10, "fail"),
    ],
)
def test_circle(tmp_path, x, r, status):
    path = tmp_path / "disk.step"
    export_step(Pos(x, 0, 0) * Cylinder(r, 8), path)
    d = design()
    d.update(
        outline=dict(type="circle", center=[0, 0], radius=10), outline_tolerance_mm=0.05
    )
    assert v.verify(path, d)["status"] == status


def test_incomplete_outline(tmp_path):
    p = tmp_path / "boss.step"
    export_step(Box(40, 40, 10) + Pos(0, 0, 6) * Cylinder(5, 4), p)
    d = design()
    assert v.verify(p, d)["outline_status"] == "not_verified"
    d.update(
        outline=dict(
            type="polygon", vertices=[[-20, -20], [20, -20], [20, 20], [-20, 20]]
        ),
        outline_tolerance_mm=0.05,
    )
    q = p.with_suffix(".json")
    q.write_text(json.dumps(d))
    report = v.check_file(p, q)
    assert report["status"] == report["outline_status"] == "unsupported"


@pytest.mark.parametrize(
    "points",
    [
        [],
        [[0, 0], [1, 1]],
        [[0, 0], [1, 1], [0, 1], [1, 0]],
        [[0, 0], [1, 0], [0.5, 0], [0, 1]],
        [[0, 0], [1, 0], [0, 0]],
        [[True, 0], [1, 0], [0, 1]],
        [[0, 0], [1, 0], [2, 0]],
        [[0, 0], [2, 0], [2, 2], [1, 0], [0, 2]],
    ],
)
def test_invalid_polygon(points):
    d = drawing()
    d["outline"]["vertices"] = points
    with pytest.raises(ValueError):
        v.validate(d)


def test_missing_contract_fields():
    for key in ("outline", "outline_tolerance_mm"):
        d = drawing()
        del d[key]
        with pytest.raises(ValueError):
            v.validate(d)


def test_unverified_legacy_and_inspection():
    p = Path("examples/witness/A.step")
    for spec in [None, p.with_suffix(".json")]:
        report = v.check_file(p, spec)
        assert report["status"] == "pass" and report["outline_status"] == "not_verified"


@pytest.mark.parametrize(
    "outline",
    [
        {"type": "circle", "center": [0, 0], "radius": 0},
        {"type": "circle", "center": [0, 0], "radius": True},
        {"type": "circle", "center": [0, 0], "radius": float("inf")},
        {"type": "circle", "center": [0], "radius": 6},
        {"type": "polygon", "vertices": [[0, 0], [1, 0], [1, 1]], "scale": 1},
        {"type": "ellipse"},
        None,
    ],
)
def test_invalid_profile(outline):
    d = drawing()
    d["outline"] = outline
    with pytest.raises(ValueError):
        v.validate(d)


def test_same_bounds_different_corner_count(tmp_path):
    p = write(tmp_path, "nominal")
    spec = drawing()
    spec["outline"]["vertices"] = [[-30, -20], [30, -20], [30, 20], [-30, 20]]
    report = v.verify(p, spec)
    assert [r["kind"] for r in report["issues"]] == ["outline_corner_count"]


def test_mixed_reports(tmp_path, capsys):
    from argparse import Namespace

    for name in ("mirror", "nominal", "shift"):
        write(tmp_path, name)
    d = drawing()
    del d["outline"], d["outline_tolerance_mm"]
    (tmp_path / "shift.json").write_text(json.dumps(d))
    assert v.run_batch(Namespace(directory=tmp_path, explain=True)) == 1
    capture = capsys.readouterr()
    reports = json.loads(capture.out)["results"]
    assert {k: r["outline_status"] for k, r in reports.items()} == dict(
        mirror="fail", nominal="pass", shift="not_verified"
    )
    assert "XY outline not_verified" in capture.err
    assert "FAIL outline outline_position deviation=24 mm limit=0.05 mm" in capture.err
    assert "#None" not in capture.err


def test_no_outline_from_bbox_alone():
    from scripts.score_outline import reference

    assert (
        reference(
            dict(
                design_parameters={
                    "length_mm": 60,
                    "width_mm": 40,
                    "height_mm": 10,
                    "fillet_radius_mm": 4,
                },
                expected_bbox_mm={"min_mm": [0, 0, 0]},
            )
        )
        is None
    )


def test_measure_both_caps_and_hole_failures(tmp_path):
    p = write(tmp_path, "nominal")
    spec = drawing()
    spec["holes"][0]["stages"][0]["diameter"] = 5
    report = v.verify(p, spec)
    assert report["status"] == "fail" and report["outline_status"] == "pass"
    assert len(report["measured"]["outline"]["profiles"]) == 2
    assert [i["kind"] for i in report["issues"]] == ["stage_diameter"]


def test_non_rectangular_edges(tmp_path):
    from build123d import Polygon, extrude

    pts = [[0, 0], [20, 0], [30, 10], [0, 30]]
    path = tmp_path / "sloping.step"
    export_step(extrude(Polygon(*pts, align=None), amount=4), path)
    spec = design()
    spec.update(outline=dict(type="polygon", vertices=pts), outline_tolerance_mm=0.05)
    assert v.verify(path, spec)["outline_status"] == "pass"
