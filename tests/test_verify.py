"""A, B1, F3 and K are independent SOLIDWORKS AP214 exports."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import Box, Cylinder, Pos, export_step

from cadparts import verify as v

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "witness"


def spec(name="A"):
    return v.read_spec(DATA / f"{name}.json")


@pytest.mark.parametrize("name,count", [("A", 4), ("B1", 4), ("F3", 4), ("K", 3)])
def test_native_plate(name, count):
    result = v.verify(DATA / f"{name}.step", spec(name))
    assert result["status"] == "pass"
    assert len(result["matches"]) == count
    assert max(m["offset_mm"] for m in result["matches"]) < 0.00001


def test_equal_volume_wrong_position():
    report = v.verify(DATA / "B1.step", spec())
    assert report["status"] == "fail"
    a, b = report["issues"]
    assert (a["kind"], b["kind"]) == ("missing", "extra")
    assert b["measured"]["x"]-a["expected"]["x"] == pytest.approx(7)
    assert abs(report["volume_delta_mm3"]) < 0.0001


@pytest.mark.parametrize("offset,expected", [(0.01, "pass"), (0.01001, "fail")])
def test_radial_tolerance(offset, expected):
    data = spec()
    actual = spec()
    actual["holes"].reverse()
    hole = actual["holes"][0]
    hole["x"] += 0.6*offset
    hole["y"] += 0.8*offset
    assert v.compare(actual, data)["status"] == expected


def test_diameter_volume():
    data = spec()
    actual = spec()
    actual["holes"][0]["diameter"] += 0.02
    actual["volume_mm3"] += 1
    assert [i["kind"] for i in v.compare(actual, data)["issues"]] == ["volume", "diameter"]


@pytest.mark.parametrize("field,value", [
    ("frame", "auto"), ("units", "in"), ("volume_mm3", True),
    ("volume_tolerance_mm3", 0), ("position_tolerance_mm", 20),
    ("diameter_tolerance_mm", float("nan")), ("unknown", 10),
    ("holes", [None]), ("holes", [{"x": 0, "y": 0, "diameter": -1}]),
])
def test_invalid(field, value):
    data = spec()
    data[field] = value
    with pytest.raises(ValueError):
        v.validate(data)


def test_double_key(tmp_path):
    p = tmp_path / "input.json"
    p.write_text('{"x":1,"x":2}')
    with pytest.raises(ValueError, match="duplicate"):
        v.read_spec(p)


def test_unsupported(tmp_path):
    plate = Box(20, 20, 10)
    for i, obj in enumerate((plate - Pos(0, 0, 5)*Cylinder(2, 8),
                             plate + Pos(40, 0, 0)*plate,
                             plate - Pos(10, 0, 0)*Cylinder(2, 20))):
        file = tmp_path / f"{i}.step"
        export_step(obj, file)
        with pytest.raises(v.Unsupported):
            v.verify(file, spec())


@pytest.mark.parametrize("name,rc,status", [
    ("A.step", 0, "pass"), ("B1.step", 1, "fail"), ("A.json", 2, "error"),
    ("absent.step", 2, "error"),
])
def test_cli(name, rc, status):
    p = subprocess.run([sys.executable, "-m", "cadparts", "verify", str(DATA / name),
                        "--spec", str(DATA / "A.json")], cwd=ROOT,
                       capture_output=True, text=True, timeout=150)
    assert p.returncode == rc, p.stderr
    assert json.loads(p.stdout)["status"] == status
    assert str(ROOT) not in p.stdout


def test_truncated(tmp_path):
    path = tmp_path / "truncated.step"
    path.write_bytes((DATA / "A.step").read_bytes()[:-120])
    assert v.check_file(path, DATA / "A.json")["status"] == "error"
