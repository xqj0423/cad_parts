"""Compare a STEP volume-only baseline with verification on the same corpus."""
import argparse
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import build123d
from cadparts.verify import compare, measure, read_spec, verify


def benchmark(root, repeats):
    files = sorted(root.glob("*.step"))
    cases = [(f, read_spec(f.with_suffix(".json"))) for f in files]
    if not cases:
        raise ValueError("no STEP/spec pairs")
    stages = {key: [] for key in ("load_volume", "geometry", "comparison", "full")}
    errors = []
    for path, spec in cases:
        if verify(path, spec)["status"] != "pass":
            errors.append(path.name)
    for _ in range(repeats):
        times = [0.0]*4
        for path, spec in cases:
            start = perf_counter()
            model = build123d.import_step(str(path))
            volume = model.volume
            loaded = perf_counter()
            actual = measure(model)
            measured = perf_counter()
            report = compare(actual, spec)
            checked = perf_counter()
            result = verify(path, spec)
            end = perf_counter()
            if (abs(volume-spec["volume_mm3"]) > spec["volume_tolerance_mm3"]
                    or any(r["status"] != "pass" for r in (report, result))):
                errors.append(path.name)
            for i, seconds in enumerate([loaded-start, measured-loaded, checked-measured, end-checked]):
                times[i] += seconds
        for key, seconds in zip(stages, times):
            stages[key].append(round(seconds*1000, 3))
    cold = []
    for _ in range(repeats):
        start = perf_counter()
        p = subprocess.run([sys.executable, "-m", "cadparts", "verify", str(files[0]),
                            "--spec", str(files[0].with_suffix(".json"))],
                           capture_output=True, timeout=120)
        cold.append(round((perf_counter()-start)*1000, 3))
        if p.returncode or json.loads(p.stdout)["status"] != "pass":
            errors.append("cold")
    stages["new_process_one_file"] = cold
    return dict(os=platform.system(), python=platform.python_version(),
                build123d=build123d.__version__, files=[f.name for f in files],
                errors=errors, milliseconds={k: dict(runs=v, median=statistics.median(v),
                low=min(v), high=max(v)) for k,v in stages.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pairs", type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    report = benchmark(args.pairs, args.repeats)
    print(json.dumps(report, indent=2))
    sys.exit(bool(report["errors"]))
