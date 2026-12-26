import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from cadparts import verify as v
from cadparts.spec_v2 import associate
from scripts.hole_cases import cases, design, requirement, write_case


@pytest.mark.parametrize("case", list(cases()), ids=lambda c: c[0])
def test_roundtrip(tmp_path, case):
    name, _, _, expected = case
    path = write_case(tmp_path, case)
    report = v.check_file(path, path.with_suffix(".json"))
    assert report["status"] == expected, report
    if expected in ("unsupported", "error"):
        assert report["reason"]
        return
    holes = report["measured"]["holes"]
    assert len({m["measured_index"] for m in report["matches"]}) == len(
        report["matches"]
    )
    if name in ("B1", "B4-volume"):
        assert report["measured"]["volume_mm3"] == pytest.approx(
            50 * 40 * 20 - 72 * math.pi
        )
    if name == "S2-order":
        assert [s["diameter"] for s in holes[0]["stages"]] == [10, 14, 6]
    if name == "T2-split":
        assert len(holes[0]["stages"][0]["faces"]) == 2
    if name.startswith("W"):
        assert len(holes) == 2 and all(
            h["evidence"]["termination"] == "floor" for h in holes
        )
    if name == "C2-inverted":
        assert holes[0]["opening"] == "-Z"
        assert report["issues"][0]["deviation"] == 180
    if name == "C3-diameter":
        (issue,) = report["issues"]
        assert (issue["stage"], issue["deviation"], issue["tolerance"]) == (
            0,
            0.12,
            0.05,
        )
    for issue in report["issues"]:
        assert {
            "kind",
            "expected",
            "actual",
            "location",
            "basis",
            "deviation",
            "tolerance",
            "feature",
        } <= issue.keys()


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", 3),
        ("version", True),
        ("units", "in"),
        ("holes", None),
        ("depth_tolerance_mm", 0),
        ("angle_tolerance_deg", 90),
        ("position_tolerance_mm", float("inf")),
        ("extra", 1),
    ],
)
def test_contract(field, value):
    d = design()
    d[field] = value
    with pytest.raises(ValueError):
        v.validate(d)


@pytest.mark.parametrize(
    "field,value",
    [("through", 1), ("opening", "Z"), ("type", "blind"), ("stages", []), ("z", False)],
)
def test_feature_contract(field, value):
    h = requirement("through", (6, 20))
    h[field] = value
    with pytest.raises(ValueError):
        v.validate(design(h))


def test_forced_matching():
    def point(x):
        return dict(x=x, y=0, opening="+Z")

    assert associate([point(1), point(0)], [point(0), point(2)], 1)[0] == {0: 1, 1: 0}
    with pytest.raises(v.Unsupported):
        associate([point(1), point(0)], [point(0)], 1)


@pytest.mark.parametrize("stem,count", [("A", 4), ("K", 3)])
def test_sw_split(stem, count):
    path = Path("examples/witness") / (stem + ".step")
    holes = v.extract(v.load_step(path))["holes"]
    assert len(holes) == count
    assert all(len(h["stages"][0]["faces"]) == 2 for h in holes)


@pytest.mark.parametrize(
    "case,code", [("C1", 0), ("C3-diameter", 1), ("broken", 2), ("U1-sealed", 3)]
)
def test_process(tmp_path, case, code):
    if case == "broken":
        path = tmp_path / "broken.step"
        path.write_bytes(
            b"ISO-10303-21; HEADER; ENDSEC; DATA; nonsense ENDSEC; END-ISO-10303-21;"
        )
    else:
        path = write_case(tmp_path, next(c for c in cases() if c[0] == case))
    args = (
        ["verify", path, "--spec", path.with_suffix(".json")]
        if code == 1
        else ["inspect", path]
    )
    proc = subprocess.run(
        [sys.executable, "-m", "cadparts", *args, "--explain"],
        capture_output=True,
        timeout=150,
    )
    assert proc.returncode == code and v.EXIT[json.loads(proc.stdout)["status"]] == code
    assert proc.stderr
    if code == 1:
        assert b"+0.12" in proc.stderr


def test_mixed_batch(tmp_path, capsys):
    from argparse import Namespace
    from shutil import copyfile

    for ext in ("step", "json"):
        copyfile(Path("examples/witness") / f"A.{ext}", tmp_path / f"A.{ext}")
    for case in cases():
        if case[0] in ("C1", "C3-diameter", "U3-ring"):
            write_case(tmp_path, case)
    assert v.run_batch(Namespace(directory=tmp_path)) == 3
    results = json.loads(capsys.readouterr().out)["results"]
    assert {k: r["status"] for k, r in results.items()} == {
        "A": "pass",
        "C1": "pass",
        "C3-diameter": "fail",
        "U3-ring": "unsupported",
    }


def test_v2_volume_and_no_implicit_spec():
    model = v.load_step("examples/v2/C1.step")
    actual = v.extract(model)
    with pytest.raises(ValueError):
        v.validate(actual)
    spec = v.read_spec("examples/v2/C1.json")
    spec.update(volume_mm3=40000, volume_tolerance_mm3=0.01)
    (issue,) = v.compare(actual, spec)["issues"]
    assert issue["kind"] == "volume"
    assert issue["deviation"] == pytest.approx(-math.pi * (36 * 4 + 9 * 16))
