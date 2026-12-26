"""Print a compact, reproducible transcript of the two CLI controls."""
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for stem in ("A", "B1"):
    cmd = ["cadparts", "verify", f"examples/witness/{stem}.step",
           "--spec", "examples/witness/A.json"]
    p = subprocess.run(cmd, capture_output=True, cwd=root, timeout=120)
    report = json.loads(p.stdout)
    actual = report["measured"]
    print(" ".join(cmd))
    print(f'{report["status"].upper()}    exit {p.returncode}    '
          f'{len(actual["holes"])} holes    {actual["volume_mm3"]:.5f} mm^3')
    for issue in report["issues"]:
        hole = issue.get("expected", issue.get("measured"))
        if hole:
            print(f'  {issue["kind"]:8s}  ({hole["x"]:.3f}, {hole["y"]:.3f}) mm')
        else:
            print(issue)
    print()
    assert p.returncode == (0 if stem == "A" else 1)
