"""Opt-in XY drawing projection for the frozen BRep Witness Benchmark (CC BY 4.0)."""

import argparse
import json
from collections import Counter
from pathlib import Path

from scripts.score_holes import score

# Closed parameter vocabularies for the documented drawing families only.
# A bounding box alone cannot establish that a face is rectangular.
RECTANGLES = [
    {"length_mm", "width_mm", "height_mm"},
    {"length_mm", "width_mm", "thickness_mm", "holes"},
    {
        "length_mm",
        "width_mm",
        "thickness_mm",
        "hole_x_mm",
        "hole_y_mm",
        "hole_diameter_mm",
    },
    {
        "length_mm",
        "width_mm",
        "thickness_mm",
        "hole_x_mm",
        "hole_y_mm",
        "hole_diameter_mm",
        "hole_depth_mm",
    },
    {
        "length_mm",
        "width_mm",
        "thickness_mm",
        "hole_x_mm",
        "hole_y_mm",
        "upper_diameter_mm",
        "upper_depth_mm",
        "lower_diameter_mm",
    },
]
CIRCLES = [
    {"diameter_mm", "height_mm"},
    {"outer_diameter_mm", "inner_diameter_mm", "length_mm"},
    {
        "outer_diameter_mm",
        "center_bore_mm",
        "thickness_mm",
        "pcd_mm",
        "bolt_count",
        "bolt_diameter_mm",
        "start_angle_deg",
    },
]


def reference(d):
    params = d["design_parameters"]
    keys = set(params)
    if keys not in RECTANGLES + CIRCLES:
        return None
    x, y, _ = d["expected_bbox_mm"]["min_mm"]
    if keys in RECTANGLES:
        u = x + params["length_mm"]
        v = y + params["width_mm"]
        profile = dict(type="polygon", vertices=[[x, y], [u, y], [u, v], [x, v]])
    else:
        r = params.get("outer_diameter_mm", params.get("diameter_mm")) / 2
        profile = dict(type="circle", center=[x + r, y + r], radius=r)
    return dict(
        outline=profile, outline_tolerance_mm=d["tolerances"]["surface_distance_mm"]
    )


def compare_runs(before, after):
    assert before["rows"].keys() == after["rows"].keys()
    changes = {}
    regressions = []
    triggers = Counter()
    for name, row in after["rows"].items():
        prior = before["rows"][name]
        assert all(prior[k] == row[k] for k in ("reference", "bad", "dispatched"))
        for key in ("result", "no_volume"):
            if prior[key] != row[key]:
                changes.setdefault(name, {})[key] = [prior[key], row[key]]
                if prior[key] in ("TN", "TP"):
                    regressions.append([name, key])
        if row["result"] == "TP":
            sources = set()
            for issue in row["details"]:
                sources.add(
                    "volume"
                    if issue == "volume"
                    else "outline"
                    if issue.startswith("outline_")
                    else "holes"
                )
            triggers["+".join(sorted(sources))] += 1
    return dict(changes=changes, regressions=regressions, detected_by=dict(triggers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    baseline = score(args.repo, "2")
    current = score(args.repo, "2", profile_reference=reference)
    result = compare_runs(baseline, current)
    result.update(
        before=baseline["counts"],
        before_no_volume=baseline["no_volume_counts"],
        after=current["counts"],
        after_no_volume=current["no_volume_counts"],
        outline_status=dict(
            Counter(r["outline_status"] for r in current["rows"].values())
        ),
        dispatched=current["dispatched"],
        rows=current["rows"],
    )
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    print({k: v for k, v in result.items() if k != "rows"})
    if result["regressions"] or any(
        result[k].get("error", 0) for k in ("after", "after_no_volume")
    ):
        raise SystemExit(1)
