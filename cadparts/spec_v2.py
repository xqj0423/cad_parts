"""Strict drawing contract and one-to-one association, independent of STEP import."""

import math
from decimal import Decimal

from . import outline
from .contract import MAX_HOLES, _delta, _keys, _number, effective_tolerances
from .holes import JOIN, Unsupported

TOLS = (
    "position_tolerance_mm",
    "diameter_tolerance_mm",
    "depth_tolerance_mm",
    "angle_tolerance_deg",
)


def validate(spec):

    fields = ["version", "frame", "units", "holes", *TOLS]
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
        status="fail" if issues else "pass",
        outline_status=outline_status,
        outline_check=outline_check,
        measured=actual,
        effective_tolerances=tol,
        warnings=warnings,
        matches=matches,
        issues=issues,
    )
