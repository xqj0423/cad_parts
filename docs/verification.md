# Verification record · 2026-12-26

Run on Windows with Python 3.12.16 and build123d 0.15.0. See [raw timings](benchmark.json), [source inputs](../examples/witness/README.md), [baseline command](../scripts/benchmark_witness.py) and [control output](correct-revision.json).

| Case | Repetitions | Median | Observed range |
|---|---:|---:|---:|
| Load 14 files and calculate volume | 5 | 108.52 ms | 107.06–115.00 ms |
| Extract and validate geometry after import | 5 | 74.07 ms | 72.93–78.00 ms |
| Match holes and compare volume | 5 | 0.315 ms | 0.313–0.341 ms |
| Full verification of 14 files in one warm process | 5 | 178.51 ms | 176.61–189.80 ms |
| One file with a fresh CLI process | 5 | 3095.52 ms | 3022.50–3383.68 ms |

Zero unexpected outcomes. These are local observations on small plates. The baseline, the timed stages and the full path are separate measurements. The benchmark preceded the addition of batch CLI dispatch and a file terminator check. It measures the Python verification loop, without JSON serialization. The repeated new-process cost dominates interactive use. In the warm path, import and kernel operations dominate matching.

A and B1 have the same reported volume. Against A's measured requirements, B1 gives one missing center and one extra center separated by 7 mm. The example does not infer a feature ID from that displacement.

Reproduce the transcript with `python scripts/demo.py` after installing the package. Test data and reports contain no native SLDPRT files.

## Candidate wheel recheck

[Earlier wheel, five trials](benchmark-wheel.json) in a separate Python environment during concurrent Rust compilation. The full 14-file loop took 227.826–319.305 ms, median 241.815 ms. Volume-only baseline median 147.248 ms. Fresh-process median 5969.566 ms with a wide 4080.603–7860.878 ms range. No unexpected outcomes. Different background load prevents a speed comparison between builds. Prefer verify-batch for multi-file checks.

## Earlier candidate before axial splitting

[Fresh installation, five trials](review-benchmark.json) on Windows with Python 3.12.16 and build123d 0.15.0. All 14 files passed with 55 hole matches. The four shipped files had 8, 8, 8 and 6 cylindrical faces for 4, 4, 4 and 3 through holes respectively (A, B1, F3, K). This checks split walls on these particular exports.

| Measurement | Median (ms) | Range (ms) |
|---|---:|---:|
| Load and volume | 111.098 | 107.083–114.476 |
| Geometry after import | 74.248 | 72.878–74.918 |
| Comparison | 0.333 | 0.322–0.348 |
| Warm verification of 14 files | 183.751 | 175.126–186.750 |
| One file per fresh process | 3160.163 | 3051.515–3690.275 |

No unexpected outcomes. The separate first invocation after installation took 26.493 s. A single verify-batch CLI invocation including startup and JSON output took 4.137 s for 14 files. These two observations are outside the five-trial benchmark. Startup varies with local conditions.

## Axial wall and tolerance regression run

The installed wheel was checked in a fresh Python 3.12 environment. All 14 plates passed, with 55 matches. The two control reports linked above and in the README now include effective tolerances. Five additional STEP round trips used a 20 × 20 × 10 mm plate cut from both sides. Meeting and overlapping cuts passed, a 0.03 mm web and a change of radius were unsupported, and a 0.002 mm axis displacement failed. See [the regression tests](../tests/test_witness_boundaries.py).

[Five trials](closeout-benchmark.json) on Windows under concurrent load had zero unexpected outcomes. The volume baseline took 119.537 ms median (115.696–121.845), geometry after import 80.335 ms (79.440–86.223) and comparison 0.827 ms (0.811–0.875). Full warm verification took 195.920 ms (192.476–209.020) for 14 files. A fresh process per file took 4375.012 ms (3882.969–5072.975). These are local observations. No speedup is inferred.
