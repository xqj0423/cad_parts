"""Strict drawing contract and one-to-one association, independent of STEP import."""

import math

from .contract import MAX_HOLES, _delta, _keys, _number, effective_tolerances
from .holes import Unsupported

TOLS = (
    "position_tolerance_mm",
    "diameter_tolerance_mm",
    "depth_tolerance_mm",
    "angle_tolerance_deg",
)


def validate(spec):

    fields = ["version", "frame", "units", "holes", *TOLS]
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
        _keys(h, ("x", "y", "z", "opening", "through", "type", "stages"))
        for k in "xyz":
            _number(h[k], k)
        if h["opening"] not in ("+Z", "-Z") or type(h["through"]) is not bool:
            raise ValueError("invalid opening or through")
        stages = h["stages"]
        if not isinstance(stages, list) or not stages:
            raise ValueError("expected nonempty stages")
        for i, s in enumerate(stages):
            _keys(s, ("diameter", "depth"))
            for k in s:
                _number(s[k], k, positive=True)
            if i and stages[i - 1]["diameter"] == s["diameter"]:
                raise ValueError("combine equal adjacent diameters")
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
    graph = {}
    for i, e in enumerate(expected):
        choices = {j for j in range(len(actual)) if distances[i, j] <= tol}
        # Distinguish opposed bores on a shared axis. Keep isolated reversals for diagnosis.
        if len(choices) > 1:
            same = {j for j in choices if actual[j]["opening"] == e["opening"]}
            if same:
                choices = same
        if choices:
            graph[i] = choices
    pairs = {}
    while graph:
        forced = next((i for i, c in graph.items() if len(c) == 1), None)
        if forced is None or any(not c for c in graph.values()):
            raise Unsupported(
                f"ambiguous one-to-one position zones at expected indices {sorted(graph)}"
            )
        j = graph.pop(forced).pop()
        pairs[forced] = j
        for choices in graph.values():
            choices.discard(j)
    return pairs, distances


def compare(actual, spec):

    validate(spec)
    tol = effective_tolerances(spec)
    expected, got = spec["holes"], actual["holes"]
    pairs, distances = associate(expected, got, tol[TOLS[0]])
    issues = []
    matches = []

    def check(kind, e, a, limit=None, diff=None, i=None, j=None, stage=None):
        if limit is not None and diff is None:
            diff = _delta(a, e)
        if abs(diff) > limit if limit is not None else a != e:
            h = got[j] if j is not None else expected[i] if i is not None else None
            issues.append(
                dict(
                    kind=kind,
                    expected_index=i,
                    measured_index=j,
                    stage=stage,
                    feature=h["type"] if h else "solid",
                    location=[h[k] for k in "xyz"] if h else None,
                    expected=e,
                    actual=a,
                    deviation=diff,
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
            math.fsum(s["depth"] for s in e["stages"]),
            a["depth"],
            tol[TOLS[2]],
            i=i,
            j=j,
        )
        check("stage_count", len(e["stages"]), len(a["stages"]), 0, i=i, j=j)
        for n, (s, r) in enumerate(zip(e["stages"], a["stages"])):
            for k, t in zip(("diameter", "depth"), TOLS[1:3]):
                check("stage_" + k, s[k], r[k], tol[t], i=i, j=j, stage=n)
    return dict(
        status="fail" if issues else "pass",
        measured=actual,
        effective_tolerances=tol,
        matches=matches,
        issues=issues,
    )
