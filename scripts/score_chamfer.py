"""Generate independent chamfer STEP controls, then score actual CLI results.

Run from the cad_parts root:
    python -m scripts.score_chamfer generate NEW_DIR
    python -m scripts.score_chamfer score NEW_DIR
"""

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from build123d import Face, GeomType, Solid, Wire, export_step, import_step
from build123d.topology import SkipClean


@dataclass(frozen=True)
class Case:
    stem: str
    section_yz: tuple
    status: str
    feature_status: str
    delta: tuple | None = None
    reference: str = "front"
    split: bool = False


# Machining recipes are independent of the specification and witness algorithms.
# Every cross section spans y=0..50, z=0..20. No case name is in a STEP spec.
def front(y_leg, z_leg):
    return ((0, 0), (50, 0), (50, 20), (y_leg, 20), (0, 20 - z_leg))


def rear(y_leg, z_leg):
    return ((0, 0), (50, 0), (50, 20 - z_leg), (50 - y_leg, 20), (0, 20))


RECT = ((0, 0), (50, 0), (50, 20), (0, 20))


def cases():
    yield Case("nominal", front(8, 4), "pass", "pass", (0, 0))
    yield Case("swapped", front(4, 8), "fail", "fail", (-4, 4))
    yield Case("wrong-edge", rear(8, 4), "fail", "fail")
    yield Case("rear-named", rear(8, 4), "pass", "pass", (0, 0), "rear")
    yield Case("missing", RECT, "fail", "fail")
    yield Case("no-request", RECT, "pass", "not_verified", reference="none")
    yield Case("equivalent-split", front(8, 4), "pass", "pass", (0, 0), split=True)
    # Two separated inclined bands are outside the one-external-chamfer pilot.
    both = ((0, 0), (50, 0), (50, 16), (42, 20), (8, 20), (0, 16))
    yield Case("two-bands", both, "unsupported", "unsupported")
    for axis in ("y", "z"):
        for sign, label in ((-1, "minus"), (1, "plus")):
            for magnitude, suffix, verdict in (
                ("0.05000", "limit", "pass"),
                ("0.05001", "outside", "fail"),
            ):
                d = Decimal(magnitude) * sign
                dy, dz = (d, 0) if axis == "y" else (0, d)
                yield Case(
                    f"{axis}-{label}-{suffix}",
                    front(Decimal(8) + dy, Decimal(4) + dz),
                    verdict,
                    verdict,
                    (dy, dz),
                )


def drawing(reference):
    # Independent nominal drawing; never infer dimensions from a candidate.
    spec = dict(
        version=2, frame="part-xy", units="mm", holes=[],
        position_tolerance_mm=0.05, diameter_tolerance_mm=0.05,
        depth_tolerance_mm=0.05, angle_tolerance_deg=0.1,
    )
    if reference != "none":
        y, normal = (50, "+Y") if reference == "rear" else (0, "-Y")
        spec.update(
            chamfer={
                "edge_start_mm": [0, y, 20], "edge_end_mm": [70, y, 20],
                "y_normal": normal, "z_normal": "+Z", "d_y_mm": 8, "d_z_mm": 4,
            },
            chamfer_tolerance_mm=0.05,
        )
    return spec


def prism(section, start, length):
    # Cross-section coordinates are explicit, not an invocation of a chamfer API.
    ring = Wire.make_polygon([(start, float(y), float(z)) for y, z in section], close=True)
    return Solid.extrude(Face(ring), (length, 0, 0))


def stats(path):
    result = import_step(path)
    solids = result.solids()
    if len(solids) != 1:
        raise ValueError(f"{path.name}: expected one solid, got {len(solids)}")
    solid = solids[0]
    box = solid.bounding_box()
    inclined = 0
    for face in solid.faces():
        if face.geom_type == GeomType.PLANE:
            n = face.normal_at()
            if abs(n.Y) > 1e-6 and abs(n.Z) > 1e-6:
                inclined += 1
    return {
        "volume_mm3": solid.volume, "area_mm2": solid.area,
        "bounds_mm": [[box.min.X, box.min.Y, box.min.Z], [box.max.X, box.max.Y, box.max.Z]],
        "inclined_faces": inclined,
    }


def generate(directory):
    # Avoid clobbering an existing tree or co-mingling old and new STEP files.
    directory.mkdir(parents=True, exist_ok=False)
    for c in cases():
        if c.split:
            with SkipClean():
                left = prism(c.section_yz, 0, 35)
                right = prism(c.section_yz, 35, 35)
                model = left.fuse(right)
        else:
            model = prism(c.section_yz, 0, 70)
        path = directory / f"{c.stem}.step"
        export_step(model, path)
        if c.split and stats(path)["inclined_faces"] < 2:
            raise RuntimeError("exporter merged the two inclined patches; split control is invalid")
        (directory / f"{c.stem}.json").write_text(
            json.dumps(drawing(c.reference), indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


def comparable(a, b):
    # Only a readback diagnostic. NEVER use this slack for the actual design verdict.
    return type(a) in (int, float) and math.isfinite(a) and abs(float(a) - float(b)) <= 1e-8


def score(directory):
    controls = list(cases())
    run = subprocess.run(
        [sys.executable, "-m", "cadparts", "verify-batch", os.fspath(directory)],
        capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )
    try:
        batch = json.loads(run.stdout)
        actual = batch["results"]
    except (ValueError, TypeError, KeyError) as exc:
        raise RuntimeError(f"no batch report (exit {run.returncode}): {run.stderr[:500]}") from exc
    if not isinstance(actual, dict) or set(actual) != {c.stem for c in controls}:
        raise ValueError("batch case set differs from the control manifest")
    failures = []
    output = []
    indicators = {}
    for c in controls:
        report = actual[c.stem]
        feature = report.get("chamfer_check") or {}
        delta = feature.get("deviation_mm")
        observed = (report.get("status"), report.get("chamfer_status"))
        reasons = []
        if observed != (c.status, c.feature_status):
            reasons.append("verdict")
        if c.delta is not None:
            if not isinstance(delta, dict) or not all(
                comparable(delta.get(key), expected)
                for key, expected in zip(("d_y_mm", "d_z_mm"), c.delta)
            ):
                reasons.append("signed_yz_deviation")
        indicator = stats(directory / f"{c.stem}.step")
        indicators[c.stem] = indicator
        if c.split and indicator["inclined_faces"] < 2:
            reasons.append("split_fidelity")
        if reasons:
            failures.append({"case": c.stem, "mismatches": reasons})
        output.append({
            "case": c.stem, "expected": [c.status, c.feature_status],
            "observed": list(observed), "observed_signed_deviation_mm": delta,
            "observed_geometry": indicator, "mismatches": reasons,
        })
    # Equal-global-geometry controls make an accidental volume-only classifier visible.
    base = indicators["nominal"]
    for stem in ("swapped", "wrong-edge", "rear-named", "equivalent-split"):
        other = indicators[stem]
        pairs = [(other[k], base[k], 1e-5) for k in ("volume_mm3", "area_mm2")]
        pairs.extend(
            (a, b, 1e-6) for ra, rb in zip(other["bounds_mm"], base["bounds_mm"])
            for a, b in zip(ra, rb)
        )
        if any(abs(a - b) > tol for a, b, tol in pairs):
            failures.append({"case": stem, "mismatches": ["global_control_not_equivalent"]})
    # The deliberate two-band case makes the expected mixed batch exit 3, not 0.
    if (batch.get("status"), run.returncode) != ("unsupported", 3):
        failures.append({"case": "batch", "mismatches": ["status_or_exit"]})
    print(json.dumps({"cases": output, "mismatches": failures}, indent=2, allow_nan=False))
    return int(bool(failures))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "score"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    if args.action == "generate":
        generate(args.directory)
        return 0
    return score(args.directory)


if __name__ == "__main__":
    raise SystemExit(main())
