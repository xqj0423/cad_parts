"""Five process and warm-path trials. Never derive a spec from the candidate."""

import json
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from time import perf_counter

from cadparts import verify as v
from scripts.hole_cases import cases, write_case


def evaluate(folder):
    results = {}
    for case in cases():
        path = write_case(folder, case)
        report = v.check_file(path, path.with_suffix(".json"))
        results[case[0]] = dict(
            expected=case[-1],
            actual=report["status"],
            reason=report.get("reason"),
            issues=[i["kind"] for i in report.get("issues", [])],
            volume=report.get("measured", {}).get("volume_mm3"),
            profiles=[
                [
                    h["opening"],
                    h["type"],
                    [[s["diameter"], s["depth"]] for s in h["stages"]],
                ]
                for h in report.get("measured", {}).get("holes", [])
            ],
        )
    return results


def measure(root):
    files = sorted(root.glob("*.step"))
    specs = [v.read_spec(p.with_suffix(".json")) for p in files]
    assert len(files) == 4 and all(s["version"] == 2 for s in specs)
    runs = defaultdict(list)
    errors = []

    def trial(name, fn):
        start = perf_counter()
        result = fn()
        runs[name].append(round((perf_counter() - start) * 1000, 3))
        return result

    for i in range(5):
        for name, args in [
            ("python", ["-c", "pass"]),
            (
                "cli_one",
                [
                    "-m",
                    "cadparts",
                    "verify",
                    str(files[0]),
                    "--spec",
                    str(files[0].with_suffix(".json")),
                ],
            ),
            ("cli_batch", ["-m", "cadparts", "verify-batch", str(root)]),
        ]:

            def invoke(args=args):
                return subprocess.run(
                    [sys.executable, *args], capture_output=True, timeout=150
                )

            proc = trial(name, invoke)
            if proc.returncode or (
                name != "python" and json.loads(proc.stdout)["status"] != "pass"
            ):
                errors.append([i, name])
        models = trial("import", lambda: [v.load_step(p) for p in files])
        measured = trial(
            "geometry", lambda models=models: [v.extract(m) for m in models]
        )
        reports = trial(
            "comparison",
            lambda measured=measured: [
                v.compare(m, s) for m, s in zip(measured, specs)
            ],
        )
        batch = trial(
            "warm_batch",
            lambda: [v.check_file(p, p.with_suffix(".json")) for p in files],
        )
        if any(r["status"] != "pass" for r in reports + batch):
            errors.append([i, "warm"])
    return dict(
        errors=errors,
        files=[p.name for p in files],
        milliseconds={
            k: dict(runs=r, median=statistics.median(r), low=min(r), high=max(r))
            for k, r in runs.items()
        },
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        rows = evaluate(Path(folder))
    result = measure(Path("examples/v2"))
    result["cases"] = rows
    with open(sys.argv[1], "x", encoding="utf8") as out:
        json.dump(result, out, indent=2)
    print(result["milliseconds"], result["errors"])
    sys.exit(
        int(
            bool(result["errors"])
            or any(r["actual"] != r["expected"] for r in rows.values())
        )
    )
