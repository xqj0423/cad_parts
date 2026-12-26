# SOLIDWORKS controls

The four AP214 files are unchanged exports from the [14-part CC0 donation](https://github.com/dutchman-cad/dutchman/issues/1975#issuecomment-8082197454), SOLIDWORKS 2026 SP03.2. The original author dedicated the fixtures to [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). This project's MIT license covers code. See the [independent review](https://github.com/dutchman-cad/dutchman/issues/1975#issuecomment-8082419416).

| Stem | Original specimen | Independent expectation |
|---|---|---|
| A | tdp_A_base | Seed plus three holes, one at (75,15) |
| B1 | tdp_B1_move_p2x | Second row moves from X=75 to X=82 mm |
| F3 | tdp_F3_csys_trans_rot | Translated frame rotated 30 degrees about Z |
| K | tdp_K_attempt_clear | A requested clear left a skip after reopen, three holes remain |

The specs use reopened hole centers in part XY, nominal diameter 10 mm and recorded volumes. The demonstration tolerances of 0.01 mm and 0.001 mm³ accommodate rounding in those records. They are not shop tolerances. The negative control runs B1 against A.json.

To reproduce all 14 pairs from the original archive without opening native parts, install this project, then run from the repository root in a fresh output directory.

```sh
python scripts/fixtures.py Table-Driven-Patterns-SW2026-SP03.2.zip pairs
cadparts verify-batch pairs
python scripts/benchmark_witness.py pairs
```

The benchmark records five warm repetitions per stage and five fresh CLI processes. The volume baseline and geometry stage share one import. The full measurement imports independently. Filesystem caches are not cleared.
