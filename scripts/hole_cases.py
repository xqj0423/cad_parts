"""Drawing requirements and separate machining recipes. Blank spans Z=0..20."""

import json

from build123d import Axis, Box, Cylinder, GeomType, Pos, Rot, export_step, fillet
from build123d.topology import SkipClean


def requirement(kind, *stages, side="+Z", x=0, y=0, through=None):
    return dict(
        x=x,
        y=y,
        z=20 if side == "+Z" else 0,
        type=kind,
        opening=side,
        through=kind != "blind" if through is None else through,
        stages=[dict(diameter=d, depth=h) for d, h in stages],
    )


def design(*holes):
    return dict(
        version=2,
        frame="part-xy",
        units="mm",
        position_tolerance_mm=0.05,
        diameter_tolerance_mm=0.05,
        depth_tolerance_mm=0.05,
        angle_tolerance_deg=0.1,
        holes=list(holes),
    )


def cases():
    # Tool tuples: x, y, diameter, lower Z, upper Z (overtravel allowed).
    t = requirement("through", (6, 20))
    blind = requirement("blind", (6, 8))
    cb = requirement("counterbore", (12, 4), (6, 16))
    step = requirement("stepped", (14, 3), (10, 5), (6, 12))
    bore = (0, 0, 6, -1, 21)
    recess = (0, 0, 12, 16, 21)
    stack = [bore, (0, 0, 10, 12, 21), (0, 0, 14, 17, 21)]
    yield "T1", [bore], design(t), "pass"
    yield "T2-split", [(0, 0, 6, 9, 21), (0, 0, 6, -1, 9)], design(t), "pass"
    yield (
        "T3-offset",
        [(7, -4, 8, -1, 21)],
        design(requirement("through", (8, 20), x=7, y=-4)),
        "pass",
    )
    yield "T4-extra", [bore, (12, 0, 4, -1, 21)], design(t), "fail"
    yield (
        "T5-missing",
        [bore],
        design(t, requirement("through", (4, 20), x=-12)),
        "fail",
    )
    yield (
        "T6-units",
        [(0, 0, 10, -1, 21)],
        design(requirement("through", (10, 20))),
        "pass",
    )
    yield "B1", [(0, 0, 6, 12, 21)], design(blind), "pass"
    yield (
        "B2-bottom",
        [(0, 0, 7, -1, 5)],
        design(requirement("blind", (7, 5), side="-Z")),
        "pass",
    )
    yield "B3-type", [(0, 0, 6, 1, 21)], design(t), "fail"
    yield "B4-volume", [(0, 0, 12, 18, 21)], design(blind), "fail"
    yield (
        "B5-web",
        [(0, 0, 8, 0.001, 21)],
        design(requirement("blind", (8, 19.999))),
        "pass",
    )
    yield "B6-depth", [(0, 0, 6, 11, 21)], design(blind), "fail"
    yield "C1", [bore, recess], design(cb), "pass"
    yield "C2-inverted", [bore, (0, 0, 12, -1, 4)], design(cb), "fail"
    yield "C3-diameter", [bore, (0, 0, 12.12, 16, 21)], design(cb), "fail"
    yield "C4-depth", [bore, (0, 0, 12, 15, 21)], design(cb), "fail"
    yield (
        "C5-bottom",
        [(0, 0, 4, -1, 21), (0, 0, 9, -1, 7)],
        design(requirement("counterbore", (9, 7), (4, 13), side="-Z")),
        "pass",
    )
    yield "C6-recut", [(0, 0, 12, 16, 22), (0, 0, 6, -2, 19)], design(cb), "pass"
    yield "S1", stack, design(step), "pass"
    yield (
        "S2-order",
        [bore, (0, 0, 14, 12, 17), (0, 0, 10, 17, 21)],
        design(step),
        "fail",
    )
    yield (
        "S3-reverse",
        [bore, (0, 0, 10, -1, 8), (0, 0, 14, -1, 3)],
        design(step),
        "fail",
    )
    yield (
        "S4-blind",
        [(0, 0, 6, 3, 21), recess],
        design(requirement("stepped", (12, 4), (6, 13), through=False)),
        "pass",
    )
    yield (
        "S5-double",
        [bore, recess, (0, 0, 10, -1, 3)],
        design(requirement("stepped", (12, 4), (6, 13), (10, 3))),
        "pass",
    )
    yield (
        "S6-four",
        stack + [(0, 0, 18, 19, 21)],
        design(requirement("stepped", (18, 1), (14, 2), (10, 5), (6, 12))),
        "pass",
    )
    yield "F1-boss", [], design(), "pass"
    yield "F2-boss", [bore], design(t), "pass"
    yield "F3-fillet", [bore], design(t), "pass"
    yield (
        "F4-fillet",
        [(18, 13, 6, -1, 21)],
        design(requirement("through", (6, 20), x=18, y=13)),
        "pass",
    )
    yield "F5-rim", [bore], design(t), "unsupported"
    for i, (gap, d) in enumerate([(0.001, 6), (0.03, 4), (1, 8), (5, 6)]):
        yield (
            f"W{i}",
            [(0, 0, 6, 12, 21), (0, 0, d, -1, 12 - gap)],
            design(blind, requirement("blind", (d, 12 - gap), side="-Z")),
            "pass",
        )
    for i, (d, x, status) in enumerate(
        [
            (6.05, 0, "pass"),
            (6.05001, 0, "fail"),
            (6, 0.05, "pass"),
            (6, 0.05001, "fail"),
        ]
    ):
        yield f"L{i}", [(x, 0, d, -1, 21)], design(t), status
    yield "L4-depth", [(0, 0, 6, 11.95, 21)], design(blind), "pass"
    yield "L5-depth", [(0, 0, 6, 11.94999, 21)], design(blind), "fail"
    yield "U1-sealed", [(0, 0, 4, 4, 10)], design(), "unsupported"
    yield "U2-slot", [(25, 0, 6, -1, 21)], design(), "unsupported"
    yield "U3-ring", [], design(), "unsupported"
    yield "U4-side", [], design(), "unsupported"
    yield "U5-invalid", [], design(), "error"
    ambiguous = design(
        requirement("through", (2, 20), x=-1.5), requirement("through", (2, 20), x=1.5)
    )
    ambiguous["position_tolerance_mm"] = 4
    yield (
        "U6-ambiguous",
        [(-1.6, 0, 2, -1, 21), (1.6, 0, 2, -1, 21)],
        ambiguous,
        "unsupported",
    )
    yield "U7-pocket", [], design(), "unsupported"


def write_case(folder, case):
    name, tools, spec, _ = case
    path = folder / (name + ".step")
    path.with_suffix(".json").write_text(json.dumps(spec, indent=2), encoding="utf8")
    if name == "U5-invalid":
        path.write_bytes(b"not STEP")
        return path
    plate = Pos(0, 0, 10) * Box(50, 40, 20)
    if name.endswith("-boss"):
        plate += Pos(14, 0, 22) * Cylinder(4, 6)
    if name.endswith("-fillet"):
        plate = fillet(plate.edges().filter_by(Axis.Z), 5)
    if name == "U3-ring":
        plate -= Pos(0, 0, 20) * (Cylinder(7, 16) - Cylinder(3, 18))
    if name == "U4-side":
        plate -= Pos(0, 0, 10) * Rot(0, 90, 0) * Cylinder(3, 60)
    if name == "U7-pocket":
        plate -= Pos(0, 0, 20) * Box(10, 8, 10)
    with SkipClean():
        for x, y, d, lo, hi in tools:
            plate -= Pos(x, y, (lo + hi) / 2) * Cylinder(d / 2, hi - lo)
    if name == "F5-rim":
        plate = fillet(plate.edges().filter_by(GeomType.CIRCLE).sort_by(Axis.Z)[-1], 1)
    if name == "T6-units":
        # Express the same coordinates in metres with a corresponding STEP unit.
        plate = plate.scale(0.001)
    export_step(plate, path)
    if name == "T6-units":
        data = path.read_bytes()
        assert b"SI_UNIT(.MILLI.,.METRE.)" in data
        path.write_bytes(
            data.replace(b"SI_UNIT(.MILLI.,.METRE.)", b"SI_UNIT($,.METRE.)")
        )
    return path


if __name__ == "__main__":
    import sys
    from pathlib import Path

    destination = Path(sys.argv[1])
    destination.mkdir(parents=True, exist_ok=False)
    for case in cases():
        write_case(destination, case)
