"""Certify a narrow family of hole-free prisms before measuring a named bevel.

All coordinates stay in the STEP frame.  Face indices label evidence only.
No drawing dimension participates in extracting the geometry.
"""

import math
from collections import defaultdict

from build123d import GeomType

from .contract import _delta


def _need(condition, why):
    if not condition:
        from .holes import Unsupported

        raise Unsupported("straight external chamfer: " + why)


def _xyz(v):
    return (v.X, v.Y, v.Z)


def _offset(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


def _tag(a, b):
    # Sort topology labels, never the two design dimensions.
    return frozenset((a, b))


def _kind(n, tilt):
    _need(all(math.isfinite(x) for x in n), "nonfinite face normal")
    _need(abs(math.hypot(*n) - 1.0) <= tilt, "invalid face normal")
    for i, axis in enumerate("XYZ"):
        if max(abs(n[j]) for j in range(3) if j != i) <= tilt:
            return ("+" if n[i] > 0 else "-") + axis
    _need(abs(n[0]) <= tilt and abs(n[1]) > tilt and abs(n[2]) > tilt,
          "inclined plane is not a Y/Z bevel parallel to X")
    return "bevel"


def _chain(edges, points, a, b, join):
    """Cover each true region intersection with one connected line chain."""
    d = _offset(b, a)
    length = math.hypot(*d)
    _need(length > join, "degenerate ridge")
    direction = tuple(x / length for x in d)
    graph = defaultdict(set)
    intervals = []
    for e, (v, w) in edges:
        p, q = points[v], points[w]
        interval = []
        for loc in (p, q):
            delta = _offset(loc, a)
            t = _dot(delta, direction)
            _need(math.dist(delta, tuple(t * x for x in direction)) <= join,
                  "edge does not lie along the support intersection")
            _need(-join <= t <= length + join, "edge extends beyond support")
            interval.append(t)
        lo, hi = sorted(interval)
        _need(hi - lo > join, "unresolvable edge fragment")
        _need(w not in graph[v] and v not in graph[w], "overlapping topology")
        graph[v].add(w)
        graph[w].add(v)
        intervals.append((lo, hi))
    ends = [v for v, adjacent in graph.items() if len(adjacent) == 1]
    _need(len(ends) == 2 and all(len(s) <= 2 for s in graph.values()),
          "disconnected or branched ridge")
    reached, todo = set(), [ends[0]]
    while todo:
        v = todo.pop()
        if v not in reached:
            reached.add(v)
            todo.extend(graph[v] - reached)
    _need(len(reached) == len(graph), "disconnected ridge fragments")
    intervals.sort()
    last = 0.0
    for low, high in intervals:
        _need(abs(low - last) <= join, "gap or overlap in ridge")
        last = high
    _need(abs(last - length) <= join, "ridge does not span prism")
    if math.dist(points[ends[0]], a) > join:
        ends.reverse()
    _need(math.dist(points[ends[0]], a) <= join
          and math.dist(points[ends[1]], b) <= join, "wrong ridge endpoints")
    return ends


def _inspect(solid, probe, join, tilt):
    from .holes import PROBE

    fs = list(solid.faces())
    groups = defaultdict(list)
    labels, normals, anchors, points = {}, {}, {}, {}
    owners, ends = defaultdict(list), {}
    for i, f in enumerate(fs):
        _need(f.geom_type == GeomType.PLANE and not f.inner_wires(),
              "expected planar faces without inner loops")
        n = _xyz(f.normal_at())
        label = _kind(n, tilt)
        labels[i] = label
        groups[label].append(i)
        face_edges = list(f.edges())
        _need(len(face_edges) >= 3 and len(set(face_edges)) == len(face_edges),
              "invalid planar boundary")
        for e in face_edges:
            owners[e].append(i)
            if e not in ends:
                vs = list(e.vertices())
                _need(e.geom_type == GeomType.LINE and len(vs) == 2 and vs[0] != vs[1],
                      "nonlinear or degenerate edge")
                ends[e] = tuple(vs)
                for v in vs:
                    if v not in points:
                        p = _xyz(v.center())
                        _need(all(math.isfinite(c) for c in p), "nonfinite vertex")
                        points[v] = p
        a = points[ends[face_edges[0]][0]]
        normal = normals.setdefault(label, n)
        origin = anchors.setdefault(label, a)
        _need(math.dist(normal, n) <= tilt, "several incompatible face directions")
        for e in face_edges:
            for v in ends[e]:
                _need(abs(_dot(normal, _offset(points[v], origin))) <= join,
                      "parallel faces are not one coplanar support")
    axis_labels = {s + a for a in "XYZ" for s in "-+"}
    _need(axis_labels <= groups.keys(), "missing rectangular prism support")
    # Every edge must have two actual face owners. Remove seams only within
    # a connected patch on the same oriented support plane.
    links = defaultdict(set)
    ridges = defaultdict(list)
    for e, pair in owners.items():
        _need(len(pair) == 2 and pair[0] != pair[1], "open or nonmanifold edge")
        i, j = pair
        if labels[i] == labels[j]:
            links[i].add(j)
            links[j].add(i)
        else:
            ridges[_tag(labels[i], labels[j])].append((e, ends[e]))
    for label, ids in groups.items():
        seen, todo = set(), [ids[0]]
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(links[i] - seen)
        _need(len(seen) == len(ids), "disconnected faces on " + label)
    # A concave cut or inward-facing boundary is not an external bevel.
    for label, n in normals.items():
        o = anchors[label]
        _need(all(_dot(n, _offset(p, o)) <= join for p in points.values()),
              "part lies outside its oriented support")
    planes = {label: anchors[label]["XYZ".index(label[1])] for label in axis_labels}
    for a in "XYZ":
        _need(_delta(planes["+" + a], planes["-" + a]) > 2 * PROBE,
              "prism too small for material probes")
    xmin, xmax = planes["-X"], planes["+X"]
    cut = "bevel" in groups
    evidence = {
        "face_groups": dict(sorted(groups.items())),
        "x_span_mm": [xmin, xmax],
        "topology_join_mm": join,
        "angular_resolution": tilt,
        "measurement_basis": (
            "raw STEP frame, decimal difference of physical plane and ridge "
            "coordinates; no nominal-dependent fitting, rounding, or inflation "
            "of drawing tolerance"
        ),
    }
    # Derive each leg from its own actual shared ridge, not from nominal
    # dimensions, volume, face order, or the slope magnitude alone.
    dy = dz = None
    ytag = ztag = None
    ymeet = zmeet = None
    if cut:
        n = normals["bevel"]
        ytag = ("+" if n[1] > 0 else "-") + "Y"
        ztag = ("+" if n[2] > 0 else "-") + "Z"

        def intersect(support, axis):
            es = ridges.get(_tag("bevel", support), ())
            _need(bool(es), "no shared bevel ridge on " + support)
            ps = [points[v] for _, vs in es for v in vs]
            # Pick a deterministic physical endpoint (no nominal-dependent
            # fitting or decimal rounding). Check all split endpoints below.
            return min(ps)[axis]

        ymeet = intersect(ztag, 1)
        zmeet = intersect(ytag, 2)
        dy = (1 if ytag[0] == "+" else -1) * _delta(planes[ytag], ymeet)
        dz = (1 if ztag[0] == "+" else -1) * _delta(planes[ztag], zmeet)
        _need(2 * PROBE < dy < _delta(planes["+Y"], planes["-Y"]) - 2 * PROBE
              and 2 * PROBE < dz < _delta(planes["+Z"], planes["-Z"]) - 2 * PROBE,
              "ambiguous or nonexternal bevel")
        # The same physical plane/ridge endpoints used by _delta above. A
        # translated part may have large coordinate ULPs even for a short leg.
        operands = {"d_y_mm": (planes[ytag], ymeet), "d_z_mm": (planes[ztag], zmeet)}
        raw = {
            leg: 64 * (math.ulp(support) + math.ulp(ridge))
            for leg, (support, ridge) in operands.items()
        }
        # Never clip an unqualified estimate to the cap and call it usable.
        # This is a bounded readback policy, not an OCCT or machining error bound.
        cap = 1e-10  # mm
        evidence.update(
            leg_roundoff_mm={leg: value if value <= cap else 0.0
                             for leg, value in raw.items()},
            leg_roundoff_raw_mm=raw,
            leg_roundoff_inputs_mm={
                leg: {"support": support, "ridge": ridge}
                for leg, (support, ridge) in operands.items()
            },
            leg_roundoff_disabled={
                leg: "coordinate scale exceeds qualified readback budget"
                for leg, value in raw.items() if value > cap
            },
            leg_roundoff_basis=(
                "64 * (ulp(support) + ulp(ridge)) mm in the measured axis; "
                "disable above 1e-10 mm; for numerical boundary comparison only"
            ),
            virtual_edge=[[xmin, planes[ytag], planes[ztag]],
                          [xmax, planes[ytag], planes[ztag]]],
            y_normal=ytag, z_normal=ztag, bevel_normal=list(n),
            bevel_face_count=len(groups["bevel"]),
            on_y_support=[[xmin, planes[ytag], zmeet], [xmax, planes[ytag], zmeet]],
            on_z_support=[[xmin, ymeet, planes[ztag]], [xmax, ymeet, planes[ztag]]],
        )
    # Reconstruct the complete oriented boundary of the allowable prism.
    # A polygon vertex is (y, z, the two supporting face groups). Its
    # extrusion must be a true topological ridge from -X to +X.
    corners = [("-Y", "-Z"), ("+Y", "-Z"), ("+Y", "+Z"), ("-Y", "+Z")]
    poly = []
    for i, (yface, zface) in enumerate(corners):
        if cut and (yface, zface) == (ytag, ztag):
            along_y_face = (planes[yface], zmeet, {yface, "bevel"})
            along_z_face = (ymeet, planes[zface], {zface, "bevel"})
            if corners[i - 1][0] == yface:
                poly.extend([along_y_face, along_z_face])
            else:
                poly.extend([along_z_face, along_y_face])
        else:
            poly.append((planes[yface], planes[zface], {yface, zface}))
    expected = {}
    samples = {}
    midx = (xmin + xmax) / 2
    cy = math.fsum(p[0] for p in poly) / len(poly)
    cz = math.fsum(p[1] for p in poly) / len(poly)
    samples["-X"], samples["+X"] = (xmin, cy, cz), (xmax, cy, cz)
    for i, (y, z, at) in enumerate(poly):
        expected[frozenset(at)] = ((xmin, y, z), (xmax, y, z))
        y2, z2, at2 = poly[(i + 1) % len(poly)]
        shared = at & at2
        _need(len(shared) == 1, "degenerate section")
        side = next(iter(shared))
        samples[side] = (midx, (y + y2) / 2, (z + z2) / 2)
        for xface, x in (("-X", xmin), ("+X", xmax)):
            expected[_tag(side, xface)] = ((x, y, z), (x, y2, z2))
    _need(ridges.keys() == expected.keys(), "additional or absent prism adjacency")
    # Check coverage of every ridge including cap and support fragments.
    # The three incident ridges must share one original vertex at each corner.
    terminals = {}
    for key, (a, b) in expected.items():
        v, w = _chain(ridges[key], points, a, b, join)
        for coord, vertex in ((a, v), (b, w)):
            _need(terminals.setdefault(coord, vertex) == vertex, "unjoined prism corner")
    probe(midx, cy, cz, True, "chamfer prism interior")
    for label, p in samples.items():
        n = normals[label]
        for sign, inside in ((-1, True), (1, False)):
            q = tuple(c + sign * PROBE * t for c, t in zip(p, n))
            probe(*q, inside, "material on " + label)
    evidence["checks"] = [
        "closed connected planar regions", "all prism ridges and actual shared vertices",
        "convex supporting half-spaces", "inside/outside material probes",
    ]
    return dy, dz, evidence


def measure_angle(evidence, dy, dz, requirement, *, tilt):
    """Measure against the Z datum only after the edge and side are certified."""
    if evidence.get("bevel_face_count") != 1:
        return None, "independent angle requires one unsplit bevel plane"
    normal = evidence["bevel_normal"]
    datum = (0, 0, 1 if requirement["z_normal"] == "+Z" else -1)
    y_sign = 1 if requirement["y_normal"] == "+Y" else -1
    norm = math.hypot(*normal)
    if (not math.isfinite(norm) or abs(norm - 1) > tilt
            or abs(normal[0]) > tilt or normal[1] * y_sign <= tilt
            or normal[2] * datum[2] <= tilt):
        return None, "untrusted bevel normal or material side"
    unit = tuple(component / norm for component in normal)
    projected_norm = math.hypot(dy, dz)
    projected = (0, y_sign * dz / projected_norm, datum[2] * dy / projected_norm)
    if math.dist(unit, projected) > tilt:
        return None, "bevel normal disagrees with the leg projection"
    cosine = abs(_dot(unit, datum))
    if not 0 < cosine < 1:
        return None, "bevel normal cannot resolve an acute angle"
    angle = math.degrees(math.acos(cosine))
    # Convert a few ULPs of the normalized dot product to an angular
    # read-back bound. Do not claim a boundary call from ill-conditioned
    # near-axis evidence with a larger numerical interval.
    spacing = 4 * math.ulp(cosine)
    lower = math.degrees(math.acos(min(1, cosine + spacing)))
    upper = math.degrees(math.acos(max(0, cosine - spacing)))
    budget = max(angle - lower, upper - angle, math.ulp(angle))
    if budget > 1e-10:
        return None, "bevel normal cannot resolve the angle numerically"
    return dict(degrees=angle, roundoff_deg=budget), None


def measure(solid, probe, requirement, *, join, tilt):
    """Report the signed-datum feature, or a proved absence on the named edge.

    Called only after the importer's single-solid, single-shell and validity
    gates. Ambiguous geometry raises Unsupported rather than returning absence.
    """
    from .holes import Unsupported

    try:
        dy, dz, evidence = _inspect(solid, probe, join, tilt)
    except Unsupported:
        raise
    except (ValueError, RuntimeError, ArithmeticError) as exc:
        raise Unsupported("could not establish planar chamfer topology") from exc
    if dy is None:
        evidence["reason"] = "certified unchamfered rectangular prism"
    else:
        a, b = evidence["virtual_edge"]
        if (evidence["y_normal"] == requirement["y_normal"]
                and evidence["z_normal"] == requirement["z_normal"]
                and math.dist(a, requirement["edge_start_mm"]) <= join
                and math.dist(b, requirement["edge_end_mm"]) <= join):
            result = dict(status="measured", d_y_mm=dy, d_z_mm=dz, evidence=evidence)
            if "angle_deg" in requirement:
                result["angle"], result["angle_reason"] = measure_angle(
                    evidence, dy, dz, requirement, tilt=tilt
                )
            return result
        evidence["reason"] = "only bevel is on a different physical edge"
    return dict(status="missing", d_y_mm=None, d_z_mm=None, evidence=evidence)
