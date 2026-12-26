"""Create independent design specs from the published SOLIDWORKS recipes."""
import json
import re
import sys
import zipfile
from pathlib import Path


def from_recipe(text):
    measured = next(line for line in text.splitlines() if line.startswith("Measured hole centers"))
    count = re.search(r"Observed count: (\d+).*Volume: ([.\d]+) mm", text)
    holes = [{"x":float(x), "y":float(y), "diameter":10}
             for x, y in re.findall(r"\(([-.\d]+), ([-.\d]+)\)", measured)]
    if not count or len(holes) != int(count[1]) or "diameter 10 mm" not in text:
        raise ValueError("unexpected recipe")
    return dict(units="mm", frame="part-xy", volume_mm3=float(count[2]),
                volume_tolerance_mm3=0.001, position_tolerance_mm=0.01,
                diameter_tolerance_mm=0.01, holes=holes)


def prepare(archive, dest):
    dest.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            match = re.fullmatch(r"tdp_([A-Z]\d?)_[^/]+/recipe.txt", name)
            if not match:
                continue
            spec = from_recipe(z.read(name).decode("utf8"))
            folder = name.split("/")[0]
            step, = [s for s in z.namelist() if s.startswith(folder+"/") and s.endswith(".step")]
            with (dest / (match[1]+".json")).open("x", encoding="utf8", newline="\n") as f:
                json.dump(spec, f, indent=2)
                f.write("\n")
            with (dest / (match[1]+".step")).open("xb") as f:
                f.write(z.read(step))
    if len(list(dest.glob("*.step"))) != 14:
        raise ValueError("expected 14 examples")


if __name__ == "__main__":
    prepare(sys.argv[1], Path(sys.argv[2]))
