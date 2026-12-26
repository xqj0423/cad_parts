# Changes

## 0.2.0 (unreleased)

- Reconstruct adjacent planar boundaries and check STEP load and transfer failures.
- Sum nominal depths in decimal, reserve same-side matches first and verify every stage center.
- Report stage drift and separate volume contributions in the local benchmark. See [recheck](docs/recheck-v2.md).

- Inspect Z bores, verify versioned drawings, and explain reports on stderr.
- Add split-wall, blind, counterbore and stepped geometry cases, serial CLI diagnostics and mixed batch coverage.
- Preserve the unversioned plate contract. See [migration](docs/holes-v2.md) and [local results](docs/acceptance-v2.md).

## 0.1.1 · 2026-12-26

- Added PyPI packaging metadata (`[project.urls]`, `classifiers`, `keywords`, PEP 639 `license-files`) and a two-job OIDC Trusted Publishing workflow (`.github/workflows/publish.yml`) with pinned GitHub Action commit SHAs.
- Pinned GitHub Actions in `.github/workflows/ci.yml` to immutable commit SHAs.
- Recorded independent second-exporter verification for FreeCAD 26.3.0 and build123d 0.15.0 in `docs/verification.md`, `docs/cross-exporter-verification.json`, and `ROADMAP.md`.
- Updated `README.md` with PyPI installation instructions, sample-separation guidance, and PyPI-safe absolute image/document URLs.
- Added a package/module version parity test (`tests/test_version.py`).

## 0.1.0 · 2026-12-26

- Merge coaxial wall intervals before checking plate thickness. Report effective tolerance floors and distinguish offset, blind and stepped segments.
- Added the cadparts entry point and the verify and verify-batch commands.
- Added four CC0 AP214 examples, including a wrong-revision control.
- Defined process exit codes and a JSON report for measured bores and unmatched centers.
- Added a reproducible benchmark and a recipe-to-spec utility for the 14-part archive.
- Retained existing generators. The CI matrix targets Python 3.12–3.13 and build123d 0.15.x.
