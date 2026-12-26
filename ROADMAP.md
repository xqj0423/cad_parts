# Roadmap

## 0.1 · Local verification

- [x] SOLIDWORKS STEP exports with independent measured positions
- [x] Position, diameter, volume, valid solid and ambiguity checks
- [x] JSON reports, batch mode and process exit codes
- [x] Confirm the remote Linux workflow on GitHub Actions (Python 3.12 and 3.13)
- [x] Test a second CAD exporter (FreeCAD 26.3.0 & build123d 0.15.0: 6/6 in-scope pass/fail exact, 2/2 blind-hole `unsupported`, 0 FP / 0 FN; see [docs/verification.md](docs/verification.md))
- [ ] Collect external field feedback and test a non-Parasolid / non-OCCT CAD exporter (e.g., ACIS or CGM)

## 0.2 local candidate

See [local evidence](docs/acceptance-v2.md) for the analytic Z-hole contract and exporter trials. Next evaluate persistent face selection across imports and additional datum directions. Assemblies, GD&T and manufacturing approval remain outside scope.
