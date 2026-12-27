# Changes

## 0.3.0 · 2026-12-27

- Verify ordered setbacks and an independent exterior angle in v2. The nested `chamfer.angle_deg` and `chamfer.angle_tolerance_deg` fields are optional and must be supplied together. The scope is a single X-directed exterior chamfer on a one-shell planar extruded block with the specified Y and Z supports.
- The independent blind run correctly classified all 24 specimens within scope, detecting 12 of 12 bad parts with zero false positives among 12 good parts. Six separate probes (two split planes, two multiple-chamfer parts and two split conical faces) all returned unsupported (exit 3).
- The angle comparison accepts boundary excess through `min(1e-9°, angle_tolerance_deg / 100)` and reports the applied guard. In a synthetic direction quantization sweep at 6, 9, 12 and 15 significant digits, 12 was the lowest tested precision whose full sweep stayed within the 1e-9° guard. Very small tolerances can shrink the guard below readback error. The sweep models direction quantization and excludes exporter-specific geometry and transformation errors.

- Inspect and verify split Z countersinks with through or flat-bottom pilots in v2. Check the included angle, mouth and pilot diameters, centers and axial depths. Reject ambiguous cone junctions and invalid patch angle evidence.
- V2 report `warnings` can mix existing text strings with `unverified_dimension` objects for omitted countersink angles or mouth diameters. Consumers expecting `string[]` must handle both types. The input specification remains v2.
- Compare v2 stage offsets at the inclusive decimal tolerance boundary consistently with hole matching.

- Add optional v2 XY polygon and circle checks at both exterior caps, separate outline status and tolerance, equal-volume controls and a paired benchmark report.

## 0.2.0 · 2026-12-26

- Inspect Z-axis bores (`cadparts inspect`), verify versioned drawings (`schema_version = 2`), and explain reports on stderr (`--explain`).
- Added split-wall, flat-bottom blind, counterbore, and stepped hole coverage, serial CLI diagnostics, and mixed batch support while preserving the unversioned v0.1 plate contract. See [migration](docs/holes-v2.md), [local results](docs/acceptance-v2.md), and [recheck](docs/recheck-v2.md).
- Reconstruct adjacent planar boundaries, reject reported STEP load/transfer failures, sum nominal depths in decimal, reserve same-side matches first, and verify every stage center.
- Added PyPI packaging metadata (`[project.urls]`, `classifiers`, `keywords`, PEP 639 `license-files`), a two-job OIDC Trusted Publishing workflow (`.github/workflows/publish.yml`) with pinned GitHub Action commit SHAs, and a package/module version parity test (`tests/test_version.py`).
- Pinned GitHub Actions in `.github/workflows/ci.yml` to immutable commit SHAs and recorded independent second-exporter verification for FreeCAD 26.3.0 and build123d 0.15.0 in `docs/verification.md` and `docs/cross-exporter-verification.json`.

## 0.1.0 · 2026-12-26

- Merge coaxial wall intervals before checking plate thickness. Report effective tolerance floors and distinguish offset, blind and stepped segments.
- Added the cadparts entry point and the verify and verify-batch commands.
- Added four CC0 AP214 examples, including a wrong-revision control.
- Defined process exit codes and a JSON report for measured bores and unmatched centers.
- Added a reproducible benchmark and a recipe-to-spec utility for the 14-part archive.
- Retained existing generators. The CI matrix targets Python 3.12–3.13 and build123d 0.15.x.
