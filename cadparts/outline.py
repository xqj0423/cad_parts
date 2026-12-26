"""Independent XY boundary contract for constant-section Z extrusions."""

import math
from decimal import Decimal

from build123d import GeomType
from nanocct.BRep import BRep_Tool
from nanocct.BRepTools import BRepTools_WireExplorer

from .contract import _delta, _keys, _number

MAX_EDGES = 256


def point(p):
    if not isinstance(p, list) or len(p) != 2:
        raise ValueError("expected [x, y] in outline")
    for v in p:
        _number(v, "outline coordinate")


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def intersects(a, b, c, d):
    for i in (0, 1):
        if max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]):
            return False
    return cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0


def corners(points):
    """Drop redundant straight-line splits only. Reject self-touch and backtracking."""
    if not isinstance(points, list) or not 3 <= len(points) <= MAX_EDGES:
        raise ValueError("outline requires 3..256 vertices, implicit closure")
    for p in points:
        point(p)
    if len(set(map(tuple, points))) != len(points):
        raise ValueError("duplicate outline vertex")
    xy = [tuple(Decimal(str(v)) for v in p) for p in points]
    keep = []
    n = len(xy)
    for i, b in enumerate(xy):
        a, c = xy[i - 1], xy[(i + 1) % n]
        if cross(a, b, c):
            keep.append(points[i])
        elif any(not min(a[k], c[k]) <= b[k] <= max(a[k], c[k]) for k in (0, 1)):
            raise ValueError("outline doubles back")
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if intersects(b, c, xy[j], xy[(j + 1) % n]):
                raise ValueError("self-intersecting outline")
    if len(keep) < 3:
        raise ValueError("degenerate outline")
    return keep


def validate(profile):
    if not isinstance(profile, dict):
        raise ValueError("expected outline object")
    if profile.get("type") == "polygon":
        _keys(profile, ("type", "vertices"))
        corners(profile["vertices"])
    elif profile.get("type") == "circle":
        _keys(profile, ("type", "center", "radius"))
        point(profile["center"])
        _number(profile["radius"], "outline radius", positive=True)
    else:
        raise ValueError("expected circle or polygon outline")


def profile_of(wire, join):
    edges = wire.edges()
    if not wire.is_closed or not 1 <= len(edges) <= MAX_EDGES:
        raise ValueError("open or oversized outer wire")
    if all(e.geom_type == GeomType.LINE for e in edges):
        path = BRepTools_WireExplorer(wire.wrapped)
        vertices = []
        while path.More():
            v = BRep_Tool.Pnt_s(path.CurrentVertex())
            vertices.append([v.X(), v.Y()])
            path.Next()
        if len(vertices) != len(edges):
            raise ValueError("incomplete outer wire walk")
        return dict(type="polygon", vertices=corners(vertices))
    if all(e.geom_type == GeomType.CIRCLE for e in edges):
        center = edges[0].arc_center
        radius = edges[0].radius
        if (
            all(
                (e.arc_center - center).length <= join
                and abs(e.radius - radius) <= join
                for e in edges
            )
            and abs(wire.length - math.tau * radius) <= join
        ):
            return dict(type="circle", center=[center.X, center.Y], radius=radius)
    raise ValueError("outer boundary must be a straight polygon or full circle")


def distance(a, b):
    return math.hypot(_delta(a[0], b[0]), _delta(a[1], b[1]))


def discrepancy(expected, actual):
    """Return mismatch kind, nonnegative distance (or None), and witness XY."""
    if expected["type"] != actual["type"]:
        return "outline_type", None, None
    if expected["type"] == "circle":
        shift = distance(expected["center"], actual["center"])
        radius = abs(_delta(actual["radius"], expected["radius"]))
        return (
            "outline_position",
            float(Decimal(str(shift)) + Decimal(str(radius))),
            actual["center"],
        )
    a, b = expected["vertices"], actual["vertices"]
    n = len(a)
    if len(b) != n:
        return "outline_corner_count", None, None
    # No fitting or translation. Both traversals and all starting corners are equivalent.
    best = math.inf
    witness = None
    for direction in (1, -1):
        for start in range(n):
            worst = -1
            for i, p in enumerate(a):
                q = b[(start + direction * i) % n]
                delta = distance(p, q)
                if delta > worst:
                    worst, where = delta, q
                if worst >= best:
                    break
            if worst < best:
                best, witness = worst, where
    return "outline_position", best, witness


def measure(caps, join):
    """Only external planar regions qualify. Bore floors and shoulders are excluded."""
    if len(caps) != 2:
        return dict(reason="expected exactly two external planar regions")
    lower, upper = sorted(caps, key=lambda cap: cap[0])
    if lower[1] != -1 or upper[1] != 1 or upper[0] - lower[0] <= join:
        return dict(reason="invalid external cap directions or separation")
    try:
        profiles = [profile_of(c[2], join) for c in (lower, upper)]
        _, error, _ = discrepancy(*profiles)
        if error is None or error > join:
            return dict(reason="inconsistent cap outlines")
        return dict(
            profiles=profiles,
            planes_z=[lower[0], upper[0]],
            regions=[lower[3], upper[3]],
        )
    except (ValueError, RuntimeError) as exc:
        return dict(reason=str(exc))


def compare(expected, measured, tolerance):
    nominal = expected.copy()
    if nominal["type"] == "polygon":
        nominal["vertices"] = corners(nominal["vertices"])
    checks = [discrepancy(nominal, p) for p in measured["profiles"]]
    index = max(
        range(2), key=lambda i: math.inf if checks[i][1] is None else checks[i][1]
    )
    kind, delta, where = checks[index]
    actual = measured["profiles"][index]
    z = measured["planes_z"][index]
    return dict(
        kind=kind,
        feature="outline",
        stage=None,
        expected_index=None,
        measured_index=None,
        expected=nominal,
        actual=actual,
        location=[*where, z] if where else None,
        plane_z=z,
        faces=measured["regions"][index],
        deviation=delta,
        tolerance=tolerance if delta is not None else None,
        basis="same profile type and corner count"
        if delta is None
        else "center distance plus absolute radius deviation"
        if nominal["type"] == "circle"
        else "minimum maximum corresponding corner distance over cyclic orders",
    )
