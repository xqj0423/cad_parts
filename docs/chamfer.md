# Directed straight exterior chamfer witness

A scalar "chamfer size" cannot tell which leg belongs to which support. This
optional v2 drawing compares two **ordered** setbacks on a named virtual sharp
edge, in the imported part's millimetre XYZ frame. A rotation, reflection,
permutation of legs, or fitted coordinate system is **not** a match.

## Drawing

Take a 70 x 50 x 20 mm rectangular blank extending from (0,0,0) to (70,50,20).
Before the cut, the intersection of its top (+Z) and front (-Y) planes is the
edge from (0,0,20) to (70,0,20). The requested top setback is **8 mm in Y**;
the front setback is **4 mm in Z**. The corresponding actual junction lines
are at (y,z) = (8,20) and (0,16). The directions below identify the **outward
normals of the two supports**; the leg dimensions themselves are positive.

~~~json
{
  "version": 2,
  "units": "mm",
  "frame": "part-xy",
  "holes": [],
  "position_tolerance_mm": 0.05,
  "diameter_tolerance_mm": 0.05,
  "depth_tolerance_mm": 0.05,
  "angle_tolerance_deg": 0.1,
  "chamfer": {
    "edge_start_mm": [0, 0, 20],
    "edge_end_mm": [70, 0, 20],
    "y_normal": "-Y",
    "z_normal": "+Z",
    "d_y_mm": 8,
    "d_z_mm": 4
  },
  "chamfer_tolerance_mm": 0.05
}
~~~

The edge endpoints have the same Y and Z, with X increasing. Supply the
feature and its positive, finite tolerance together. Do not request an
outline or holes with this feature. Omit both chamfer fields for the previous
hole/outline drawing paths. A missing request reports `not_verified`; it is
not a claim that any chamfer is correct, and it does not turn otherwise
unsupported geometry into a pass.

## What the result means

* `pass`: the named external edge and both support identities were established,
  and each signed leg deviation (measured minus drawing) satisfies the
  **inclusive** design tolerance under the readback rule below. A pass does
  not establish fit, strength,
  manufacturing fitness or GD&T conformance.
* `fail`: geometric evidence shows that the required edge is absent, cut at a
  different edge, or dimensionally wrong. For the 4/8 mm swap, the expected
  deviations are **-4 mm in Y and +4 mm in Z**, not two zeroes.
* `unsupported`: a safe conclusion cannot be made, for example because the
  model has an additional inclined band, an opening, or ambiguous support.
  `error` is different: an invalid drawing or an input error is not a valid
  geometrical verdict.
* Inspect `chamfer_status`, `chamfer_check` and `issues` in JSON. In a
  measured comparison, `chamfer_check.deviation_mm` is keyed by `d_y_mm` and
  `d_z_mm`. Use `--explain` for human-readable stderr. CLI exit statuses
  remain 0 pass, 1 fail, 2 error, 3 unsupported.

### Distinguishing a readback boundary from a dimensional miss

The nominal, raw measured legs, signed deviations and drawing limit are never
rounded or snapped. For each measured axis let $s$ be its signed support-plane
coordinate and $r$ the coordinate of the opposite support/bevel junction, in
mm. Binary spacing is local: allow 64 times the sum of the two coordinate
ULPs, not 64 ULPs of the leg difference. For Y these operands are the Y of
`virtual_edge` and `on_z_support`; for Z they are the Z of `virtual_edge`
and `on_y_support`. `leg_roundoff_inputs_mm` and `leg_roundoff_raw_mm`
make this estimate reproducible. The factor 64 is an engineering allowance
for small STEP-to-kernel readback residuals; it is **not** a certified bound
on CAD-kernel errors, STEP precision, part form or manufacturing variation.

`leg_roundoff_mm` is zero if that axis's estimate exceeds `1e-10` mm.
`leg_roundoff_disabled` then identifies that axis; large absolute coordinates
do not justify walking a relaxed limit along with a translated part. Even
within the qualified scale, the comparison never uses more than a millionth
of the drawing tolerance. Only a tiny *excess over* the inclusive limit is
eligible for `boundary_resolved`; the raw signed deviation remains available.
This cannot distinguish two physical inputs closer than the accepted budget.
The separate topology join/probe distances do not enter the budget.

For the public C05 example, Y reads 8.000000000000062 mm (operands near 0
and 8), Z reads 4.00000000000001 mm (operands near 20 and 16). At drawings
7.95 and 3.95 with limit 0.05 mm, the apparent excesses are 6.2e-14 and
1e-14 mm. The Y operand budget is about 1.14e-13 mm, and the Z budget is
over 3e-13 mm. Drawings 8.05 and 4.05 are already inside on the other side.
Move either nominal 0.00001 mm farther out on either side and the excess is
about 1e-5 mm, five orders larger than even the 1e-10 mm absolute cap:
that is a dimensional failure, as are the millimetre-scale ADV09 swaps.
No fixture name, target dimension or topology join distance selects a budget.

## Independent reproducible controls

From the cad_parts root in an environment with the patched package installed:

~~~console
python -m scripts.score_chamfer generate work/chamfer-fixtures
python -m scripts.score_chamfer score work/chamfer-fixtures
~~~

The generator requires a **new** output directory. It extrudes explicit YZ
cross sections in +X, writes a real STEP and a same-stem drawing JSON per
case, and reimports the split specimen to ensure the split survived export.
The nominal drawing is not recovered from the generated solid. To examine one case:

~~~console
python -m cadparts verify work/chamfer-fixtures/swapped.step --spec work/chamfer-fixtures/swapped.json --explain
~~~

Keep reports **outside** the fixture directory; the batch CLI treats JSON
files inside it as drawing inputs.

|Control|Expected chamfer result|Why it matters|
|---|---|---|
|Nominal 8/4 and equivalent two-segment extrusion|pass|A real coplanar split must not change the drawing.|
|Swapped 4/8|fail, -4/+4|Volume, surface area and bbox are unchanged.|
|Same 8/4 on rear instead of front|fail|Leg lengths alone do not identify the edge.|
|Same rear STEP with an explicitly rear-facing drawing|pass|"+Y" is a legitimate support, not a case-name exception.|
|Plain box with the feature requested / not requested|fail / not_verified|Distinguish missing geometry from missing coverage.|
|Two distinct inclined bands|unsupported|Do not cherry-pick a matching candidate.|
|Each leg independently at both signs of 0.05000 mm|pass|Equality is within the tolerance.|
|Each leg independently at both signs of 0.05001 mm|fail|Do not round to two decimal places.|

The swapped and nominal parts each have volume
`70*(50*20 - 8*4/2) = 68880 mm^3`. The scorer calls the real batch CLI;
its JSON contains the observed status and signed dimensions plus independently
reimported volume, area and bounds for diagnosis. Small numerical slack in
the *diagnostic check on reported values* is never added to the design
tolerance. A single mismatched status, a lost split, or an incorrect
batch status/exit causes a nonzero scorer exit. The deliberately unsupported
case makes the **underlying CLI** mixed-batch exit 3; the scorer exits 0 only
when all expected results are observed.

These are synthetic controls, not a new blind evaluation. A target result is
not evidence that a run has passed. This feature's scope is a single,
hole-free, one-shell, planar extruded block and one X-directed external cut
between the named Y and Z supports. Do not extrapolate it to arbitrary bevels,
fillets, internal corners, tilted frames, threads, countersinks or assemblies.


## Independent exterior angle

A drawing may add the pair `"angle_deg": 26.565` and
`"angle_tolerance_deg": 0.01` inside `chamfer` in the example above.
The acute angle is between the bevel plane and the named Z support.
Its nominal value must lie strictly between 0 and 90 degrees. The
tolerance is finite and strictly positive. The allowed interval may
extend below 0 or above 90. The signs of the Y and Z support normals
select the edge and material side. The projected angle for positive
ordered legs is atan2(Z setback, Y setback), in degrees. If the leg
tolerance rectangle and angular interval have no common solution,
the input is rejected with `inconsistent_chamfer_constraints` (exit 2).
Attainable endpoints are inclusive.

Historically, stage one carried the paired fields without measuring an
independent angle. A required angle without independent evidence is
`unsupported` (exit 3) and receives an `unverified_dimension` warning.
A proved defect remains a failure. An omitted angle reports
`chamfer_check.angle_check.status = "not_verified"`. The top-level
angle tolerance applies to the hole contract. A countersink angle is
the included angle of a cone, a separate requirement.

| Historical R1 scope | Result or boundary |
| --- | --- |
| Declared capability, groups 01/02/04/06/07/08 | 24/24 correct |
| All bad parts, including probes | 12/24 detected |
| Independent exterior angle | Outside R1 capability |
| Multiple bevels or split conical faces | Unsupported |

These figures describe the disclosed historical run. Its 44 cases
comprised 40 CLI calls and four cases whose requirements could not be
submitted. The figures are historical and do not establish new coverage.


Version 0.3.0 evaluates the independent angle on one unsplit planar bevel.
The named edge, signed supports and exterior material must satisfy the
existing topology and solid-classification checks. The bevel normal must
be finite, unit length within the existing direction tolerance (1e-9),
have X component at most 1e-9 in magnitude, and point toward both named
outward supports. The normalized direction must agree with the direction
inferred from the setbacks within 1e-9. The measured angle in degrees is
atan2 of the cross-product magnitude and the absolute dot product of the
normalized bevel normal and the named Z datum. Setback projection only
corroborates the direction.

The angular interval is inclusive. A measured excess up to
min(1e-9 degrees, angle_tolerance_deg / 100) is accepted at the boundary,
including equality with the guard. A larger excess fails. The reported
comparison_guard_deg records the guard actually used and is null when
no independent measurement was compared. A very small angular tolerance
may reduce the guard below the numerical read-back error.

An independent synthetic planar-direction simulation used 65-digit
analytic reference values, decimal nearest rounding of the direction
components and binary64 evaluation across 36,860 sign and angle cases
per precision. The cases covered near-axis, unequal-leg and boundary
directions. The 12- and 15-significant-digit cases stayed within
1e-9 degrees; the 6- and 9-digit cases did not. Twelve significant
decimal digits per direction component are the lowest tested precision
supporting the full guard in that simulation. Below this precision,
boundary decisions are not guaranteed. Arbitrary STEP exporters and
additional geometric or transformation errors were outside the model.
For scale, 2e-8 degrees is twenty times the maximum comparison guard.
Split bevel planes are not combined for angle measurement.
Multiple bevels and split conical faces remain outside this contract.
The legs and angle are judged independently. `chamfer_check.angle_check`
reports whether the angle was requested, its status, nominal, tolerance,
measurement, signed deviation, method and reason. A proved dimensional
defect takes precedence over unsupported angle evidence. CLI exit priority
for a batch containing an explicit angle is input error (2), fail (1),
unsupported (3), pass (0). Legacy-only batches retain their historical
unsupported-before-fail ordering.
