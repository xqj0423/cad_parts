# Changes

## 0.1.0 · Local release candidate

- Merge coaxial wall intervals before checking plate thickness. Report effective tolerance floors and distinguish offset, blind and stepped segments.
- Added the cadparts entry point and the verify and verify-batch commands.
- Added four CC0 AP214 examples, including a wrong-revision control.
- Defined process exit codes and a JSON report for measured bores and unmatched centers.
- Added a reproducible benchmark and a recipe-to-spec utility for the 14-part archive.
- Retained existing generators. The CI matrix targets Python 3.12–3.13 and build123d 0.15.x.
