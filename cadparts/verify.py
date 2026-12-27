"""STEP loading, legacy plate contract and verification commands."""

import json
import math
import re
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from build123d import Compound, GeomType
from nanocct.IFSelect import IFSelect_ItemsByEntity, IFSelect_RetDone
from nanocct.Message import Message, Message_PrinterOStream
from nanocct.STEPControl import STEPControl_Reader

from . import spec_v2
from .contract import FLOORS as FLOORS
from .contract import MAX_HOLES, _delta, _keys, _number, effective_tolerances
from .holes import Unsupported, extract

# Kernel noise when joining split walls, independent of design tolerances (mm).
EPS = 1e-6


def validate(spec):
    if isinstance(spec, dict) and "version" in spec:
        return spec_v2.validate(spec)
    _keys(
        spec,
        (
            "units",
            "frame",
            "volume_mm3",
            "volume_tolerance_mm3",
            "position_tolerance_mm",
            "diameter_tolerance_mm",
            "holes",
        ),
    )
    if spec["units"] != "mm" or spec["frame"] != "part-xy":
        raise ValueError("expected mm and part-xy")
    for key in (
        "volume_mm3",
        "volume_tolerance_mm3",
        "position_tolerance_mm",
        "diameter_tolerance_mm",
    ):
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
            separation = math.hypot(prev["x"] - hole["x"], prev["y"] - hole["y"])
            if separation <= max(
                (prev["diameter"] + hole["diameter"]) / 2, 2 * position
            ):
                raise ValueError("overlapping holes or ambiguous position tolerance")


def _step_statements(raw):
    """Yield compact Part 21 statements with comments and quoted values elided.

    Keep '#' references and typed entity names; a quoted label is never evidence.
    Splitting the file on semicolons alone would accept tokens inside literals.
    """
    tokens = re.compile(rb"/\*|\*/|['\";]")
    out = bytearray()
    offset = 0
    while True:
        match = tokens.search(raw, offset)
        if match is None:
            if raw[offset:].strip() or out.strip():
                raise Unsupported("incomplete STEP unit evidence")
            break
        out.extend(raw[offset:match.start()])
        mark = match.group()
        offset = match.end()
        if mark == b";":
            yield b"".join(out.split()).upper()
            out.clear()
        elif mark == b"/*":
            end = raw.find(b"*/", offset)
            if end < 0:
                raise Unsupported("unterminated STEP comment")
            out.extend(b" ")
            offset = end + 2
        elif mark == b"*/":
            raise Unsupported("invalid STEP comment")
        else:
            # Part 21 doubles the quote character inside a quoted string.
            while True:
                end = raw.find(mark, offset)
                if end < 0:
                    raise Unsupported("unterminated STEP string")
                offset = end + 1
                if raw[offset:offset + 1] != mark:
                    break
                offset += 1
            out.extend(b"''")


def _require_chamfer_mm(path):
    """Prove the declared units of shape contexts, not of arbitrary STEP entities.

    Only the explicit chamfer route requires a native mm drawing frame. Handle
    the ordinary Part 21 simple shape-representation / complex context form;
    unit conversions, missing links and unfamiliar representations fail closed.
    """
    max_size = 64 * 1024 * 1024
    with Path(path).open("rb") as stream:
        raw = stream.read(max_size + 1)
    if len(raw) > max_size:
        raise Unsupported("STEP exceeds chamfer unit-inspection limit (64 MiB)")
    used_contexts = set()
    contexts = {}
    units = {}
    seen = set()
    in_data = False
    for stmt in _step_statements(raw):
        if stmt == b"DATA" or stmt.startswith(b"DATA("):
            in_data = True
        elif stmt == b"ENDSEC":
            in_data = False
        elif in_data:
            item = re.fullmatch(rb"#(\d+)=(.+)", stmt)
            if item is None:
                raise Unsupported("unsupported STEP DATA record for chamfer units")
            key, rhs = item.groups()
            if key in seen:
                raise Unsupported("repeated STEP entity in chamfer unit context")
            seen.add(key)
            if b"SHAPE_REPRESENTATION(" in rhs:
                link = re.fullmatch(rb"[A-Z0-9_]*SHAPE_REPRESENTATION\(.*,#(\d+)\)", rhs)
                if link is None:
                    raise Unsupported("complex or unbound STEP shape representation")
                used_contexts.add(link.group(1))
            if b"GEOMETRIC_REPRESENTATION_CONTEXT(" in rhs:
                refs = re.findall(rb"GLOBAL_UNIT_ASSIGNED_CONTEXT\(\((#\d+(?:,#\d+)*)\)\)", rhs)
                if b"GEOMETRIC_REPRESENTATION_CONTEXT(3)" in rhs and len(refs) == 1:
                    contexts[key] = re.findall(rb"#(\d+)", refs[0])
            if b"LENGTH_UNIT()" in rhs:
                units[key] = (
                    "mm" if b"SI_UNIT(.MILLI.,.METRE.)" in rhs
                    and b"CONVERSION_BASED_UNIT(" not in rhs else "other_length"
                )
            elif b"PLANE_ANGLE_UNIT()" in rhs or b"SOLID_ANGLE_UNIT()" in rhs:
                units[key] = "angle"
    if not used_contexts:
        raise Unsupported("no explicit STEP shape representation for chamfer units")
    for key in used_contexts:
        kinds = [units.get(ref) for ref in contexts.get(key, ())]
        if kinds.count("mm") != 1 or any(k not in ("mm", "angle") for k in kinds):
            raise Unsupported("chamfer requires an unambiguous millimetre STEP shape context")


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
        return (
            math.dist(self.direction, direction) <= 1e-9
            and math.dist(self.xy, xy) <= EPS
            and abs(self.radius - radius) <= EPS
        )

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
        if not any(
            max(a, c) <= min(b, d) + EPS for a, b in wall.spans for c, d in other.spans
        ):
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
            if abs(abs(n.Z) - 1) > 1e-10:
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
        inward = (point.X - center.X) * n.X + (point.Y - center.Y) * n.Y < 0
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
        if not math.isclose(
            wall.area, math.tau * wall.radius * height, rel_tol=1e-7, abs_tol=1e-7
        ):
            raise Unsupported("partial cylindrical wall")
        result.append(dict(x=wall.xy[0], y=wall.xy[1], diameter=2 * wall.radius))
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
    if "version" in spec:
        return spec_v2.compare(actual, spec)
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
        matches.append(
            dict(
                expected_index=i,
                measured_index=j,
                offset_mm=distance,
                diameter_delta_mm=diff,
            )
        )
        if abs(diff) > tol["diameter_tolerance_mm"]:
            issues.append(dict(kind="diameter", expected_index=i, delta_mm=diff))
    for j in sorted(remaining):
        issues.append(dict(kind="extra", measured_index=j, measured=actual["holes"][j]))
    return dict(
        status="fail" if issues else "pass",
        outline_status="not_verified",
        measured=actual,
        effective_tolerances=tol,
        volume_delta_mm3=delta,
        matches=matches,
        issues=issues,
    )


def load_step(path):
    with Path(path).open("rb") as stream:
        if not stream.read(128).lstrip().startswith(b"ISO-10303-21;"):
            raise ValueError("expected STEP Part 21 text")
        stream.seek(max(0, stream.seek(0, 2) - 4096))
        if not stream.read().rstrip().endswith(b"END-ISO-10303-21;"):
            raise ValueError("missing STEP end marker")
    try:
        reader = STEPControl_Reader()
        if reader.ReadFile(str(path)) != IFSelect_RetDone:
            raise ValueError("cannot read STEP model")
        # RetDone also covers recovered files. Request failures only, without
        # forwarding potentially private entity strings or paths to the CLI.
        failures = (
            reader.PrintCheckLoad__str(True, IFSelect_ItemsByEntity).strip().lower()
        )
        if failures:
            if "reference" in failures:
                raise ValueError("STEP load failed: invalid reference")
            if "syntax" in failures or "parsing" in failures:
                raise ValueError("STEP load failed: syntax error")
            raise ValueError("STEP load reported entity errors")
        roots = reader.NbRootsForTransfer()
        if not roots:
            raise ValueError("no STEP roots to transfer")
        count = reader.TransferRoots()
        if reader.PrintCheckTransfer__str(True, IFSelect_ItemsByEntity).strip():
            raise ValueError("STEP transfer reported errors")
        if not count or not reader.NbShapes():
            raise ValueError("empty STEP transfer")
        if count != roots:
            raise Unsupported("incomplete STEP root transfer")
        return Compound.cast(reader.OneShape())
    except (RuntimeError, IndexError, TypeError) as exc:
        raise ValueError("cannot read STEP model") from exc


def verify(path, spec):
    validate(spec)
    requirement = spec.get("chamfer")
    try:
        model = load_step(path)
        if "version" in spec:
            if requirement is not None:
                _require_chamfer_mm(path)
                actual = extract(model, chamfer_requirement=requirement)
            else:
                actual = extract(model)
            return spec_v2.compare(actual, spec)
    except Unsupported as exc:
        if requirement is None or "angle_deg" not in requirement:
            raise
        return dict(
            status="unsupported", reason=str(exc), chamfer_status="unsupported",
            chamfer_check=dict(angle_check=spec_v2.chamfer_angle_check(requirement, str(exc))),
            warnings=[spec_v2.chamfer_angle_warning()],
        )
    try:
        result = compare(measure(model), spec)
        result["chamfer_status"] = "not_verified"
        return result
    except AxisMismatch as exc:
        return dict(
            status="fail",
            reason=str(exc),
            issues=[dict(kind="axis_mismatch")],
            outline_status="not_verified",
            chamfer_status="not_verified",
            effective_tolerances=effective_tolerances(spec),
        )


def add_parser(sub):
    parser = sub.add_parser(
        "verify", help="Verify STEP geometry against a JSON design spec"
    )
    parser.add_argument("step", type=Path)
    parser.add_argument("--spec", type=Path, required=True)
    parser.set_defaults(func=run)
    batch = sub.add_parser(
        "verify-batch", help="Check STEP/JSON pairs in one directory"
    )
    batch.add_argument("directory", type=Path)
    batch.set_defaults(func=run_batch)
    inspect = sub.add_parser("inspect", help="Extract Z holes without a design spec")
    inspect.add_argument("step", type=Path)
    inspect.set_defaults(func=run, spec=None)
    for command in (inspect, parser, batch):
        command.add_argument(
            "--explain", action="store_true", help="Also write a summary to stderr"
        )


def check_file(step, spec):
    data = None
    try:
        if spec is None:
            return dict(
                status="pass",
                outline_status="not_verified",
                chamfer_status="not_verified",
                measured=extract(load_step(step)),
            )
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
    report.setdefault(
        "outline_status",
        "unsupported"
        if data is not None and "outline" in data and report["status"] == "unsupported"
        else "not_verified",
    )
    report.setdefault(
        "chamfer_status",
        "unsupported"
        if data is not None and "chamfer" in data and report["status"] == "unsupported"
        else "not_verified",
    )
    if (data is not None and "chamfer" in data and report["status"] == "unsupported"
            and report.get("chamfer_check") is None):
        report["chamfer_check"] = dict(
            angle_check=spec_v2.chamfer_angle_check(data["chamfer"])
        )
    return report


EXIT = {"pass": 0, "fail": 1, "error": 2, "unsupported": 3}


def explain(report):
    print(report["status"].upper(), report.get("reason", ""), file=sys.stderr)
    if "outline_status" in report:
        print("XY outline", report["outline_status"], file=sys.stderr)
    if report.get("chamfer_status") not in (None, "not_verified"):
        print("Directed chamfer", report["chamfer_status"], file=sys.stderr)
        check = report.get("chamfer_check") or {}
        angle = check.get("angle_check") or {}
        if angle.get("required"):
            delta = angle.get("deviation_deg")
            detail = f"delta={delta:+g} deg" if delta is not None else angle.get("reason")
            print(f"  angle_deg {angle['status']}: {detail}", file=sys.stderr)
        deltas = check.get("deviation_mm") or {}
        for key in ("d_y_mm", "d_z_mm"):
            value = deltas.get(key)
            if value is not None:
                print(f"  {key} delta={value:+g} mm", file=sys.stderr)
    for warning in report.get("warnings", []):
        if isinstance(warning, dict) and warning.get("code") == "unverified_dimension":
            if warning["feature"] == "chamfer":
                warning = f"chamfer {warning['field']} not verified"
            else:
                warning = (
                    f"countersink #{warning['measured_index']} "
                    f"{warning['field']} not verified (omitted from spec)"
                )
        print("WARNING", warning, file=sys.stderr)
    for stem, r in report.get("results", {}).items():
        print(stem, file=sys.stderr, end=" ")
        explain(r)
    for i, h in enumerate(report.get("measured", {}).get("holes", [])):
        print(
            f"#{i} {h.get('type', 'through')} XY=({h['x']},{h['y']}) mm",
            h.get("opening", ""),
            *([f"{h['angle_deg']:g} deg"] if "angle_deg" in h else []),
            [(s["diameter"], s["depth"]) for s in h["stages"]]
            if "stages" in h
            else h["diameter"],
            file=sys.stderr,
        )
    for issue in report.get("issues", []):
        if "basis" not in issue:
            print(issue, file=sys.stderr)
            continue
        delta = issue["deviation"]
        if issue["feature"] == "chamfer":
            print(
                "FAIL chamfer", issue["kind"],
                f"expected={issue.get('expected')} actual={issue.get('actual')}",
                f"limit={issue.get('tolerance')} ({issue['basis']})",
                file=sys.stderr,
            )
            continue
        if issue["feature"] == "outline":
            if delta is None:

                def describe(profile):
                    if profile["type"] == "circle":
                        return "circle"
                    return f"polygon ({len(profile['vertices'])} corners)"

                detail = f"expected={describe(issue['expected'])} actual={describe(issue['actual'])}"
            else:
                detail = f"deviation={delta:g} mm limit={issue['tolerance']:g} mm at {issue['location']}"
            print(
                f"FAIL outline {issue['kind']} {detail} faces={issue['faces']} ({issue['basis']})",
                file=sys.stderr,
            )
            continue
        print(
            f"FAIL {issue['feature']} #{issue['measured_index']} {issue['kind']} stage={issue['stage']} "
            f"expected={issue['expected']} actual={issue['actual']} "
            f"delta={format(delta, '+g') if delta is not None else 'n/a'} tolerance={issue['tolerance']} "
            f"at {issue['location']} ({issue['basis']})",
            file=sys.stderr,
        )


def emit(report, verbose=False):
    if verbose:
        explain(report)
    json.dump(report, sys.stdout, indent=2, allow_nan=False)
    print()
    return EXIT[report["status"]]


@contextmanager
def kernel_output():
    """Only for serial CLI work. OCCT can print syntax errors directly to fd 1."""
    messenger = Message.DefaultMessenger_s()
    printers = [
        p for p in messenger.Printers() if isinstance(p, Message_PrinterOStream)
    ]
    try:
        for printer in printers:
            messenger.RemovePrinter(printer)
        yield
    finally:
        for printer in printers:
            messenger.AddPrinter(printer)


def run(args):
    with kernel_output():
        report = check_file(args.step, args.spec)
    return emit(report, args.explain)


def run_batch(args):
    try:
        paths = sorted(
            p
            for p in args.directory.iterdir()
            if p.suffix.lower() in (".step", ".stp", ".json")
        )
    except OSError:
        return emit(dict(status="error", reason="cannot list directory"))
    pairs = {}
    for path in paths:
        pair = pairs.setdefault(path.stem, {})
        key = "spec" if path.suffix.lower() == ".json" else "step"
        if key in pair:
            return emit(
                dict(status="error", reason="duplicate pair member", stem=path.stem)
            )
        pair[key] = path
    if not pairs:
        return emit(dict(status="error", reason="empty directory"))
    results = {}
    with kernel_output():
        for stem, pair in pairs.items():
            results[stem] = (
                check_file(**pair)
                if len(pair) == 2
                else dict(status="error", reason="incomplete pair")
            )
    states = {r["status"] for r in results.values()}
    explicit_angle = any(
        ((r.get("chamfer_check") or {}).get("angle_check") or {}).get("required")
        for r in results.values()
    )
    # Keep the historical batch contract for pre-angle drawings.
    ordered = ("fail", "unsupported") if explicit_angle else ("unsupported", "fail")
    status = next(s for s in ("error", *ordered, "pass") if s in states)
    return emit(dict(status=status, results=results), getattr(args, "explain", False))
