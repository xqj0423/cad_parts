"""Verify explicit design requirements on a single Z-extruded STEP plate."""
import json
import math
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from build123d import GeomType, import_step

# Kernel noise when joining split walls, independent of design tolerances (mm).
EPS = 1e-6
MAX_HOLES = 500
FLOORS = {"position_tolerance_mm": 1e-10, "diameter_tolerance_mm": 1e-10,
          "volume_tolerance_mm3": 1e-9}


def effective_tolerances(spec):
    return {k: max(spec[k], floor) for k, floor in FLOORS.items()}


def _delta(a, b):
    # Subtract the reported decimal values before rounding back to a float.
    return float(Decimal(str(a)) - Decimal(str(b)))


class Unsupported(ValueError):
    """The part falls outside the geometry this verifier can identify."""


def _number(value, field, positive=False):
    if (type(value) not in (float, int) or abs(value) > 1e15
            or not math.isfinite(value) or (positive and value <= 0)):
        raise ValueError(f"invalid {field}")
    return value


def _keys(obj, required):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError(f"expected exactly these fields: {', '.join(required)}")


def validate(spec):
    _keys(spec, ("units", "frame", "volume_mm3", "volume_tolerance_mm3",
                 "position_tolerance_mm", "diameter_tolerance_mm", "holes"))
    if spec["units"] != "mm" or spec["frame"] != "part-xy":
        raise ValueError("expected mm and part-xy")
    for key in ("volume_mm3", "volume_tolerance_mm3", "position_tolerance_mm",
                "diameter_tolerance_mm"):
        _number(spec[key], key, positive=True)
    position = effective_tolerances(spec)["position_tolerance_mm"]
    holes = spec["holes"]
    if not isinstance(holes, list) or len(holes) > MAX_HOLES:
        raise ValueError("holes must be an array of at most 500 entries")
    for i, hole in enumerate(holes):
        _keys(hole, ("x", "y", "diameter"))
        for key in hole:
            _number(hole[key], key, positive=key == "diameter")
        for prev in holes[:i]:
            separation = math.hypot(prev["x"]-hole["x"], prev["y"]-hole["y"])
            if separation <= max((prev["diameter"]+hole["diameter"])/2,
                                 2*position):
                raise ValueError("overlapping holes or ambiguous position tolerance")


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def read_spec(path):
    with Path(path).open("rb") as stream:
        data = stream.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("spec exceeds 1 MB")
    spec = json.loads(data, object_pairs_hook=_object)
    validate(spec)
    return spec


class AxisMismatch(Unsupported):
    """Two opposed cylindrical segments intersect but their axes disagree."""


@dataclass
class _Wall:
    xy: tuple
    radius: float
    direction: tuple
    spans: list = field(default_factory=list)
    area: float = 0.0

    def accepts(self, xy, radius, direction):
        return (math.dist(self.direction, direction) <= 1e-9
                and math.dist(self.xy, xy) <= EPS and abs(self.radius - radius) <= EPS)

    def covers(self, bottom, top):
        end = bottom
        for low, high in sorted(self.spans):
            if low > end + EPS:
                return False
            end = max(end, high)
        return end >= top - EPS


def _incomplete(wall, groups):
    for other in groups:
        if other is wall:
            continue
        distance = math.dist(wall.xy, other.xy)
        if distance >= wall.radius + other.radius:
            continue
        if not any(max(a, c) <= min(b, d) + EPS
                   for a, b in wall.spans for c, d in other.spans):
            continue
        if distance <= EPS and abs(wall.radius - other.radius) > EPS:
            raise Unsupported("stepped bore")
        if distance > EPS:
            raise AxisMismatch("bore axis mismatch")
    raise Unsupported("blind bore or axial gap")


def _walls(solid):
    bounds = solid.bounding_box()
    height = bounds.size.Z
    caps = []
    groups = []
    if height <= EPS:
        raise Unsupported("degenerate thickness")
    for face in solid.faces():
        n = face.normal_at()
        if face.geom_type == GeomType.PLANE:
            if abs(n.Z) < 1e-9:
                continue
            if abs(abs(n.Z)-1) > 1e-10:
                raise Unsupported("inclined plane")
            caps.append(face)
            continue
        if face.geom_type != GeomType.CYLINDER:
            raise Unsupported("non-planar, non-cylindrical face")
        axis = face.axis_of_rotation
        if axis is None or math.hypot(axis.direction.X, axis.direction.Y) > 1e-9:
            raise Unsupported("non-Z cylinder")
        center = axis.position
        radius = face.radius
        point = face.center()
        inward = (point.X-center.X)*n.X + (point.Y-center.Y)*n.Y < 0
        if not inward:
            continue
        span = face.bounding_box()
        # Canonicalize opposite parameterizations of the same axis at the lower cap.
        direction = axis.direction if axis.direction.Z > 0 else -axis.direction
        foot = center + direction * ((bounds.min.Z - center.Z) / direction.Z)
        xy = (foot.X, foot.Y)
        vector = (direction.X, direction.Y, direction.Z)
        for wall in groups:
            if wall.accepts(xy, radius, vector):
                break
        else:
            wall = _Wall(xy, radius, vector)
            groups.append(wall)
            if len(groups) > MAX_HOLES:
                raise Unsupported("too many bores")
        wall.spans.append((span.min.Z, span.max.Z))
        wall.area += face.area
    for wall in groups:
        if not wall.covers(bounds.min.Z, bounds.max.Z):
            _incomplete(wall, groups)
    if len(caps) != 2 or any(len(c.inner_wires()) != len(groups) for c in caps):
        raise Unsupported("expected two flat caps and only round through holes")
    result = []
    for wall in sorted(groups, key=lambda w: (w.xy, w.radius)):
        if not math.isclose(wall.area, math.tau*wall.radius*height, rel_tol=1e-7, abs_tol=1e-7):
            raise Unsupported("partial cylindrical wall")
        result.append(dict(x=wall.xy[0], y=wall.xy[1], diameter=2*wall.radius))
    return result


def measure(model):
    solids = model.solids()
    if len(solids) != 1 or len(model.faces()) != len(solids[0].faces()):
        raise Unsupported("expected one solid without extra faces")
    solid = solids[0]
    if not solid.is_valid or not math.isfinite(solid.volume) or solid.volume <= 0:
        raise Unsupported("invalid solid")
    return dict(solids=1, valid=True, volume_mm3=solid.volume, holes=_walls(solid))


def compare(actual, spec):
    """Match by position only. Never infer a feature identity outside tolerance."""
    validate(spec)
    tol = effective_tolerances(spec)
    delta = _delta(actual["volume_mm3"], spec["volume_mm3"])
    issues = []
    matches = []
    if abs(delta) > tol["volume_tolerance_mm3"]:
        issues.append(dict(kind="volume", delta_mm3=delta))
    remaining = set(range(len(actual["holes"])))
    for i, h in enumerate(spec["holes"]):
        candidates = []
        for j in remaining:
            got = actual["holes"][j]
            distance = math.hypot(_delta(got["x"], h["x"]), _delta(got["y"], h["y"]))
            if distance <= tol["position_tolerance_mm"]:
                candidates.append((distance, j))
        if len(candidates) > 1:
            raise Unsupported("multiple bores in a position tolerance zone")
        if not candidates:
            issues.append(dict(kind="missing", expected_index=i, expected=h))
            continue
        distance, j = candidates[0]
        remaining.remove(j)
        diff = _delta(actual["holes"][j]["diameter"], h["diameter"])
        matches.append(dict(expected_index=i, measured_index=j, offset_mm=distance,
                            diameter_delta_mm=diff))
        if abs(diff) > tol["diameter_tolerance_mm"]:
            issues.append(dict(kind="diameter", expected_index=i, delta_mm=diff))
    for j in sorted(remaining):
        issues.append(dict(kind="extra", measured_index=j, measured=actual["holes"][j]))
    return dict(status="fail" if issues else "pass", measured=actual,
                effective_tolerances=tol, volume_delta_mm3=delta, matches=matches, issues=issues)


def verify(path, spec):
    validate(spec)
    with Path(path).open("rb") as stream:
        if not stream.read(128).lstrip().startswith(b"ISO-10303-21;"):
            raise ValueError("expected STEP Part 21 text")
        stream.seek(max(0, stream.seek(0, 2)-4096))
        if not stream.read().rstrip().endswith(b"END-ISO-10303-21;"):
            raise ValueError("missing STEP end marker")
    try:
        model = import_step(str(path))
    except (RuntimeError, ValueError, IndexError, TypeError) as exc:
        raise ValueError("cannot read STEP model") from exc
    try:
        return compare(measure(model), spec)
    except AxisMismatch as exc:
        return dict(status="fail", reason=str(exc), issues=[dict(kind="axis_mismatch")],
                    effective_tolerances=effective_tolerances(spec))


def add_parser(sub):
    parser = sub.add_parser("verify", help="Verify a plate against a JSON design spec")
    parser.add_argument("step", type=Path)
    parser.add_argument("--spec", type=Path, required=True)
    parser.set_defaults(func=run)
    batch = sub.add_parser("verify-batch", help="Check STEP/JSON pairs in one directory")
    batch.add_argument("directory", type=Path)
    batch.set_defaults(func=run_batch)


def check_file(step, spec):
    data = None
    try:
        data = read_spec(spec)
        report = verify(step, data)
    except Unsupported as exc:
        report = dict(status="unsupported", reason=str(exc))
    except OSError as exc:
        report = dict(status="error", reason=exc.strerror or "file error")
    except (ValueError, RecursionError) as exc:
        report = dict(status="error", reason=str(exc))
    except RuntimeError:
        report = dict(status="error", reason="geometry kernel failed")
    if data is not None:
        report["effective_tolerances"] = effective_tolerances(data)
    return report


EXIT = {"pass": 0, "fail": 1, "error": 2, "unsupported": 3}


def emit(report):
    json.dump(report, sys.stdout, indent=2, allow_nan=False)
    print()
    return EXIT[report["status"]]


def run(args):
    return emit(check_file(args.step, args.spec))


def run_batch(args):
    try:
        paths = sorted(p for p in args.directory.iterdir()
                       if p.suffix.lower() in (".step", ".stp", ".json"))
    except OSError:
        return emit(dict(status="error", reason="cannot list directory"))
    pairs = {}
    for path in paths:
        pair = pairs.setdefault(path.stem, {})
        key = "spec" if path.suffix.lower() == ".json" else "step"
        if key in pair:
            return emit(dict(status="error", reason="duplicate pair member", stem=path.stem))
        pair[key] = path
    if not pairs:
        return emit(dict(status="error", reason="empty directory"))
    results = {}
    for stem, pair in pairs.items():
        results[stem] = (check_file(**pair) if len(pair) == 2 else
                         dict(status="error", reason="incomplete pair"))
    states = {r["status"] for r in results.values()}
    status = next(s for s in ("error", "unsupported", "fail", "pass") if s in states)
    return emit(dict(status=status, results=results))
