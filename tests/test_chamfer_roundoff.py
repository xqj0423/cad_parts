"""Geometric readback uncertainty is not an extra drawing tolerance."""

import hashlib
import math
import os
from fractions import Fraction
from pathlib import Path

import pytest

from cadparts import spec_v2, verify as v
from cadparts.holes import Unsupported
from scripts.hole_cases import design


Y, Z = "d_y_mm", "d_z_mm"
TOL = 0.05
PUBLIC_STEP_ENV = "CADPARTS_PUBLIC_C05_STEP"
# Frozen manifest: hash the real external input, never generate its replacement.
PUBLIC_C05_SHA256 = "bb678e5783a16ece7cefe9f67152cab0829cecdbe4ac60e76669a91c6e6518df"
# The positive equalities were false failures with the first-round implementation.
BOUNDARIES = [
    (Y, 7.94999, "fail"), (Y, 7.95, "pass"),
    (Y, 8.05, "pass"), (Y, 8.05001, "fail"),
    (Z, 3.94999, "fail"), (Z, 3.95, "pass"),
    (Z, 4.05, "pass"), (Z, 4.05001, "fail"),
]


def _frac(value):
    return Fraction(str(value))


def _drawing(*, sy=0.0, sz=20.0, dy=8, dz=4):
    spec = design()
    spec.update(
        chamfer={
            "edge_start_mm": [0, sy, sz], "edge_end_mm": [70, sy, sz],
            "y_normal": "-Y", "z_normal": "+Z", Y: dy, Z: dz,
        },
        chamfer_tolerance_mm=TOL,
    )
    return spec


def _expected_budget(support, ridge):
    raw = 64 * (math.ulp(support) + math.ulp(ridge))
    return raw if raw <= 1e-10 else 0.0


def _readback(*, sy=0.0, sz=20.0, ry=8.000000000000062, rz=15.99999999999999):
    # Same two endpoint/leg relations and decimal leg values as the observed
    # +6.2e-14 (Y), +1e-14 mm (Z) residuals; this is NOT claimed to be STEP I/O.
    def line(y, z):
        return [[0.0, y, z], [70.0, y, z]]

    dy = float(_frac(ry) - _frac(sy))
    dz = float(_frac(sz) - _frac(rz))
    length = math.hypot(dy, dz)
    return {
        "status": "measured", Y: dy, Z: dz,
        "evidence": {
            "virtual_edge": line(sy, sz), "on_y_support": line(sy, rz),
            "on_z_support": line(ry, sz), "y_normal": "-Y", "z_normal": "+Z",
            "bevel_normal": [0.0, -dz / length, dy / length],
            "leg_roundoff_mm": {Y: _expected_budget(sy, ry), Z: _expected_budget(sz, rz)},
        },
    }


def _check(check, issues, axis, nominal, wanted, signature):
    observed = check["actual"][axis]
    delta = _frac(observed) - _frac(nominal)
    assert check["status"] == wanted
    assert check["actual"]["status"] == "measured"
    assert check["tolerance_mm"] == TOL
    assert check["deviation_mm"][axis] == float(delta)  # not clipped to +/- 0.05
    assert check["roundoff_budget_mm"][axis] == signature
    assert check["boundary_resolved"][axis] is (wanted == "pass" and abs(delta) > _frac(TOL))
    if wanted == "fail":
        (issue,) = [i for i in issues if i["kind"] == axis]
        assert issue["deviation"] == float(delta)
        assert issue["tolerance"] == TOL
    else:
        assert not [i for i in issues if i["kind"] in (Y, Z)]
    return delta


@pytest.mark.parametrize("axis,nominal,wanted", BOUNDARIES)
def test_recorded_readback_preserves_raw_signed_residual(axis, nominal, wanted):
    measured = _readback()
    req = _drawing()["chamfer"]
    req[axis] = nominal
    check, issues = spec_v2._compare_chamfer(req, measured, TOL)
    assert (measured[Y], measured[Z]) == (8.000000000000062, 4.00000000000001)
    assert check["actual"][axis] == measured[axis]
    delta = _check(check, issues, axis, nominal, wanted, measured["evidence"]["leg_roundoff_mm"][axis])
    if (axis, nominal) == (Y, 7.95):
        assert delta == _frac("0.050000000000062") and check["boundary_resolved"][Y]
    if (axis, nominal) == (Z, 3.95):
        assert delta == _frac("0.05000000000001") and check["boundary_resolved"][Z]


@pytest.fixture(scope="module")
def public_c05():
    configured = os.environ.get(PUBLIC_STEP_ENV)
    if configured is None:
        pytest.skip(f"set {PUBLIC_STEP_ENV} to the frozen public C05 STEP for real-file acceptance")
    path = Path(configured)
    assert path.is_file(), f"configured public STEP does not exist: {path}"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == PUBLIC_C05_SHA256, (
        "expected frozen public C05 STEP bytes (not synthetic, ADV09, or a re-export)"
    )
    return path


@pytest.mark.parametrize("axis,nominal,wanted", BOUNDARIES)
def test_public_c05_round_trip_at_signed_boundaries(public_c05, axis, nominal, wanted):
    spec = _drawing()
    spec["chamfer"][axis] = nominal
    report = v.verify(public_c05, spec)  # real import, shape extraction, and comparison
    assert report["status"] == report["chamfer_status"] == wanted
    check = report["chamfer_check"]
    evidence = check["evidence"]
    assert (evidence["y_normal"], evidence["z_normal"]) == ("-Y", "+Z")
    for leg, idx, ridge_name, base in ((Y, 1, "on_z_support", 8), (Z, 2, "on_y_support", 4)):
        support = evidence["virtual_edge"][0][idx]
        ridge = evidence[ridge_name][0][idx]
        assert evidence["virtual_edge"][1][idx] == support
        assert evidence[ridge_name][1][idx] == ridge
        assert check["actual"][leg] == float(abs(_frac(support) - _frac(ridge)))
        assert check["actual"][leg] == pytest.approx(base, rel=0, abs=1e-10)
        budget = _expected_budget(support, ridge)
        assert 0 < budget == evidence["leg_roundoff_mm"][leg]
    _check(check, report["issues"], axis, nominal, wanted, evidence["leg_roundoff_mm"][axis])


def test_negative_outward_residual_on_unrelated_dimensions_and_translated_datum():
    measured = _readback(sy=25.0, ry=30.999999999999982, rz=17.5)
    req = _drawing(sy=25.0, dy=6.05, dz=2.5)["chamfer"]
    check, issues = spec_v2._compare_chamfer(req, measured, TOL)
    delta = _check(check, issues, Y, req[Y], "pass", measured["evidence"]["leg_roundoff_mm"][Y])
    assert delta == _frac("-0.050000000000018") and check["boundary_resolved"][Y]


def test_missing_budget_preserves_old_strict_comparison():
    measured = _readback()
    del measured["evidence"]["leg_roundoff_mm"]
    req = _drawing(dy=7.95)["chamfer"]
    check, issues = spec_v2._compare_chamfer(req, measured, TOL)
    assert check["status"] == "fail" and [i["kind"] for i in issues] == [Y]
    assert check["deviation_mm"][Y] == float(_frac("0.050000000000062"))


@pytest.mark.parametrize("mutate", [
    lambda e: e["leg_roundoff_mm"].pop(Z),
    lambda e: e["leg_roundoff_mm"].update({Y: -1e-13}),
    lambda e: e["leg_roundoff_mm"].update({Y: True}),
    lambda e: e["leg_roundoff_mm"].update({Y: "1e-13"}),
    lambda e: e["leg_roundoff_mm"].update({Y: float("nan")}),
    lambda e: e["leg_roundoff_mm"].update({Y: float("inf")}),
    lambda e: e["leg_roundoff_mm"].update({Y: 1e-5}),
    lambda e: e["leg_roundoff_mm"].update({Y: 2 * e["leg_roundoff_mm"][Y]}),
    lambda e: e["on_z_support"][1].__setitem__(1, 8.1),
])
def test_invalid_or_unsubstantiated_budget_cannot_turn_failure_into_pass(mutate):
    measured = _readback()
    mutate(measured["evidence"])
    with pytest.raises(Unsupported):
        spec_v2._compare_chamfer(_drawing(dy=7.95)["chamfer"], measured, TOL)


def test_fabricated_leg_cannot_borrow_genuine_endpoint_budget():
    measured = _readback()
    measured[Y] = 8.0
    with pytest.raises(Unsupported):
        spec_v2._compare_chamfer(_drawing(dy=7.95)["chamfer"], measured, TOL)


@pytest.mark.parametrize("nominal,limit", [
    (7.949999999998, TOL),  # excess is above measured ULP budget, below relative ceiling
    (7.99999999, 1e-8),  # excess is below measured ULP budget, above relative ceiling
])
def test_neither_readback_budget_nor_relative_ceiling_alone_is_enough(nominal, limit):
    measured = _readback()
    req = _drawing(dy=nominal)["chamfer"]
    excess = abs(_frac(measured[Y]) - _frac(nominal)) - _frac(limit)
    budget = _frac(measured["evidence"]["leg_roundoff_mm"][Y])
    ceiling = _frac(limit) / 1_000_000
    assert min(budget, ceiling) < excess <= max(budget, ceiling)
    check, issues = spec_v2._compare_chamfer(req, measured, limit)
    assert check["status"] == "fail" and [i["kind"] for i in issues] == [Y]
    assert check["boundary_resolved"][Y] is False


def test_coarse_world_coordinates_do_not_buy_a_capped_allowance():
    sy, ry = 32768.0, 32776.00000000001
    measured = _readback(sy=sy, ry=ry)
    assert 64 * (math.ulp(sy) + math.ulp(ry)) > 1e-10
    assert measured["evidence"]["leg_roundoff_mm"][Y] == 0
    req = _drawing(sy=sy, dy=7.95)["chamfer"]
    excess = abs(_frac(measured[Y]) - _frac(req[Y])) - _frac(TOL)
    assert 0 < excess < _frac("1e-10")
    check, issues = spec_v2._compare_chamfer(req, measured, TOL)
    _check(check, issues, Y, 7.95, "fail", 0)
