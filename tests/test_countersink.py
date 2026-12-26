import json
import math

import pytest
from build123d import Axis, Box, Cone, Cylinder, GeomType, Pos, Rot, export_step, fillet
from build123d.topology import SkipClean

from cadparts import verify as v
from scripts.hole_cases import design


def drawing(through=True, bottom=False):
    return design(
        {
            "type": "countersink",
            "x": 2,
            "y": 0,
            "z": 0 if bottom else 20,
            "opening": "-Z" if bottom else "+Z",
            "through": through,
            "angle_deg": 90,
            "outer_diameter_mm": 12,
            "stages": [{"depth": 3}, {"diameter": 6, "depth": 17 if through else 9}],
        }
    )


def part(through=True, bottom=False, angle=90, split=False):
    plate = Pos(0, 0, 10) * Box(50, 40, 20)
    depth = 3 / math.tan(math.radians(angle / 2))
    floor = -1 if through else 8
    with SkipClean():
        plate -= Pos(2, 0, (20 + floor) / 2) * Cylinder(3, 20 - floor)
        count = 2 if split else 1
        for i in range(count):
            plate -= Pos(2, 0, 20 - depth + (i + 0.5) * depth / count) * Cone(
                3 + 3 * i / count, 3 + 3 * (i + 1) / count, depth / count
            )
    return Pos(0, 0, 20) * Rot(180, 0, 0) * plate if bottom else plate


def step(tmp_path, model):
    path = tmp_path / "fixture.step"
    export_step(model, path)
    return path


@pytest.mark.parametrize("through", [True, False])
@pytest.mark.parametrize("bottom", [True, False])
def test_step(tmp_path, through, bottom, capsys):
    path = step(tmp_path, part(through, bottom, split=True))
    assert v.emit(v.check_file(path, None), True) == 0
    out = capsys.readouterr()
    assert "90 deg" in out.err
    (h,) = json.loads(out.out)["measured"]["holes"]
    assert len(h["stages"][0]["faces"]) == 2
    assert h["cone_depth_mm"] == pytest.approx(3)
    assert h["pilot_diameter_mm"] == pytest.approx(6)
    spec = drawing(through, bottom)
    assert v.verify(path, spec)["status"] == "pass"
    with pytest.raises(v.Unsupported):
        v.measure(v.load_step(path))


@pytest.mark.parametrize("angle", [82, 100, 120])
def test_same_mouth(tmp_path, angle):
    path = step(tmp_path, part(angle=angle))
    report = v.verify(path, drawing())
    assert report["status"] == "fail"
    issues = report["issues"]
    assert [i["kind"] for i in issues] == ["angle_deg", "stage_depth", "stage_depth"]
    assert issues[0]["deviation"] == pytest.approx(angle - 90)
    (h,) = report["measured"]["holes"]
    assert h["outer_diameter_mm"] == pytest.approx(12)
    assert h["cone_depth_mm"] == pytest.approx(3 / math.tan(math.radians(angle / 2)))


@pytest.fixture(scope="module")
def measured():
    return v.extract(part())


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize(
    "key,nominal,limit,issue",
    [
        ("angle_deg", 90, 0.1, "angle_deg"),
        ("outer_diameter_mm", 12, 0.05, "outer_diameter_mm"),
        ("x", 2, 0.05, "unmatched_xy_distance"),
        ("z", 20, 0.05, "opening_z"),
        ("depth", 3, 0.05, "stage_depth"),
        ("diameter", 6, 0.05, "stage_diameter"),
    ],
)
def test_limits(measured, sign, key, nominal, limit, issue):
    spec = drawing()
    h = spec["holes"][0]
    target = h if key in h else h["stages"][int(key == "diameter")]
    target[key] = nominal + sign * limit
    assert v.compare(measured, spec)["status"] == "pass"
    target[key] += sign * 0.00001
    report = v.compare(measured, spec)
    assert report["status"] == "fail"
    assert issue in {i["kind"] for i in report["issues"]}


@pytest.mark.parametrize("key", ["angle_deg", "outer_diameter_mm"])
def test_single_dimension(measured, key):
    spec = drawing()
    del spec["holes"][0][key]
    assert v.compare(measured, spec)["status"] == "pass"
    del spec["holes"][0]["outer_diameter_mm" if key == "angle_deg" else "angle_deg"]
    with pytest.raises(ValueError):
        v.validate(spec)


@pytest.mark.parametrize(
    "field,value",
    [
        ("angle_deg", 180),
        ("angle_deg", True),
        ("outer_diameter_mm", 6),
        ("stages", [{"depth": 3}]),
        ("through", 1),
        ("unknown", 1),
    ],
)
def test_invalid(field, value):
    spec = drawing()
    spec["holes"][0][field] = value
    with pytest.raises(ValueError):
        v.validate(spec)


@pytest.mark.parametrize(
    "case", ["side", "isolated", "rounded", "stepped", "external", "offset"]
)
def test_unsupported(tmp_path, case):
    plate = Pos(0, 0, 10) * Box(50, 40, 20)
    if case == "side":
        model = plate - Pos(25, 0, 10) * Rot(0, 90, 0) * Cone(2, 6, 6)
    elif case == "isolated":
        model = plate - Pos(0, 0, 19) * Cone(3, 6, 4)
    elif case == "rounded":
        model = part()
        model = fillet(
            model.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1], 0.3
        )
    elif case == "stepped":
        model = part() - Pos(2, 0, 1) * Cylinder(5, 6)
    elif case == "external":
        model = plate + Pos(0, 0, 22) * Cone(6, 3, 4)
    else:
        model = (
            plate - Pos(0, 0, 10) * Cylinder(3, 22) - Pos(0.5, 0, 18.5) * Cone(3, 6, 3)
        )
    report = v.check_file(step(tmp_path, model), None)
    assert report["status"] == "unsupported", report


def test_split_half_cones(tmp_path):
    plate = Pos(0, 0, 10) * Box(50, 40, 20)
    tool = Pos(2, 0, 18.5) * Cone(3, 6, 3)
    with SkipClean():
        plate -= Pos(2, 0, 10) * Cylinder(3, 22)
        for y in (-5, 5):
            plate -= tool & (Pos(2, y, 18) * Box(20, 10, 10))
    report = v.verify(step(tmp_path, plate), drawing())
    assert report["status"] == "pass"
    assert len(report["measured"]["holes"][0]["stages"][0]["faces"]) == 2


def test_mouth_and_type(measured):
    spec = drawing()
    spec["holes"][0]["outer_diameter_mm"] = 12.2
    (issue,) = v.compare(measured, spec)["issues"]
    assert (issue["kind"], issue["deviation"]) == ("outer_diameter_mm", -0.2)
    plain = v.extract(Pos(0, 0, 10) * Box(50, 40, 20) - Pos(2, 0, 10) * Cylinder(3, 22))
    assert v.compare(plain, drawing())["issues"][0]["kind"] == "type"
