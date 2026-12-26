"""Regression solids use the original 20 x 20 x 10 mm plate, centered at Z=0."""
import json
import math

import pytest
from build123d import Box, Cylinder, GeomType, Pos, export_step, import_step
from build123d.topology import SkipClean

from cadparts import verify as v


def nominal():
    return dict(units="mm", frame="part-xy", volume_mm3=4000 - 40 * math.pi,
                position_tolerance_mm=0.001, diameter_tolerance_mm=0.001,
                volume_tolerance_mm3=0.001, holes=[dict(x=0, y=0, diameter=4)])


@pytest.mark.parametrize("gap,radius,dx,status,reason", [
    (0, 2, 0, "pass", ""),
    (-1, 2, 0, "pass", ""),
    (0.03, 2, 0, "unsupported", "blind"),
    (0, 1.5, 0, "unsupported", "stepped"),
    (0, 2, 0.002, "fail", "axis"),
])
def test_segmented_bore(tmp_path, gap, radius, dx, status, reason):
    # Opposed tools start 1 mm outside each cap. Negative gap means overlap.
    length = 6 - gap / 2
    z = 6 - length / 2
    with SkipClean():
        plate = Box(20, 20, 10) - Pos(0, 0, z) * Cylinder(2, length)
        plate = plate - Pos(dx, 0, -z) * Cylinder(radius, length)
    path = tmp_path / "plate.step"
    export_step(plate, path)
    spec = path.with_suffix(".json")
    spec.write_text(json.dumps(nominal()), encoding="utf8")
    model = import_step(str(path))
    assert model.is_valid and len(model.solids()) == 1
    if status == "pass":
        walls = [f for f in model.faces() if f.geom_type == GeomType.CYLINDER]
        assert len(walls) >= 2 and all(f.bounding_box().size.Z < 10 for f in walls)
        assert model.volume == pytest.approx(nominal()["volume_mm3"])
    result = v.check_file(path, spec)
    assert result["status"] == status, result
    assert reason in result.get("reason", "")
    assert result["effective_tolerances"]["position_tolerance_mm"] == 0.001
    if status == "pass":
        assert len(result["matches"]) == 1


@pytest.mark.parametrize("field,floor", [
    ("position_tolerance_mm", 1e-10),
    ("diameter_tolerance_mm", 1e-10),
    ("volume_tolerance_mm3", 1e-9),
])
@pytest.mark.parametrize("requested,delta,expected", [
    (0.01, 0.01, "pass"),
    (0.01, 0.01000000005, "fail"),
    (1e-12, None, "pass"),
])
def test_effective_tolerances(field, floor, requested, delta, expected):
    spec, actual = nominal(), nominal()
    spec[field] = requested
    # Use round nominal numbers so this checks the boundary, not kernel noise.
    spec["volume_mm3"] = actual["volume_mm3"] = 4000
    offset = floor if delta is None else delta
    if field.startswith("position"):
        actual["holes"][0]["x"] += offset
    elif field.startswith("diameter"):
        actual["holes"][0]["diameter"] += offset
    else:
        actual["volume_mm3"] += offset
    result = v.compare(actual, spec)
    assert result["status"] == expected
    assert result["effective_tolerances"][field] == max(requested, floor)



def test_overlapping_intervals_do_not_shorten_coverage():
    wall = v._Wall((0, 0), 2, (0, 0, 1))
    wall.spans = [(1, 5), (-5, 2), (-4, -1)]
    assert wall.covers(-5, 5)
    wall.spans = [(1, 5), (-5, 0.97), (-4, -1)]
    assert not wall.covers(-5, 5)
