# Contributing

Use a fresh virtual environment with Python 3.12 or 3.13 in the repository root.

```sh
python -m pip install . -r requirements.txt
python -m pytest -q -rs
cadparts verify-batch examples/witness
```

Three shaft-import tests use an external shaft_calc report and skip if absent. Keep kernel warnings visible. For a geometry change include a positive case, a nearby negative case, expected results derived independently of the STEP under test and a note about tolerance.

Share only files you have permission to redistribute. Inspect metadata, names, drawing properties and embedded paths before uploading. Include the source CAD version and export settings where known. Never attach client assemblies or credentials. For a private case, reproduce the problem with a minimal newly authored shape.

Report CLI arguments, exit code and sanitized JSON. Keep existing generator commands backward compatible. Disclose any changes in the supported geometry contract.
