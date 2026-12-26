import json
import math
from decimal import Decimal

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


def segmented_plate(angles, depth=3):
    """Build from the throat to the mouth, retaining the original cone patches."""
    plate = Pos(0, 0, 10) * Box(50, 40, 20)
    height = depth / len(angles)
    radius = 3
    with SkipClean():
        plate -= Pos(2, 0, 10) * Cylinder(3, 22)
        for i, angle in enumerate(angles):
            outer = radius + height * math.tan(math.radians(angle / 2))
            z = 20 - depth + (i + 0.5) * height
            plate -= Pos(2, 0, z) * Cone(radius, outer, height)
            radius = outer
    return plate


INSIDE = 90.09999998998
OUTSIDE = 90.10000002000


@pytest.mark.parametrize(
    "angles,worst",
    [
        ([INSIDE, OUTSIDE], OUTSIDE),
        ([OUTSIDE, INSIDE], OUTSIDE),
        ([INSIDE, 90.09999998], None),
        ([INSIDE, OUTSIDE, INSIDE], OUTSIDE),
        ([89.90000001, 89.89999998, 89.90000001], 89.89999998),
    ],
)
def test_all_patch_angles(tmp_path, angles, worst):
    path = step(tmp_path, segmented_plate(angles))
    report = v.verify(path, drawing())
    assert report["status"] == ("fail" if worst is not None else "pass")
    (hole,) = report["measured"]["holes"]
    assert len(hole["stages"][0]["faces"]) == len(angles)
    assert hole["patch_angles_deg"] == pytest.approx(sorted(angles), abs=1e-9)
    assert hole["angle_deg"] == max(hole["patch_angles_deg"])
    if worst is not None:
        (issue,) = report["issues"]
        assert issue["kind"] == "angle_deg"
        assert issue["actual"] == pytest.approx(worst, abs=1e-9)
        assert issue["deviation"] == pytest.approx(worst - 90, abs=1e-9)


def test_incompatible_cones(tmp_path):
    path = step(tmp_path, segmented_plate([90, 90.01]))
    assert v.check_file(path, None)["status"] == "unsupported"


@pytest.mark.parametrize(
    "missing,angle,depth",
    [
        ("angle_deg", 120, 0.1 / math.tan(math.radians(60))),
        ("outer_diameter_mm", 90, 0.14),
    ],
)
def test_unverified_dimension(tmp_path, capsys, missing, angle, depth):
    path = step(tmp_path, segmented_plate([angle], depth))
    spec = drawing()
    spec["holes"][0].update(
        outer_diameter_mm=6.2, stages=[{"depth": 0.1}, {"diameter": 6, "depth": 19.9}]
    )
    full = v.verify(path, spec)
    assert full["status"] == "fail"
    assert [issue["kind"] for issue in full["issues"]] == [missing]
    assert not full["warnings"]
    del spec["holes"][0][missing]
    assert v.emit(v.verify(path, spec), True) == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["status"] == "pass"
    assert report["warnings"] == [
        {
            "code": "unverified_dimension",
            "feature": "countersink",
            "expected_index": 0,
            "measured_index": 0,
            "field": missing,
        }
    ]
    assert f"{missing} not verified" in captured.err


def test_missing_patch_evidence():
    actual = v.extract(part(split=True))
    del actual["holes"][0]["patch_angles_deg"]
    with pytest.raises(v.Unsupported, match="incomplete countersink angle"):
        v.compare(actual, drawing())


@pytest.fixture(scope="module")
def split_measurement():
    return v.extract(part(split=True))


def with_angles(measurement, angles):
    (hole,) = measurement["holes"]
    return {**measurement, "holes": [{**hole, "patch_angles_deg": angles}]}


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "",
        "90.1",
        True,
        False,
        math.nan,
        math.inf,
        -math.inf,
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_invalid_patch_angle(split_measurement, bad):
    actual = with_angles(split_measurement, [90, bad])
    with pytest.raises(v.Unsupported, match="countersink angle evidence"):
        v.compare(actual, drawing())


@pytest.mark.parametrize("angles", [None, [], [90], [90, 90, 90]])
def test_incomplete_patch_angles(split_measurement, angles):
    with pytest.raises(v.Unsupported, match="incomplete countersink angle"):
        v.compare(with_angles(split_measurement, angles), drawing())


@pytest.mark.parametrize(
    "angles",
    [
        [90, 90.0],
        [89.9, Decimal("90.1")],
        [Decimal("89.9"), 90],
    ],
)
def test_finite_patch_angles(split_measurement, angles):
    report = v.compare(with_angles(split_measurement, angles), drawing())
    assert report["status"] == "pass"
    assert report["warnings"] == []


def test_mixed_warnings(split_measurement, capsys):
    spec = drawing()
    spec["position_tolerance_mm"] = 1e-7
    del spec["holes"][0]["angle_deg"]
    assert v.emit(v.compare(split_measurement, spec), True) == 0
    captured = capsys.readouterr()
    text, detail = json.loads(captured.out)["warnings"]
    assert (
        text
        == "position tolerance below topology join threshold; verify source precision"
    )
    assert detail["code"] == "unverified_dimension"
    assert detail["field"] == "angle_deg"
    assert f"WARNING {text}" in captured.err
    assert (
        "WARNING countersink #0 angle_deg not verified (omitted from spec)"
        in captured.err
    )
