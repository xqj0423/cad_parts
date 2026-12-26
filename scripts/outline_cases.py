"""Independent drawing and STEP recipes for constant-section XY profiles."""

import json
import math
from pathlib import Path

from build123d import Box, Cylinder, Pos, export_step
from build123d.topology import SkipClean


def drawing():
    # 60 x 40 plate. Top-edge notch is at X=-12, width 8, depth 5.
    return dict(
        version=2,
        units="mm",
        frame="part-xy",
        position_tolerance_mm=0.01,
        diameter_tolerance_mm=0.01,
        depth_tolerance_mm=0.01,
        angle_tolerance_deg=0.1,
        volume_mm3=(60 * 40 - 8 * 5 - 2 * math.pi * 3**2) * 10,
        volume_tolerance_mm3=0.001,
        holes=[
            dict(
                type="through",
                x=x,
                y=-5,
                z=10,
                opening="+Z",
                through=True,
                stages=[dict(diameter=6, depth=10)],
            )
            for x in (-18, 18)
        ],
        outline_tolerance_mm=0.05,
        outline=dict(
            type="polygon",
            vertices=[
                [-30, -20],
                [30, -20],
                [30, 20],
                [-8, 20],
                [-8, 15],
                [-16, 15],
                [-16, 20],
                [-30, 20],
            ],
        ),
    )


def plate(x=-12, width=8, depth=5, side=1, split=False):
    tool = Pos(x, side * 20, 5) * Box(width, 2 * depth, 14)
    with SkipClean():
        if split:
            part = (Pos(-15, 0, 5) * Box(30, 40, 10) - tool) + (
                Pos(15, 0, 5) * Box(30, 40, 10) - tool
            )
        else:
            part = Pos(0, 0, 5) * Box(60, 40, 10) - tool
        for cx in (-18, 18):
            part -= Pos(cx, -5, 5) * Cylinder(3, 14)
    return part


CASES = {
    "nominal": ({}, "pass"),
    "split": ({"split": True}, "pass"),
    "mirror": ({"x": 12}, "fail"),
    "opposite": ({"side": -1}, "fail"),
    "reshape": ({"width": 10, "depth": 4}, "fail"),
    "shift": ({"x": -11}, "fail"),
    "plus-limit": ({"x": -11.95}, "pass"),
    "minus-limit": ({"x": -12.05}, "pass"),
    "plus-out": ({"x": -11.94999}, "fail"),
    "minus-out": ({"x": -12.05001}, "fail"),
}


def write(folder, name):
    p = folder / (name + ".step")
    export_step(plate(**CASES[name][0]), p)
    p.with_suffix(".json").write_text(json.dumps(drawing(), indent=2), encoding="utf8")
    return p


if __name__ == "__main__":
    import sys

    dest = Path(sys.argv[1])
    dest.mkdir(parents=True)
    for case in CASES:
        write(dest, case)
