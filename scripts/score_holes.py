"""Local protocol on BRep Witness Benchmark, xqj0423, CC BY 4.0. No verifier import."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from cadparts.verify import Unsupported, verify


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(path.name)
    return json.loads(data) if path.suffix == ".json" else None


def translate(d, version):
    t = d["tolerances"]
    v = d["expected_volume_mm3"]
    common = dict(
        units="mm",
        frame="part-xy",
        volume_mm3=v,
        volume_tolerance_mm3=max(t["volume_abs_mm3"], v * t["volume_rel"]),
        position_tolerance_mm=t["hole_center_mm"],
        diameter_tolerance_mm=t["hole_diameter_mm"],
    )
    holes = []
    groups = {}
    for a in d["expected_holes"] or []:
        if abs(a["axis"][2]) < 0.999:
            raise Unsupported("non-Z reference")
        x, y, _ = a["center_mm"]
        groups.setdefault((x, y), []).append(a)
    for (x, y), g in groups.items():
        g.sort(key=lambda a: -a["center_mm"][2])
        if version == "1":
            holes.append(dict(x=x, y=y, diameter=g[-1]["diameter_mm"]))
        else:
            kind = "counterbore" if len(g) == 2 else g[0]["hole_kind"]
            holes.append(
                dict(
                    x=x,
                    y=y,
                    z=g[0]["center_mm"][2] + g[0]["depth_mm"] / 2,
                    type=kind,
                    opening="+Z",
                    through=kind != "blind",
                    stages=[
                        dict(diameter=a["diameter_mm"], depth=a["depth_mm"]) for a in g
                    ],
                )
            )
    if version == "2":
        common.update(
            version=2,
            depth_tolerance_mm=t["hole_depth_mm"],
            angle_tolerance_deg=t["hole_axis_deg"],
        )
    return dict(**common, holes=holes)


def classify(path, spec, bad):
    try:
        report = verify(path, spec)
    except Unsupported as exc:
        return (
            "unsupported",
            str(exc),
            "unsupported" if "outline" in spec else "not_verified",
        )
    except (ValueError, RuntimeError) as exc:
        return "error", str(exc), "not_verified"
    if report["status"] == "fail":
        label = "TP" if bad else "FP"
    else:
        label = "FN" if bad else "TN"
    return label, [i["kind"] for i in report["issues"]], report["outline_status"]


def breakdown(rows):
    modes = Counter()
    for row in rows.values():
        if row["result"] != "TP":
            continue
        volume = "volume" in row["details"]
        holes = row["no_volume"] == "TP"
        if not (volume or holes):
            raise ValueError("inconsistent failure attribution")
        modes[
            "both" if volume and holes else "volume_only" if volume else "holes_only"
        ] += 1
    return dict(
        no_volume_counts=dict(Counter(r["no_volume"] for r in rows.values())),
        detected_by=dict(modes),
    )


def score(root, version, *, profile_reference=None):
    if version not in ("1", "2"):
        raise ValueError("expected 1 or 2")
    manifest = json.loads((root / "benchmarks/dataset_manifest.json").read_bytes())
    refs = {}
    rows = {}
    for entry in manifest["standard_parts"] + manifest["adversarial_cases"]:
        path = root / entry["step_relpath"]
        checked(path, entry["step_sha256"])
        if "part_id" in entry:
            ref = entry["part_id"]
            refs[ref] = checked(
                path.with_name("specification.json"), entry["spec_sha256"]
            )
        else:
            meta = checked(path.with_name("case_meta.json"), entry["meta_sha256"])
            if (
                meta["expected_is_error"] != entry["expected_is_error"]
                or meta["candidate_step"] != path.name
            ):
                raise ValueError("inconsistent manifest and case metadata")
            ref = meta["reference_part_id"]
        bad = entry.get("expected_is_error", False)
        extra = profile_reference(refs[ref]) if profile_reference else None
        try:
            spec = translate(refs[ref], version)
        except Unsupported as exc:
            label, reason = "unsupported", str(exc)
            no_volume = "unsupported"
            dispatched = False
            outline_status = "not_verified"
        else:
            dispatched = True
            if extra:
                spec.update(extra)
            label, reason, outline_status = classify(path, spec, bad)
            if version == "2":
                without = {
                    k: v
                    for k, v in spec.items()
                    if k not in ("volume_mm3", "volume_tolerance_mm3")
                }
                no_volume, _, _ = classify(path, without, bad)
        row = dict(
            reference=ref, bad=bad, result=label, details=reason, dispatched=dispatched
        )
        if version == "2":
            row["no_volume"] = no_volume
        if profile_reference:
            row["outline_status"] = outline_status
        rows[path.stem] = row
    c = Counter(r["result"] for r in rows.values())
    assert len(rows) == 62 and sum(r["bad"] for r in rows.values()) == 27
    result = dict(
        version=version,
        counts=dict(c),
        rows=rows,
        dispatched=sum(row["dispatched"] for row in rows.values()),
    )
    if version == "2":
        if profile_reference:
            result["no_volume_counts"] = dict(
                Counter(r["no_volume"] for r in rows.values())
            )
        else:
            result.update(breakdown(rows))
    return result


if __name__ == "__main__":
    result = score(Path(sys.argv[1]), sys.argv[2])
    with open(sys.argv[3], "x", encoding="utf8") as f:
        json.dump(result, f, indent=2)
    print(result["counts"])
