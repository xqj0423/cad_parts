"""Optional seven-file FreeCAD holdout. Supply the external directory explicitly."""

import json
import sys
from pathlib import Path

from cadparts.verify import verify
from scripts.score_holes import translate


def run(bench, folder):
    targets = {}
    for ref, parts in [
        ("B01", [("fc_B01_correct", "pass"), ("fc_B01_micro_shift_0p01mm", "fail")]),
        ("B02", [("fc_B02_blind_hole", "pass")]),
        ("F01", [("fc_F01_correct", "pass"), ("fc_F01_wrong_10mm", "fail")]),
    ]:
        (source,) = (bench / "benchmarks").glob(f"*/{ref}_*/specification.json")
        spec = translate(json.loads(source.read_bytes()), "2")
        for name, status in parts:
            targets[name] = (spec, status)
    plate = json.loads(Path("examples/witness/A.json").read_bytes())
    plate.update(version=2, angle_tolerance_deg=0.1, depth_tolerance_mm=0.01)
    for h in plate["holes"]:
        h.update(
            type="through",
            opening="+Z",
            through=True,
            z=10,
            stages=[dict(diameter=h.pop("diameter"), depth=10)],
        )
    targets["fc_cadparts_A_correct"] = (plate, "pass")
    targets["fc_cadparts_B1_wrong_7mm"] = (plate, "fail")
    rows = {}
    for name, (spec, status) in targets.items():
        r = verify(folder / (name + ".step"), spec)
        rows[name] = dict(
            expected=status, actual=r["status"], issues=[i["kind"] for i in r["issues"]]
        )
    return rows


if __name__ == "__main__":
    results = run(Path(sys.argv[1]), Path(sys.argv[2]))
    with open(sys.argv[3], "x", encoding="utf8") as f:
        json.dump(results, f, indent=2)
    print(results)
    sys.exit(int(any(row["expected"] != row["actual"] for row in results.values())))
