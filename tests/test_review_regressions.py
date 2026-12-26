"""Review regressions. Construct fresh solids and independent drawing dimensions."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import Box, Cylinder, Pos, export_step, import_step
from build123d.topology import SkipClean

from cadparts.verify import check_file, verify
from scripts.hole_cases import design, requirement


def roundtrip(tmp_path, part, spec):
    path = tmp_path / "candidate.step"
    export_step(part, path)
    path.with_suffix(".json").write_text(json.dumps(spec))
    return check_file(path, path.with_suffix(".json"))


@pytest.mark.parametrize(
    "feature,status",
    [
        ("window", "unsupported"),
        ("window_and_bore", "unsupported"),
        ("pocket", "unsupported"),
        ("side", "unsupported"),
        ("notch", "pass"),
        ("boss", "pass"),
        ("split_bore", "pass"),
        ("plain", "pass"),
    ],
)
def test_seam(tmp_path, feature, status):
    with SkipClean():
        halves = []
        for x in (-10, 10):
            half = Pos(x, 0, 10) * Box(20, 40, 20)
            if feature.startswith("window"):
                half -= Box(8, 8, 60)
            if feature == "pocket":
                half -= Pos(0, 0, 20) * Box(8, 8, 10)
            if feature == "side":
                half -= Pos(0, 0, 10) * Box(8, 60, 8)
            if feature == "notch":
                half -= Pos(0, 20, 10) * Box(8, 8, 40)
            if feature == "split_bore":
                half -= Pos(0, 0, 10) * Cylinder(3, 30)
            halves.append(half)
        part = halves[0] + halves[1]
        if feature == "window_and_bore":
            part -= Pos(12, 0, 10) * Cylinder(3, 30)
        if feature == "boss":
            part += Pos(0, 0, 22) * Cylinder(4, 6)
    spec = design()
    if feature in ("split_bore", "window_and_bore"):
        spec = design(
            requirement("through", (6, 20), x=12 if feature == "window_and_bore" else 0)
        )
    r = roundtrip(tmp_path, part, spec)
    assert r["status"] == status, r
    if feature == "window":
        m = import_step(tmp_path / "candidate.step")
        assert len(m.faces()) > 10 and m.volume == pytest.approx(30720)


@pytest.mark.parametrize("damage", ["syntax", "reference"])
def test_recoverable_errors(tmp_path, damage):
    data = Path("examples/v2/C1.step").read_bytes()
    if damage == "syntax":
        changed = data.replace(b"DATA;", b"DATA;\n#99999 = BROKEN(,;\n")
    else:
        changed = re.sub(
            rb"(ADVANCED_BREP_SHAPE_REPRESENTATION\('',\(#[0-9]+,#[0-9]+)\)",
            rb"\1,#999999)",
            data,
        )
    assert changed != data
    p = tmp_path / "damaged.step"
    p.write_bytes(changed)
    assert len(import_step(p).solids()) == 1
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cadparts",
            "verify",
            p,
            "--spec",
            "examples/v2/C1.json",
        ],
        capture_output=True,
        timeout=120,
    )
    report = json.loads(proc.stdout)
    assert (proc.returncode, report["status"]) == (2, "error")
    assert damage in report["reason"].lower()


@pytest.mark.parametrize(
    "height,expected",
    [(20.15, "pass"), (20.25, "pass"), (20.14999, "fail"), (20.25001, "fail")],
)
def test_decimal_chain(tmp_path, height, expected):
    plate = Pos(0, 0, height / 2) * Box(40, 40, height)
    plate -= Pos(0, 0, 10) * Cylinder(3, 30)
    plate -= Pos(0, 0, height) * Cylinder(6, 8.2)
    h = requirement("counterbore", (12, 4.1), (6, 16.1))
    h["z"] = height
    r = roundtrip(tmp_path, plate, design(h))
    assert r["status"] == expected, r
    if expected == "fail":
        assert any(i["kind"] == "depth" and i["expected"] == 20.2 for i in r["issues"])


@pytest.mark.parametrize("reverse", [False, True])
def test_missing_opposed(reverse):
    holes = [requirement("blind", (6, 8), side=s) for s in ("+Z", "-Z")]
    if reverse:
        holes.reverse()
    result = verify("examples/v2/B1.step", design(*holes))
    assert result["status"] == "fail"
    (issue,) = result["issues"]
    assert issue["kind"] == "missing" and issue["expected"]["opening"] == "-Z"


@pytest.mark.parametrize("tol,status", [(2e-7, "fail"), (8e-7, "pass"), (0.01, "pass")])
def test_stage_position(tmp_path, tol, status):
    plate = (
        Pos(0, 0, 10) * Box(40, 40, 20)
        - Pos(8e-7, 0, 10) * Cylinder(3, 24)
        - Pos(0, 0, 19) * Cylinder(6, 6)
    )
    spec = design(requirement("counterbore", (12, 4), (6, 16)))
    spec["position_tolerance_mm"] = tol
    result = roundtrip(tmp_path, plate, spec)
    assert result["status"] == status, result
    assert bool(result["warnings"]) == (tol < 1e-6)
    h = result["measured"]["holes"][0]
    assert h["stages"][1]["x"] == pytest.approx(8e-7, abs=1e-12)
    assert h["max_axis_drift_mm"] == pytest.approx(8e-7, abs=1e-12)
    if status == "fail":
        (issue,) = result["issues"]
        assert issue["kind"] == "stage_position" and issue["stage"] == 1


def test_contribution_counts():
    from scripts.score_holes import breakdown

    rows = {
        "a": dict(result="TP", details=["volume"], no_volume="FN"),
        "b": dict(result="TP", details=["depth"], no_volume="TP"),
        "c": dict(result="TP", details=["volume", "depth"], no_volume="TP"),
        "d": dict(result="unsupported", details="no geometry", no_volume="unsupported"),
    }
    assert breakdown(rows) == dict(
        no_volume_counts={"TP": 2, "FN": 1, "unsupported": 1},
        detected_by=dict(volume_only=1, holes_only=1, both=1),
    )


def test_extra_opposed(tmp_path):
    part = (
        Pos(0, 0, 10) * Box(40, 40, 20)
        - Pos(0, 0, 17) * Cylinder(3, 10)
        - Pos(0, 0, 3) * Cylinder(3, 10)
    )
    result = roundtrip(tmp_path, part, design(requirement("blind", (6, 8))))
    assert result["status"] == "fail"
    (issue,) = result["issues"]
    assert issue["kind"] == "extra" and issue["actual"]["opening"] == "-Z"
