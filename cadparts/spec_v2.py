"""Strict drawing contract and one-to-one association, independent of STEP import."""

import json
import math
from decimal import Decimal
from fractions import Fraction

from . import outline
from .contract import MAX_HOLES, _delta, _keys, _number, effective_tolerances
from .holes import JOIN, Unsupported

TOLS = (
    "position_tolerance_mm",
    "diameter_tolerance_mm",
    "depth_tolerance_mm",
    "angle_tolerance_deg",
)


_LEGS = ("d_y_mm", "d_z_mm")
_ANGLE_FIELDS = ("angle_deg", "angle_tolerance_deg")


def _validate_chamfer(req, limit):
    """The virtual edge is named in the original frame, not fitted to the model."""
    fields = ("edge_start_mm", "edge_end_mm", "y_normal", "z_normal", *_LEGS)
    if isinstance(req, dict) and any(field in req for field in _ANGLE_FIELDS):
        fields += _ANGLE_FIELDS
    _keys(req, fields)
    for field in ("edge_start_mm", "edge_end_mm"):
        pt = req[field]
        if type(pt) is not list or len(pt) != 3:
            raise ValueError(f"{field} must be a three-coordinate point in mm")
        for value in pt:
            _number(value, field)
    a, b = req["edge_start_mm"], req["edge_end_mm"]
    if not (a[0] < b[0] and a[1:] == b[1:]):
        raise ValueError("chamfer edge must run from smaller to larger X at fixed Y/Z")
    if req["y_normal"] not in ("+Y", "-Y") or req["z_normal"] not in ("+Z", "-Z"):
        raise ValueError("chamfer must name one Y and one Z support with signed normals")
    for k in _LEGS:
        _number(req[k], k, positive=True)
    if "angle_deg" in req:
        nominal, tolerance = (req[field] for field in _ANGLE_FIELDS)
        _number(nominal, "chamfer.angle_deg", positive=True)
        if nominal >= 90:
            raise ValueError("chamfer.angle_deg must be below 90 degrees")
        if (type(tolerance) not in (int, float) or tolerance <= 0
                or (type(tolerance) is float and not math.isfinite(tolerance))):
            raise ValueError("invalid chamfer.angle_tolerance_deg")
        _check_chamfer_feasibility(req, limit)


def _check_chamfer_feasibility(req, limit):
    y, z = (Fraction(str(req[field])) for field in _LEGS)
    t = Fraction(str(limit))
    nominal, tolerance = (Fraction(str(req[field])) for field in _ANGLE_FIELDS)
    # When the lower leg bound is nonpositive, the extreme angle is an
    # open endpoint. A positive nominal ensures the requested interval
    # already intersects (0, 90), so only closed extremes can exclude it.
    if z > t:
        lower = Fraction(str(math.degrees(math.atan2(z - t, y + t))))
        if nominal + tolerance < lower:
            raise ValueError("inconsistent_chamfer_constraints")
    if y > t:
        upper = Fraction(str(math.degrees(math.atan2(z + t, y - t))))
        if nominal - tolerance > upper:
            raise ValueError("inconsistent_chamfer_constraints")


def chamfer_angle_check(req, reason=None):
    required = "angle_deg" in req
    return dict(
        required=required,
        status="unsupported" if required else "not_verified",
        nominal_deg=req.get("angle_deg"),
        tolerance_deg=req.get("angle_tolerance_deg"),
        measured_deg=None,
        deviation_deg=None,
        method=None,
        reason=reason if required else "independent angle omitted from specification",
    )


def chamfer_angle_warning(measured_index=None):
    return dict(code="unverified_dimension", feature="chamfer",
                expected_index=0, measured_index=measured_index, field="angle_deg")


def _compare_chamfer(req, measured, limit):
    """Return the local check and independent issues; never sort the two legs."""
    if not isinstance(measured, dict) or not all(
        k in measured for k in ("status", "evidence", *_LEGS)
    ):
        raise Unsupported("missing directed chamfer measurement")
    state = measured["status"]
    evidence = measured["evidence"]
    if state not in ("measured", "missing") or not isinstance(evidence, dict) or not evidence:
        raise Unsupported("invalid directed chamfer evidence")
    try:
        json.dumps(evidence, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Unsupported("non-JSON directed chamfer evidence") from exc

    actual = {k: measured[k] for k in _LEGS}
    deviation = dict.fromkeys(_LEGS)
    budget_mm = dict.fromkeys(_LEGS, 0.0)
    boundary = dict.fromkeys(_LEGS, False)
    budget_basis = dict.fromkeys(_LEGS, "not measured")
    issues = []

    def issue(kind, expected, observed, delta, tolerance, basis):
        return dict(
            kind=kind,
            feature="chamfer",
            expected_index=0,
            measured_index=0 if state == "measured" else None,
            stage=None,
            location=list(req["edge_start_mm"]),
            expected=expected,
            actual=observed,
            deviation=delta,
            tolerance=tolerance,
            basis=basis,
        )

    if state == "missing":
        if any(actual[k] is not None for k in _LEGS):
            raise Unsupported("missing chamfer cannot have measured legs")
        issues.append(issue("chamfer_presence", "present", "missing", None, None,
                            "specified edge has no matching exterior chamfer"))
    else:
        limit_q = Fraction(str(limit))
        for k in _LEGS:
            try:
                _number(actual[k], k, positive=True)
            except ValueError as exc:
                raise Unsupported(f"invalid measured chamfer {k}") from exc
            # Keep raw signed deviations. Only resolve a positive excess that
            # cannot be distinguished from equality under the local read-back rule.
            delta = Fraction(str(actual[k])) - Fraction(str(req[k]))
            deviation[k] = float(delta)
            budget_mm[k], budget_basis[k] = _leg_readback_budget(k, actual[k], evidence, limit_q)
            excess = abs(delta) - limit_q
            boundary[k] = 0 < excess <= Fraction(str(budget_mm[k]))
            if excess > 0 and not boundary[k]:
                issues.append(issue(k, req[k], actual[k], deviation[k], limit,
                                    "absolute drawing-leg deviation exceeds inclusive limit"))
    result = dict(
        status="fail" if issues else "pass",
        expected=req,
        actual={"status": state, **actual},
        deviation_mm=deviation,
        tolerance_mm=limit,
        roundoff_budget_mm=budget_mm,
        boundary_resolved=boundary,
        roundoff_basis=budget_basis,
        evidence=evidence,
    )
    return result, issues


def _compare_chamfer_angle(req, measurement, check):
    if measurement["status"] == "missing":
        check["reason"] = "specified chamfer is absent"
        return check, None
    value = measurement.get("angle")
    if value is None:
        check["reason"] = measurement.get("angle_reason") or check["reason"]
        return check, None
    if not isinstance(value, dict):
        check["reason"] = "invalid independent angle evidence"
        return check, None
    measured = value.get("degrees")
    budget = value.get("roundoff_deg")
    if (type(measured) not in (float, int) or not 0 < measured < 90
            or type(budget) not in (float, int) or not 0 <= budget <= 1e-10):
        check["reason"] = "invalid independent angle evidence"
        return check, None
    delta = Fraction(str(measured)) - Fraction(str(req["angle_deg"]))
    limit = Fraction(str(req["angle_tolerance_deg"]))
    excess = abs(delta) - limit
    allowance = min(Fraction(str(budget)), limit / 100)
    failed = excess > allowance
    check.update(
        status="fail" if failed else "pass",
        measured_deg=measured,
        deviation_deg=float(delta),
        method="acos_abs_dot_normalized_bevel_and_z_datum",
        reason="absolute angle deviation exceeds inclusive limit" if failed else None,
        roundoff_budget_deg=float(allowance),
        boundary_resolved=0 < excess <= allowance,
    )
    if not failed:
        return check, None
    return check, dict(
        kind="angle_deg", feature="chamfer", expected_index=0, measured_index=0,
        stage=None, location=list(req["edge_start_mm"]), expected=req["angle_deg"],
        actual=measured, deviation=float(delta), tolerance=req["angle_tolerance_deg"],
        basis=check["reason"],
    )


def _leg_readback_budget(leg, measured_leg, evidence, limit_q):
    """Check the producer's per-leg budget against its physical witnesses."""
    if "leg_roundoff_mm" not in evidence:
        return 0.0, "no read-back budget; strict decimal comparison"
    bounds = evidence["leg_roundoff_mm"]
    if not isinstance(bounds, dict) or set(bounds) != set(_LEGS):
        raise Unsupported("invalid directed chamfer leg_roundoff_mm fields")

    axis, ridge = (1, "on_z_support") if leg == "d_y_mm" else (2, "on_y_support")

    def coord(field):
        edge = evidence.get(field)
        if not isinstance(edge, (list, tuple)) or len(edge) != 2 or any(
            not isinstance(pt, (list, tuple)) or len(pt) != 3 for pt in edge
        ):
            raise Unsupported(f"invalid {leg} read-back witness: {field}")
        a, b = (_number(pt[axis], field) for pt in edge)
        if a != b:
            raise Unsupported(f"inconsistent {leg} read-back endpoints: {field}")
        return a

    try:
        support, meet = coord("virtual_edge"), coord(ridge)
        supplied = _number(bounds[leg], f"leg_roundoff_mm.{leg}")
    except ValueError as exc:
        raise Unsupported(f"non-numeric {leg} read-back evidence") from exc
    if measured_leg != abs(_delta(support, meet)):
        raise Unsupported(f"{leg} does not match its physical coordinate difference")

    # Local floating read-back policy, not an OCCT error theorem or a drawing
    # allowance. Large coordinate scales disable it; never clip them to 1e-10.
    raw = 64 * (math.ulp(support) + math.ulp(meet))
    if supplied != (raw if raw <= 1e-10 else 0.0):
        raise Unsupported(f"inconsistent {leg} leg_roundoff_mm")
    if raw > 1e-10:
        return 0.0, "uncapped read-back budget exceeds 1e-10 mm; strict comparison"

    relative_cap = limit_q / 1_000_000
    if Fraction(str(supplied)) <= relative_cap:
        return supplied, "validated support/ridge ULP budget"
    # Use the same decimalized float in the comparison and JSON report, always
    # on or below the exact relative ceiling, even if float(cap) rounds upward.
    applied = float(relative_cap)
    if Fraction(str(applied)) > relative_cap:
        applied = math.nextafter(applied, 0.0)
    return applied, "validated budget capped at one millionth of drawing tolerance"


def validate(spec):

    fields = ["version", "frame", "units", "holes", *TOLS]
    if "chamfer" in spec:
        fields.extend(("chamfer", "chamfer_tolerance_mm"))
        limit = _number(spec.get("chamfer_tolerance_mm"), "chamfer_tolerance_mm", positive=True)
        _validate_chamfer(spec["chamfer"], limit)
        if spec.get("holes") != [] or "outline" in spec:
            raise ValueError("directed chamfer requires holes: [] and no outline")
    if "outline" in spec:
        fields.extend(["outline", "outline_tolerance_mm"])
        outline.validate(spec["outline"])
        _number(spec.get("outline_tolerance_mm"), "outline_tolerance_mm", positive=True)
    if "volume_mm3" in spec:
        fields.extend(["volume_mm3", "volume_tolerance_mm3"])
        for k in fields[-2:]:
            _number(spec[k], k, positive=True)
    _keys(spec, fields)
    if (
        type(spec["version"]) is not int
        or spec["version"] != 2
        or spec["frame"] != "part-xy"
        or spec["units"] != "mm"
    ):
        raise ValueError("expected version 2, mm, part-xy")
    for k in TOLS:
        _number(spec[k], k, positive=True)
    if spec[TOLS[3]] >= 90:
        raise ValueError("angle tolerance must be below 90 degrees")
    if not isinstance(spec["holes"], list) or len(spec["holes"]) > MAX_HOLES:
        raise ValueError("expected at most 500 holes")
    for h in spec["holes"]:
        fields = ["x", "y", "z", "opening", "through", "type", "stages"]
        sink = isinstance(h, dict) and h.get("type") == "countersink"
        if sink:
            dimensions = [k for k in ("outer_diameter_mm", "angle_deg") if k in h]
            if not dimensions:
                raise ValueError(
                    "expected countersink mouth diameter or included angle"
                )
            for k in dimensions:
                _number(h[k], k, positive=True)
            if h.get("angle_deg", 0) >= 180:
                raise ValueError("included angle must be below 180 degrees")
            fields.extend(dimensions)
        _keys(h, fields)
        for k in "xyz":
            _number(h[k], k)
        if h["opening"] not in ("+Z", "-Z") or type(h["through"]) is not bool:
            raise ValueError("invalid opening or through")
        stages = h["stages"]
        if not isinstance(stages, list) or not stages:
            raise ValueError("expected nonempty stages")
        for i, s in enumerate(stages):
            _keys(s, ("depth",) if sink and not i else ("diameter", "depth"))
            for k in s:
                _number(s[k], k, positive=True)
            if i and not sink and stages[i - 1]["diameter"] == s["diameter"]:
                raise ValueError("combine equal adjacent diameters")
        if sink:
            if len(stages) != 2:
                raise ValueError("expected a cone and one cylindrical pilot")
            if (
                "outer_diameter_mm" in h
                and h["outer_diameter_mm"] <= stages[1]["diameter"]
            ):
                raise ValueError("mouth must be wider than pilot")
            continue
        if len(stages) == 1:
            kind = "through" if h["through"] else "blind"
        elif len(stages) == 2 and h["through"]:
            kind = "counterbore"
            if stages[0]["diameter"] <= stages[1]["diameter"]:
                raise ValueError("counterbore starts at larger diameter")
        else:
            kind = "stepped"
        if h["type"] != kind or (
            h["through"] and kind != "counterbore" and h["opening"] != "+Z"
        ):
            raise ValueError("inconsistent type or noncanonical opening")


def associate(expected, actual, tol):

    distances = {
        (i, j): math.hypot(_delta(a["x"], e["x"]), _delta(a["y"], e["y"]))
        for i, e in enumerate(expected)
        for j, a in enumerate(actual)
    }
    # Reserve all unambiguous same-side identities before considering reversals.
    # In a graph with no isolated vertices a unique maximum matching must
    # saturate both sides (an unmatched vertex can swap along any incident edge).
    # A unique perfect matching always has a degree-one left vertex.
    pairs = {}
    available = set(range(len(actual)))
    for same_side in (True, False):
        graph = {}
        for i, e in enumerate(expected):
            if i in pairs:
                continue
            choices = {
                j
                for j in available
                if distances[i, j] <= tol
                and (actual[j]["opening"] == e["opening"]) == same_side
            }
            if choices:
                graph[i] = choices
        while graph:
            forced = next((i for i, c in graph.items() if len(c) == 1), None)
            if forced is None or any(not c for c in graph.values()):
                raise Unsupported(
                    f"ambiguous one-to-one position zones at expected indices {sorted(graph)}"
                )
            j = graph.pop(forced).pop()
            pairs[forced] = j
            available.remove(j)
            for choices in graph.values():
                choices.discard(j)
    return pairs, distances


def _finite_patch_angle(value):
    # Avoid coercing booleans, numeric strings or high-precision decimals to float.
    if isinstance(value, Decimal):
        return value.is_finite()
    return type(value) is int or (type(value) is float and math.isfinite(value))


def compare(actual, spec):

    validate(spec)
    tol = effective_tolerances(spec)
    expected, got = spec["holes"], actual["holes"]
    pairs, distances = associate(expected, got, tol[TOLS[0]])
    issues = []
    matches = []
    warnings = []
    if tol[TOLS[0]] < JOIN:
        warnings.append(
            "position tolerance below topology join threshold; verify source precision"
        )

    def check(kind, e, a, limit=None, diff=None, i=None, j=None, stage=None):
        if limit is not None:
            if diff is None:
                diff = Decimal(str(a)) - Decimal(str(e))
            failed = abs(Decimal(str(diff))) > Decimal(str(limit))
        else:
            failed = a != e
        if failed:
            h = got[j] if j is not None else expected[i] if i is not None else None
            location = [h[k] for k in "xyz"] if h else None
            if stage is not None:
                wall = h["stages"][stage]
                location = [
                    wall["x"],
                    wall["y"],
                    wall["z_max" if h["opening"] == "+Z" else "z_min"],
                ]
            issues.append(
                dict(
                    kind=kind,
                    expected_index=i,
                    measured_index=j,
                    stage=stage,
                    feature=h["type"] if h else "solid",
                    location=location,
                    expected=float(e) if isinstance(e, Decimal) else e,
                    actual=a,
                    deviation=float(diff) if isinstance(diff, Decimal) else diff,
                    tolerance=limit,
                    basis="absolute deviation exceeds inclusive limit"
                    if limit is not None
                    else "required identity or presence differs",
                )
            )

    if "volume_mm3" in spec:
        check(
            "volume",
            spec["volume_mm3"],
            actual["volume_mm3"],
            tol["volume_tolerance_mm3"],
        )
    missing = set(range(len(expected))) - pairs.keys()
    extra = set(range(len(got))) - set(pairs.values())
    for i in sorted(missing):
        check("missing", expected[i], None, i=i)
    for j in sorted(extra):
        check("extra", None, got[j], j=j)
    if len(missing) == len(extra) == 1:
        i, j = next(iter(missing)), next(iter(extra))
        check(
            "unmatched_xy_distance",
            [expected[i][k] for k in "xy"],
            [got[j][k] for k in "xy"],
            tol[TOLS[0]],
            distances[i, j],
            i,
            j,
        )
    for i, j in sorted(pairs.items()):
        e, a = expected[i], got[j]
        matches.append(
            dict(expected_index=i, measured_index=j, offset_mm=distances[i, j])
        )
        for k in ("type", "through"):
            check(k, e[k], a[k], i=i, j=j)
        check(
            "opening_deg",
            e["opening"],
            a["opening"],
            tol[TOLS[3]],
            0 if e["opening"] == a["opening"] else 180,
            i,
            j,
        )
        check("opening_z", e["z"], a["z"], tol[TOLS[0]], i=i, j=j)
        check(
            "depth",
            sum(Decimal(str(s["depth"])) for s in e["stages"]),
            a["depth"],
            tol[TOLS[2]],
            i=i,
            j=j,
        )
        check("stage_count", len(e["stages"]), len(a["stages"]), 0, i=i, j=j)
        if e["type"] == a["type"] == "countersink":
            for k, t in (("angle_deg", TOLS[3]), ("outer_diameter_mm", TOLS[1])):
                if k not in e:
                    warnings.append(
                        {
                            "code": "unverified_dimension",
                            "feature": "countersink",
                            "expected_index": i,
                            "measured_index": j,
                            "field": k,
                        }
                    )
                    continue
                value = a[k]
                if k == "angle_deg":
                    angles = a.get("patch_angles_deg")
                    if (
                        not isinstance(angles, (list, tuple))
                        or not angles
                        or len(angles) != len(a["stages"][0]["faces"])
                    ):
                        raise Unsupported("incomplete countersink angle evidence")
                    if not all(_finite_patch_angle(angle) for angle in angles):
                        raise Unsupported("invalid countersink angle evidence")
                    nominal = Decimal(str(e[k]))
                    # Equal absolute deviations select the larger angle.
                    value = max(
                        angles,
                        key=lambda angle: (abs(Decimal(str(angle)) - nominal), angle),
                    )
                check(k, e[k], value, tol[t], i=i, j=j, stage=0)
        for n, (s, r) in enumerate(zip(e["stages"], a["stages"])):
            if n:
                offset = math.hypot(_delta(r["x"], e["x"]), _delta(r["y"], e["y"]))
                check(
                    "stage_position",
                    [e["x"], e["y"]],
                    [r["x"], r["y"]],
                    tol[TOLS[0]],
                    offset,
                    i,
                    j,
                    n,
                )
            for k, t in zip(("diameter", "depth"), TOLS[1:3]):
                if k in s:
                    check("stage_" + k, s[k], r[k], tol[t], i=i, j=j, stage=n)
    chamfer_status = "not_verified"
    chamfer_check = None
    angle_check = None
    if "chamfer" in spec:
        chamfer_check, chamfer_issues = _compare_chamfer(
            spec["chamfer"], actual.get("chamfer"), tol["chamfer_tolerance_mm"]
        )
        chamfer_status = chamfer_check["status"]
        issues.extend(chamfer_issues)
        angle_check = chamfer_angle_check(
            spec["chamfer"], "independent chamfer angle measurement unavailable"
        )
        if angle_check["required"]:
            measurement = actual["chamfer"]
            angle_check, angle_issue = _compare_chamfer_angle(
                spec["chamfer"], measurement, angle_check
            )
            if angle_issue:
                issues.append(angle_issue)
                chamfer_status = "fail"
            if angle_check["status"] == "unsupported":
                measured_index = 0 if measurement["status"] == "measured" else None
                warnings.append(chamfer_angle_warning(measured_index))
                if chamfer_status == "pass":
                    chamfer_status = "unsupported"
        chamfer_check["angle_check"] = angle_check
    outline_status = "not_verified"
    outline_check = None
    if "outline" in spec:
        measured = actual.get("outline", {})
        if "profiles" not in measured:
            raise Unsupported(measured.get("reason", "outline not measured"))
        limit = tol["outline_tolerance_mm"]
        outline_check = outline.compare(spec["outline"], measured, limit)
        deviation = outline_check["deviation"]
        if deviation is None or deviation > limit:
            issues.append(outline_check)
            outline_status = "fail"
        else:
            outline_status = "pass"
    return dict(
        status="fail" if issues else "unsupported" if chamfer_status == "unsupported" else "pass",
        outline_status=outline_status,
        chamfer_status=chamfer_status,
        chamfer_check=chamfer_check,
        outline_check=outline_check,
        measured=actual,
        effective_tolerances=tol,
        warnings=warnings,
        matches=matches,
        issues=issues,
    )
