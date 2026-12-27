"""Analytic Z bores. Join actual shared edges before reasoning about depth."""

import math
from collections import defaultdict
from dataclasses import dataclass

from build123d import Face, GeomType, Wire
from nanocct.BRepClass3d import BRepClass3d_SolidClassifier
from nanocct.gp import gp_Pnt
from nanocct.TopAbs import TopAbs_IN, TopAbs_OUT

from . import outline as boundary
from .contract import MAX_HOLES, _delta

JOIN = 1e-6
TILT = 1e-9
KERNEL = 1e-7
PROBE = 1e-5


class Unsupported(ValueError):
    """Insufficient geometric evidence for this contract."""


@dataclass
class Wall:
    xy: tuple
    radius: float
    lo: float
    hi: float
    faces: list
    edges: set
    # For a cone, radius denotes the mouth and side points towards it.
    side: int = 0
    angles: tuple[float, ...] = ()
    throat: float | None = None


def require(ok, why):
    if not ok:
        raise Unsupported(why)


def components(links, compatible=None):
    """Connected components of faces via edges, or edges via vertices."""
    owners = defaultdict(set)
    for i, items in links.items():
        for item in items:
            owners[item].add(i)
    left = set(links)
    while left:
        group = {left.pop()}
        todo = list(group)
        while todo:
            i = todo.pop()
            for item in links[i]:
                new = owners[item] & left
                if compatible:
                    new = {j for j in new if compatible(i, j)}
                left -= new
                group.update(new)
                todo.extend(new)
        yield sorted(group)


def planar_regions(planes):
    """Cancel shared seams before classifying rims. Preserve imported edge identities."""
    edges = {i: set(f.edges()) for i, (f, _) in planes.items()}

    def aligned(i, j):
        # Two adjacent planes sharing an edge are coplanar if their normals agree.
        return (planes[i][1] - planes[j][1]).length < TILT

    for ids in components(edges, aligned):
        i = ids[0]
        face, n = planes[i]
        if len(ids) == 1:
            outer, holes = face.outer_wire(), face.inner_wires()
        else:
            boundary = set()
            for j in ids:
                require(aligned(i, j), f"normal drift on plane {i}")
                boundary.symmetric_difference_update(edges[j])
            perimeter = list(boundary)
            vertices = {k: set(e.vertices()) for k, e in enumerate(perimeter)}
            degree = defaultdict(int)
            for ends in vertices.values():
                require(len(ends) in (1, 2), f"invalid boundary on plane {i}")
                for vertex in ends:
                    degree[vertex] += 2 if len(ends) == 1 else 1
            require(
                degree and all(v == 2 for v in degree.values()),
                f"branched boundary on plane {i}",
            )
            loops = []
            try:
                for group in components(vertices):
                    originals = {perimeter[k] for k in group}
                    wire = Wire(list(originals), sequenced=True)
                    require(
                        wire.is_closed and set(wire.edges()) == originals,
                        f"broken loop on plane {i}",
                    )
                    loops.append((Face(wire).area, wire))
            except (ValueError, RuntimeError) as exc:
                raise Unsupported(f"cannot reconstruct plane {i}") from exc
            loops.sort(key=lambda pair: pair[0], reverse=True)
            area, outer = loops[0]
            holes = [wire for _, wire in loops[1:]]
            require(
                math.isclose(
                    area - sum(a for a, _ in loops[1:]),
                    sum(planes[j][0].area for j in ids),
                    rel_tol=1e-7,
                    abs_tol=1e-8,
                ),
                f"area mismatch on plane {i}",
            )
        if abs(n.Z) < TILT:
            require(not holes, f"side opening on face {i}")
        else:
            yield i, face.center().Z, 1 if n.Z > 0 else -1, outer, holes, ids


def cone_walls(cones, probe):
    """Join only connected patches of one analytic frustum."""
    for ids in components({i: data[3] for i, data in cones.items()}):
        # Bound the entire spread, independent of face enumeration order.
        slopes = [cones[i][2] for i in ids]
        slope, maximum = min(slopes), max(slopes)
        require(
            slope * maximum > 0 and maximum - slope < TILT,
            f"inconsistent cone slopes {ids}",
        )
        xy = min(cones[i][1] for i in ids)
        angles = []
        side = 1 if slope > 0 else -1
        edges = set()
        area = 0
        rims = []
        for i in ids:
            face, center, gradient, boundary_edges = cones[i]
            require(
                math.dist(center, xy) <= JOIN,
                f"inconsistent cone {i}",
            )
            edges.update(boundary_edges)
            area += face.area
            box = face.bounding_box()
            cone = face.geom_adaptor().Cone()
            angles.append(math.degrees(2 * abs(cone.SemiAngle())))
            for z in (box.min.Z, box.max.Z):
                r = cone.RefRadius() + gradient * (z - cone.Location().Z())
                rims.append((z, r))
        lo, hi = min(rims)[0], max(rims)[0]
        mouth, throat = (max(rims), min(rims)) if side > 0 else (min(rims), max(rims))
        outer, inner = mouth[1], throat[1]
        require(
            min(inner, hi - lo) > 2 * PROBE
            and outer - inner > JOIN
            and all(abs(r - inner - slope * (z - throat[0])) <= JOIN for z, r in rims)
            and math.isclose(
                area,
                math.pi * (outer + inner) * math.hypot(hi - lo, outer - inner),
                rel_tol=1e-7,
                abs_tol=1e-8,
            ),
            f"partial or degenerate cone {ids}",
        )
        probe(*xy, (lo + hi) / 2, False, f"blocked cone {ids}")
        yield Wall(
            xy,
            outer,
            lo,
            hi,
            ids,
            edges,
            side,
            tuple(sorted(angles)),
            inner,
        )


def connect_cones(walls, ends, owner, probe):
    """A cone must run directly from an open planar rim to one cylinder."""
    for i, cone in enumerate(walls):
        if not cone.side:
            continue
        side = cone.side
        require(
            ends.get((i, side), (None,))[0] == "open" and (i, -side) not in ends,
            f"expected open countersink {i}",
        )
        shared = {edge for edge in cone.edges if owner[edge] != i}
        adjacent = {owner[edge] for edge in shared}
        require(len(adjacent) == 1, f"missing or ambiguous pilot {i}")
        j = adjacent.pop()
        pilot = walls[j]
        z = cone.lo if side > 0 else cone.hi
        require(
            not pilot.side
            and (j, side) not in ends
            and math.dist(cone.xy, pilot.xy) <= JOIN
            and abs(cone.throat - pilot.radius) <= JOIN
            and abs(z - (pilot.hi if side > 0 else pilot.lo)) <= JOIN
            and all(
                e.geom_type == GeomType.CIRCLE
                and abs(e.radius - pilot.radius) <= JOIN
                and math.dist(tuple(e.arc_center), (*pilot.xy, z)) <= JOIN
                for e in shared
            )
            and abs(sum(e.length for e in shared) - math.tau * pilot.radius) <= JOIN,
            f"incomplete countersink junction {i}",
        )
        probe(*cone.xy, z, False, f"blocked junction {i}")
        ends[i, -side] = ("join", pilot.faces, j)
        ends[j, side] = ("join", cone.faces, i)


def collect(solid, probe):
    planes = {}
    inner = {}
    cones = {}
    convex = set()
    for i, f in enumerate(solid.faces()):
        n = f.normal_at()
        if f.geom_type == GeomType.PLANE:
            require(
                abs(n.Z) < TILT or math.hypot(n.X, n.Y) < TILT, f"inclined plane {i}"
            )
            planes[i] = (f, n)
            continue
        require(
            f.geom_type in (GeomType.CYLINDER, GeomType.CONE),
            f"unsupported surface {i}: {f.geom_type.name}",
        )
        p = f.center()
        if f.geom_type == GeomType.CONE:
            cone = f.geom_adaptor().Cone()
            direction = cone.Axis().Direction()
            require(math.hypot(direction.X(), direction.Y()) < TILT, f"non-Z cone {i}")
            x, y = cone.Location().X(), cone.Location().Y()
            slope = math.tan(cone.SemiAngle()) * direction.Z()
            r = math.hypot(p.X - x, p.Y - y)
            require(r > PROBE, f"degenerate cone {i}")
        else:
            axis = f.axis_of_rotation
            require(
                axis and math.hypot(axis.direction.X, axis.direction.Y) < TILT,
                f"non-Z cylinder {i}",
            )
            x, y = axis.position.X, axis.position.Y
            r = f.radius
        u, v = (p.X - x) / r, (p.Y - y) / r
        inward = u * n.X + v * n.Y < 0
        for sign in (-1, 1):
            material = (sign == 1) == inward
            probe(
                x + u * (r + sign * PROBE),
                y + v * (r + sign * PROBE),
                p.Z,
                material,
                f"wall {i}",
            )
        if f.geom_type == GeomType.CONE:
            require(inward, f"external cone {i}")
            cones[i] = (f, (x, y), slope, set(f.edges()))
        elif inward:
            inner[i] = (f, (x, y), r, set(f.edges()))
        else:
            convex.update(f.edges())
    walls = []
    for ids in components({i: data[3] for i, data in inner.items()}):
        _, xy, r, _ = inner[ids[0]]
        edges = set()
        area = 0
        heights = []
        for i in ids:
            face, center, radius, boundary = inner[i]
            require(
                math.dist(center, xy) <= JOIN and abs(radius - r) <= JOIN,
                f"inconsistent cylinder {i}",
            )
            edges.update(boundary)
            box = face.bounding_box()
            heights.extend([box.min.Z, box.max.Z])
            area += face.area
        lo, hi = min(heights), max(heights)
        require(
            min(r, hi - lo) > 2 * PROBE
            and math.isclose(
                area, math.tau * r * (hi - lo), rel_tol=1e-7, abs_tol=1e-8
            ),
            f"partial or tiny wall {ids}",
        )
        probe(*xy, (lo + hi) / 2, False, f"blocked center {ids}")
        walls.append(Wall(xy, r, lo, hi, ids, edges))
    walls.extend(cone_walls(cones, probe))
    return planes, convex, walls


def endpoints(planes, convex, walls, probe):
    # At the shared throat, retain the cylindrical owner (collected first).
    owner = {}
    for i, wall in enumerate(walls):
        for edge in wall.edges:
            owner.setdefault(edge, i)
    ends = {}
    caps = []
    for face_id, z, normal, outline, holes, ids in planar_regions(planes):

        def ring(wire, face_id=face_id, z=z):
            edges = set(wire.edges())
            ids = {owner.get(e) for e in edges}
            if ids == {None}:
                return None
            require(len(ids) == 1 and None not in ids, f"mixed rim {face_id}")
            i = ids.pop()
            w = walls[i]
            require(
                all(e.geom_type == GeomType.CIRCLE for e in edges)
                and abs(wire.length - math.tau * w.radius) < JOIN,
                f"incomplete rim {face_id}",
            )
            side = 1 if abs(z - w.hi) <= JOIN else -1
            require(
                abs(z - (w.hi if side == 1 else w.lo)) <= JOIN, f"interrupted wall {i}"
            )
            require((i, side) not in ends, f"duplicate rim {i}")
            return i, side

        outer = ring(outline)
        rims = [ring(wire) for wire in holes]
        if outer is None:
            caps.append((z, normal, outline, ids))
            for wire, key in zip(holes, rims):
                if key is None:
                    require(
                        set(wire.edges()) <= convex,
                        f"unclassified opening on plane {face_id}",
                    )
                    continue
                i, s = key
                require(s == normal, f"reversed mouth {face_id}")
                probe(*walls[i].xy, z + s * PROBE, False, f"mouth {i}")
                ends[key] = ("open", ids, None)
            continue
        i, s = outer
        w = walls[i]
        require(s == -normal, f"reversed floor {face_id}")
        if not rims:
            probe(*w.xy, z + s * PROBE, True, f"floor {face_id}")
            ends[outer] = ("floor", ids, None)
        else:
            require(
                len(rims) == 1 and rims[0] is not None,
                f"annular or branched cavity {face_id}",
            )
            j, t = rims[0]
            other = walls[j]
            require(
                t == -s
                and math.dist(w.xy, other.xy) <= JOIN
                and w.radius - other.radius > JOIN,
                f"eccentric shoulder {face_id}",
            )
            probe(*w.xy, z, False, f"shoulder {face_id}")
            ends[outer] = ("join", ids, j)
            ends[rims[0]] = ("join", ids, i)
    connect_cones(walls, ends, owner, probe)
    require(len(ends) == 2 * len(walls), "missing planar end or interrupted cylinder")
    return ends, caps


def extract(model, *, chamfer_requirement=None):
    solids = model.solids()
    require(
        len(solids) == 1 and len(model.faces()) == len(solids[0].faces()),
        "expected one solid without extra faces",
    )
    solid = solids[0]
    volume = solid.volume
    require(solid.is_valid and math.isfinite(volume) and volume > 0, "invalid solid")
    require(len(solid.shells()) == 1, "enclosed cavity or multiple shells")
    classifier = BRepClass3d_SolidClassifier(solid.wrapped)

    def probe(x, y, z, inside, context):
        classifier.Perform(gp_Pnt(x, y, z), KERNEL)
        require(
            classifier.State() == (TopAbs_IN if inside else TopAbs_OUT),
            f"{context}: uncertain material at {(x, y, z)}",
        )

    if chamfer_requirement is not None:
        # Separate positive evidence for the narrow hole-free contract. Never
        # teach the general bore/outline analyzer to ignore an inclined face.
        from . import chamfer

        measured = chamfer.measure(
            solid, probe, chamfer_requirement, join=JOIN, tilt=TILT
        )
        return dict(
            units="mm",
            frame="part-xy",
            solids=1,
            valid=True,
            volume_mm3=volume,
            holes=[],
            outline={"reason": "outline not evaluated by chamfer contract"},
            chamfer=measured,
        )

    planes, convex, walls = collect(solid, probe)
    ends, caps = endpoints(planes, convex, walls, probe)
    result = []
    seen = set()
    for (start, side), (tag, _, _) in ends.items():
        if tag != "open" or start in seen:
            continue
        i = start
        chain = []
        while True:
            require(i not in seen, "cyclic passage")
            seen.add(i)
            chain.append(i)
            tag, _, j = ends[i, -side]
            if tag != "join":
                break
            i = j
        through = tag == "open"
        if through and (
            (len(chain) == 2 and walls[chain[0]].radius < walls[chain[-1]].radius)
            or (len(chain) != 2 and side < 0)
        ):
            side = -side
            chain.reverse()
        first, last = walls[chain[0]], walls[chain[-1]]
        x, y = first.xy
        z = first.hi if side > 0 else first.lo
        end = last.lo if side > 0 else last.hi
        stages = []
        for k in chain:
            w = walls[k]
            require(math.dist(first.xy, w.xy) <= JOIN, "cumulative axis drift")
            stages.append(
                dict(
                    x=w.xy[0],
                    y=w.xy[1],
                    axis_drift_mm=math.dist(first.xy, w.xy),
                    diameter=2 * w.radius,
                    depth=_delta(w.hi, w.lo),
                    z_min=w.lo,
                    z_max=w.hi,
                    faces=w.faces,
                )
            )
        kind = (
            ("through" if through else "blind")
            if len(chain) == 1
            else ("counterbore" if through and len(chain) == 2 else "stepped")
        )
        details = {}
        if any(walls[k].side for k in chain):
            require(
                len(chain) == 2 and first.side == side and not last.side,
                "unsupported countersink chain",
            )
            kind = "countersink"
            details = {
                "angle_deg": first.angles[-1],
                "patch_angles_deg": list(first.angles),
                "outer_diameter_mm": 2 * first.radius,
                "cone_depth_mm": stages[0]["depth"],
                "pilot_diameter_mm": 2 * last.radius,
            }
        result.append(
            dict(
                type=kind,
                **details,
                x=x,
                y=y,
                z=z,
                axis=[0, 0, 1],
                opening="+Z" if side > 0 else "-Z",
                through=through,
                diameter=stages[0]["diameter"],
                depth=abs(_delta(z, end)),
                stages=stages,
                max_axis_drift_mm=max(a["axis_drift_mm"] for a in stages),
                evidence=dict(
                    entry_face=ends[chain[0], side][1][0],
                    entry_region=ends[chain[0], side][1],
                    end_regions=[ends[k, -side][1] for k in chain],
                    end_faces=[ends[k, -side][1][0] for k in chain],
                    end_z=end,
                    termination="open" if through else "floor",
                    checks=[
                        "full lateral area",
                        "shared circular rims",
                        "radial material",
                        "axis void",
                        "end probes",
                    ],
                ),
            )
        )
    require(len(result) <= MAX_HOLES, "too many bores")
    require(len(seen) == len(walls), "unreachable cavity")
    return dict(
        units="mm",
        frame="part-xy",
        solids=1,
        valid=True,
        volume_mm3=volume,
        outline=boundary.measure(caps, JOIN),
        holes=sorted(result, key=lambda h: (h["x"], h["y"], h["z"])),
    )
