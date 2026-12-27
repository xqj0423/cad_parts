"""Directed external chamfer: neutral STEP fixtures, not benchmark labels."""

import json
import re
import subprocess
import sys
from decimal import Decimal

import pytest
from build123d import Cylinder, Face, GeomType, Pos, Solid, Wire, export_step
from build123d.topology import SkipClean

from cadparts import verify as v
from scripts.hole_cases import design, requirement


def drawing(dy=8, dz=4, *, rear=False, bottom=False):
    y = 50 if rear else 0
    z = 0 if bottom else 20
    spec = design()
    spec.update(
        chamfer={
            "edge_start_mm": [0, y, z],
            "edge_end_mm": [70, y, z],
            "y_normal": "+Y" if rear else "-Y",
            "z_normal": "-Z" if bottom else "+Z",
            "d_y_mm": dy,
            "d_z_mm": dz,
        },
        chamfer_tolerance_mm=0.05,
    )
    return spec


def prism(yz, x0=0, x1=70):
    face = Face(Wire.make_polygon([(x0, y, z) for y, z in yz], close=True))
    return Solid.extrude(face, (x1 - x0, 0, 0))


def profile(dy=8, dz=4, *, rear=False, bottom=False):
    # Deliberately independent of the verifier, including its edge selection.
    yz = [(0, 0), (50, 0), (50, 20), (dy, 20), (0, 20 - dz)]
    yz = [(50 - y if rear else y, 20 - z if bottom else z) for y, z in yz]
    return list(reversed(yz)) if rear != bottom else yz


def block():
    return prism([(0, 0), (50, 0), (50, 20), (0, 20)])


def step(folder, model, stem="part"):
    path = folder / (stem + ".step")
    export_step(model, path)
    return path


def spec_path(path, data):
    dest = path.with_suffix(".json")
    dest.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    return dest


@pytest.fixture(scope="module")
def nominal(tmp_path_factory):
    return step(tmp_path_factory.mktemp("chamfer-nominal"), prism(profile()))


@pytest.mark.parametrize("legs,wanted,delta", [((8, 4), "pass", (0, 0)),
                                                ((4, 8), "fail", (-4, 4))])
def test_raw_frame_dimension_labels(tmp_path, legs, wanted, delta):
    model = prism(profile(*legs))
    # Both cross-sections remove a triangle of area 16 mm².
    assert model.volume == pytest.approx(68880)
    path = step(tmp_path, model)
    report = v.verify(path, drawing())
    assert report["status"] == report["chamfer_status"] == wanted
    result = report["chamfer_check"]
    assert result["status"] == wanted
    assert result["tolerance_mm"] == 0.05 and result["evidence"]
    for i, k in enumerate(("d_y_mm", "d_z_mm")):
        assert result["actual"][k] == pytest.approx(legs[i])
        assert result["deviation_mm"][k] == pytest.approx(delta[i], abs=1e-10)


@pytest.mark.parametrize("rear,bottom", [(False, True), (True, False), (True, True)])
def test_opposed_named_supports(tmp_path, rear, bottom):
    path = step(tmp_path, prism(profile(rear=rear, bottom=bottom)))
    same = v.verify(path, drawing(rear=rear, bottom=bottom))
    assert same["chamfer_status"] == "pass"
    other = v.verify(path, drawing())
    assert other["status"] == other["chamfer_status"] == "fail"


def test_missing_edge_is_not_unsupported(tmp_path):
    report = v.verify(step(tmp_path, block()), drawing())
    assert report["status"] == report["chamfer_status"] == "fail"
    assert report["issues"]


def test_no_automatic_alignment(tmp_path):
    path = step(tmp_path, Pos(2, 3, 5) * prism(profile()))
    report = v.check_file(path, spec_path(path, drawing()))
    assert report["status"] in {"fail", "unsupported"}
    assert report["chamfer_status"] != "pass"


def test_coplanar_seam_survives_step(tmp_path):
    # Two independent extrusions fused WITHOUT same-domain face cleanup.
    yz = profile()
    with SkipClean():
        model = prism(yz, 0, 30).fuse(prism(yz, 30, 70))
    path = step(tmp_path, model)
    imported = v.load_step(path)
    assert len(imported.solids()) == 1
    slopes = [
        f for f in imported.faces()
        if f.geom_type == GeomType.PLANE
        and abs(f.normal_at().Y) > 0.1 and abs(f.normal_at().Z) > 0.1
    ]
    # A silently cleaned single face would not exercise the seam code.
    assert len(slopes) >= 2
    result = v.verify(path, drawing())
    assert result["status"] == result["chamfer_status"] == "pass"
    assert result["chamfer_check"]["actual"]["d_y_mm"] == pytest.approx(8)
    assert result["chamfer_check"]["actual"]["d_z_mm"] == pytest.approx(4)


@pytest.mark.parametrize("kind", ["second_bevel", "hole", "reverse_slope_pocket"])
def test_unsupported_cannot_skip_unclassified_faces(tmp_path, kind):
    if kind == "second_bevel":
        yz = [(0, 0), (50, 0), (50, 18), (47, 20), (8, 20), (0, 16)]
        model = prism(yz)
    elif kind == "hole":
        model = prism(profile()) - Pos(35, 24, 10) * Cylinder(2, 22)
    else:
        # One apparent front bevel but an internal reentrant sloping groove.
        yz = [(0, 0), (50, 0), (50, 20), (34, 20), (31, 17),
              (28, 20), (8, 20), (0, 16)]
        model = prism(yz)
    path = step(tmp_path, model)
    report = v.check_file(path, spec_path(path, drawing()))
    assert report["status"] == report["chamfer_status"] == "unsupported"


@pytest.mark.parametrize("field,base", [("d_y_mm", 8), ("d_z_mm", 4)])
@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("mag,wanted", [("0.05000", "pass"), ("0.05001", "fail")])
def test_inclusive_signed_limits_after_step(nominal, field, base, sign, mag, wanted):
    # Keep the source at exact integer coordinates. Shift only the drawing
    # dimension to exercise real STEP measurement and exact decision boundaries.
    offset = Decimal(mag) * sign
    spec = drawing()
    spec["chamfer"][field] = float(Decimal(base) - offset)
    report = v.verify(nominal, spec)
    assert report["status"] == report["chamfer_status"] == wanted
    assert report["chamfer_check"]["deviation_mm"][field] == pytest.approx(
        float(offset), abs=1e-12
    )


@pytest.mark.parametrize("change", [
    lambda s: s.update(units="inch"),
    lambda s: s.update(frame="aligned"),
    lambda s: s.pop("chamfer_tolerance_mm"),
    lambda s: s.pop("chamfer"),
    lambda s: s.update(chamfer_tolerance_mm=0),
    lambda s: s.update(chamfer_tolerance_mm=float("nan")),
    lambda s: s["chamfer"].update(d_y_mm=True),
    lambda s: s["chamfer"].update(d_z_mm=-1),
    lambda s: s["chamfer"].update(y_normal="+Z"),
    lambda s: s["chamfer"].update(z_normal=1),
    lambda s: s["chamfer"].update(edge_end_mm=[0, 0, 20]),
    lambda s: s["chamfer"].update(edge_end_mm=[70, 1, 20]),
    lambda s: s["chamfer"].update(edge_end_mm=[-1, 0, 20]),
    lambda s: s["chamfer"].update(edge_start_mm=[0, False, 20]),
    lambda s: s["chamfer"].update(auto_align=True),
    lambda s: s.update(holes=[requirement("through", (6, 20), x=35, y=25)]),
    lambda s: s.update(outline={"type": "circle", "center": [0, 0], "radius": 2},
                       outline_tolerance_mm=0.1),
])
def test_invalid_spec(change):
    spec = drawing()
    change(spec)
    with pytest.raises(ValueError):
        v.validate(spec)


def test_changed_step_unit_cannot_silently_pass(tmp_path, nominal):
    # Same Cartesian numbers, different declared STEP unit: not the same part.
    data, count = re.subn(
        rb"SI_UNIT\(\s*\.MILLI\.\s*,\s*\.METRE\.\s*\)",
        b"SI_UNIT(.CENTI.,.METRE.)",
        nominal.read_bytes(),
        flags=re.IGNORECASE,
    )
    assert count > 0, "this test requires a millimetre STEP length unit"
    path = tmp_path / "different-unit.step"
    path.write_bytes(data)
    report = v.check_file(path, spec_path(path, drawing()))
    assert report["status"] in {"fail", "unsupported", "error"}


def test_absent_spec_is_not_verified(tmp_path, nominal):
    p = step(tmp_path, block())
    s = design()
    assert v.verify(p, s)["status"] == "pass"
    assert v.verify(p, s)["chamfer_status"] == "not_verified"
    assert v.check_file(p, None)["chamfer_status"] == "not_verified"
    # A sloping face does not silently opt a hole-only spec into chamfer mode.
    report = v.check_file(nominal, spec_path(p, s))
    assert report["status"] == "unsupported"
    assert report["chamfer_status"] == "not_verified"


def test_existing_hole_and_outline_check_remain_independent(tmp_path):
    p = step(tmp_path, block() - Pos(35, 25, 10) * Cylinder(3, 22))
    s = design(requirement("through", (6, 20), x=35, y=25))
    report = v.verify(p, s)
    assert (report["status"], report["outline_status"], report["chamfer_status"]) == (
        "pass", "not_verified", "not_verified"
    )
    assert len(report["matches"]) == 1
    s["outline"] = {"type": "polygon", "vertices": [[0, 0], [70, 0], [70, 50], [0, 50]]}
    s["outline_tolerance_mm"] = 0.05
    report = v.verify(p, s)
    assert (report["status"], report["outline_status"], report["chamfer_status"]) == (
        "pass", "pass", "not_verified"
    )


def test_cli_json_explanation_and_batch_precedence(tmp_path):
    def add(stem, part, s):
        p = step(tmp_path, part, stem)
        return p, spec_path(p, s)

    def cli(*args):
        p = subprocess.run(
            [sys.executable, "-m", "cadparts", *map(str, args), "--explain"],
            capture_output=True, timeout=90, check=False,
        )
        return p.returncode, json.loads(p.stdout.decode("utf-8")), p.stderr.decode(
            "utf-8", errors="replace"
        )

    p, s = add("sample_1", prism(profile(4, 8)), drawing())
    exit_code, failed, explanation = cli("verify", p, "--spec", s)
    assert exit_code == 1 and failed["chamfer_status"] == "fail"
    assert "chamfer" in explanation.lower()
    add("sample_2", prism(profile()), drawing())
    add("sample_3", prism(profile()) - Pos(35, 25, 10) * Cylinder(3, 22), drawing())
    code, batch, _ = cli("verify-batch", tmp_path)
    assert code == 3
    assert {k: r["status"] for k, r in batch["results"].items()} == {
        "sample_1": "fail", "sample_2": "pass", "sample_3": "unsupported"
    }
    s.write_text('{"version":2,"units":"inch"}', encoding="utf-8")
    code, batch, _ = cli("verify-batch", tmp_path)
    assert code == 2 and batch["results"]["sample_1"]["status"] == "error"


def angle_drawing(nominal=26.565, tolerance=0.01, **kwargs):
    spec = drawing(**kwargs)
    spec["chamfer"].update(angle_deg=nominal, angle_tolerance_deg=tolerance)
    return spec


@pytest.mark.parametrize("field", ["angle_deg", "angle_tolerance_deg"])
@pytest.mark.parametrize("value", [None, True, False, "30", float("nan"), float("inf"), -float("inf"), 0, -1])
def test_invalid_angle_specification(field, value):
    spec = angle_drawing()
    spec["chamfer"][field] = value
    with pytest.raises(ValueError, match=field):
        v.validate(spec)


@pytest.mark.parametrize("field", ["angle_deg", "angle_tolerance_deg"])
def test_angle_requires_both_fields(field):
    spec = angle_drawing()
    del spec["chamfer"][field]
    with pytest.raises(ValueError, match=field):
        v.validate(spec)


def test_angle_constraint_intersection():
    import math

    for nominal, tolerance in [(1, 30), (89, 70), (30, 4), (26, 100)]:
        v.validate(angle_drawing(nominal, tolerance))
    for angle in [90, 91]:
        with pytest.raises(ValueError, match="angle_deg"):
            v.validate(angle_drawing(angle))
    with pytest.raises(ValueError, match="inconsistent_chamfer_constraints"):
        v.validate(angle_drawing(30, 1))
    upper = math.degrees(math.atan2(4.05, 7.95))
    # Use decimal subtraction so the requested interval touches exactly.
    v.validate(angle_drawing(30, float(Decimal("30") - Decimal(str(upper)))))
    with pytest.raises(ValueError, match="inconsistent_chamfer_constraints"):
        v.validate(angle_drawing(30, float(Decimal("30") - Decimal(str(upper)) - Decimal("0.000001"))))


@pytest.mark.parametrize("legs,rear,bottom", [((8, 4), False, False), ((4, 8), True, True)])
def test_independent_angle_report_and_cli(tmp_path, legs, rear, bottom):
    import math

    path = step(tmp_path, prism(profile(*legs, rear=rear, bottom=bottom)))
    dy, dz = legs
    implicit = v.verify(path, drawing(dy, dz, rear=rear, bottom=bottom))
    assert implicit["chamfer_check"]["angle_check"]["status"] == "not_verified"
    assert implicit["chamfer_check"]["angle_check"]["comparison_guard_deg"] is None
    expected = math.degrees(math.atan2(dz, dy))
    data = angle_drawing(expected, 0.01, dy=dy, dz=dz, rear=rear, bottom=bottom)
    spec = spec_path(path, data)
    report = v.check_file(path, spec)
    angle = report["chamfer_check"]["angle_check"]
    assert report["status"] == angle["status"] == "pass"
    assert angle["required"] and angle["measured_deg"] == pytest.approx(expected, abs=1e-12)
    assert angle["comparison_guard_deg"] == 1e-9
    assert angle["method"] == "atan2_cross_norm_abs_dot_normalized_bevel_and_z_datum"
    result = subprocess.run(
        [sys.executable, "-m", "cadparts", "verify", str(path), "--spec", str(spec), "--explain"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["chamfer_check"]["angle_check"] == angle
    assert "angle_deg pass" in result.stderr


def test_independent_angle_outside_limit_with_matching_legs(nominal):
    spec = spec_path(nominal, angle_drawing(26.7, 0.01))
    report = v.check_file(nominal, spec)
    result = subprocess.run(
        [sys.executable, "-m", "cadparts", "verify", str(nominal), "--spec", str(spec)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert [issue["kind"] for issue in report["issues"]] == ["angle_deg"]
    assert report["chamfer_check"]["angle_check"]["deviation_deg"] < 0


def test_angle_inclusive_boundary(tmp_path):
    path = step(tmp_path, prism(profile(4, 4)))
    data = angle_drawing(45.125, 0.125, dy=4, dz=4)
    data["chamfer_tolerance_mm"] = 0.1
    assert v.verify(path, data)["chamfer_check"]["angle_check"]["status"] == "pass"
    data["chamfer"]["angle_tolerance_deg"] = 0.124999
    assert v.verify(path, data)["chamfer_check"]["angle_check"]["status"] == "fail"


@pytest.mark.parametrize("kind", ["split", "multiple", "conical"])
def test_required_angle_refuses_ambiguous_geometry(tmp_path, kind):
    yz = profile()
    if kind == "split":
        with SkipClean():
            model = prism(yz, 0, 30).fuse(prism(yz, 30, 70))
    elif kind == "multiple":
        model = prism([(0, 0), (50, 0), (50, 18), (47, 20), (8, 20), (0, 16)])
    else:
        from build123d import Cone

        model = prism(yz) - Pos(35, 25, 10) * Cone(3, 2, 22)
    path = step(tmp_path, model)
    data = angle_drawing()
    report = v.verify(path, data)
    assert report["status"] == "unsupported"
    result = report["chamfer_check"]["angle_check"]
    assert result["status"] == "unsupported" and result["reason"]
    assert report["warnings"][0]["field"] == "angle_deg"


def test_angle_batch_exit_priority(tmp_path):
    first = step(tmp_path, block(), "missing")
    spec_path(first, angle_drawing())
    with SkipClean():
        split = prism(profile(), 0, 30).fuse(prism(profile(), 30, 70))
    second = step(tmp_path, split, "angle")
    spec_path(second, angle_drawing())
    result = subprocess.run(
        [sys.executable, "-m", "cadparts", "verify-batch", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    reports = json.loads(result.stdout)["results"]
    assert reports["missing"]["status"] == "fail"
    assert reports["angle"]["status"] == "unsupported"
    spec_path(second, angle_drawing(89, 0.01))
    result = subprocess.run(
        [sys.executable, "-m", "cadparts", "verify-batch", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "inconsistent_chamfer_constraints" in result.stdout


@pytest.mark.parametrize("normal", [(0.1, -0.447, 0.894), (0, 0.447, 0.894),
                                    (0, -0.6, 0.8), (0, float("nan"), 1)])
def test_angle_requires_credible_normal(normal):
    from cadparts.chamfer import measure_angle
    from cadparts.holes import TILT

    evidence = {"bevel_face_count": 1, "bevel_normal": normal}
    result, reason = measure_angle(evidence, 8, 4, angle_drawing()["chamfer"], tilt=TILT)
    assert result is None and reason


def test_leg_failure_takes_priority_over_unverified_angle(tmp_path):
    with SkipClean():
        split = prism(profile(7, 4), 0, 30).fuse(prism(profile(7, 4), 30, 70))
    path = step(tmp_path, split)
    result = v.verify(path, angle_drawing())
    assert result["status"] == "fail"
    assert result["chamfer_check"]["angle_check"]["status"] == "unsupported"
    assert [issue["kind"] for issue in result["issues"]] == ["d_y_mm"]


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize(
    "tolerance,guard",
    [("0.01", "1e-9"), ("1e-8", "1e-10"), ("1e-10", "1e-12")],
)
@pytest.mark.parametrize("scale,status", [("0.9", "pass"), ("1", "pass"), ("1.1", "fail")])
def test_independent_angle_guard(side, tolerance, guard, scale, status):
    from cadparts.spec_v2 import _compare_chamfer_angle, chamfer_angle_check

    req = {"edge_start_mm": [0, 0, 20], "angle_deg": 45,
           "angle_tolerance_deg": float(tolerance)}
    delta = Decimal(tolerance) + Decimal(guard) * Decimal(scale)
    measured = float(Decimal(45) + side * delta)
    value = {"status": "measured", "angle": {"degrees": measured}}
    check, issue = _compare_chamfer_angle(req, value, chamfer_angle_check(req))
    assert check["comparison_guard_deg"] == float(guard)
    assert check["status"] == status
    assert check["boundary_resolved"] == (status == "pass")
    assert bool(issue) == (status == "fail")
