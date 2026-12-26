# Roadmap

## 0.1 · Local verification

- [x] SOLIDWORKS STEP exports with independent measured positions
- [x] Position, diameter, volume, valid solid and ambiguity checks
- [x] JSON reports, batch mode and process exit codes
- [x] Confirm the remote Linux workflow on GitHub Actions (Python 3.12 and 3.13)
- [ ] Test a second CAD exporter in the field

## Next decisions

Measure false positives on different STEP writers before expanding bore support. Collect minimal licensed examples of split walls and unusual seams. Evaluate datum selection only if reviewers need transforms. Keep assemblies, GD&T and manufacturing approval outside this release.
