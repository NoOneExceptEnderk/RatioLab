# Mixed multistage trains

The shared [Rust plan](../../rust/geometry-kernel/src/mixed_train.rs) composes
one to four stages. Each uses its own normal module `m` in mm. Both stage
types use spur teeth, so normal and transverse module and reference pressure
angle are equal. Planetary stages use 25° and external pairs use 20°.

## Operating equations

Coordinates are right-handed, with shaft axes parallel to world +Z. Positive
speed is counterclockwise when looking from +Z towards XY. Speeds `n` are in
RPM and `z_s`, `z_p`, `z_r` denote sun, planet and ring tooth counts:

```text
Fixed-ring planetary:
  z_r = z_s + 2 z_p
  n_r = 0
  n_c = n_s / (1 + z_r/z_s)
  n_p = n_c - (z_s/z_p) (n_s - n_c)
  i_stage = 1 + z_r/z_s

External spur pair (z_in pinion teeth, z_out wheel teeth):
  i_stage = -z_out/z_in
  n_out = n_in / i_stage
```

The carrier `c` is the planetary output and sets the planets' orbital rate;
`n_p` is their absolute spin. Equally spaced planets require `(z_s + z_r)`
divisible by the planet count. See [KHK, Gear Systems](https://khkgears.net/new/gear_knowledge/gear_technical_reference/gear_systems.html),
§17.1, equations (17.1), (17.3) and (17.7), Table 17.1, and
[parallel-shaft compound reducers](parallel.md#references-and-conventions).
As an independent benchmark, KHK's 16/16/48 fixed-ring example gives 4:1:
input +3000, 0 or −3000 rpm gives carrier +750, 0 or −750 rpm.

Each output is the next input. The product of stage ratios is the signed
input/output ratio; multiplication by that ratio recovers the input from the
output. At zero speed the tooth-count ratio is still defined. Negative input
reverses moving members without swapping their roles. Assumed overall
efficiency affects the power and torque estimates only.

## Placement and shafts

The first input starts at XY = (0, 0). A planetary stage keeps the input and
output axes coaxial. For a spur pair the output is displaced by
`a (cos θ, sin θ)` from its input, where `a` is the working centre distance
(nominally `m (z_in + z_out)/2`) and the angle `θ` is measured from world +X
towards +Y. The next stage starts at the preceding output XY.

The first axial datum is 0 mm. For stages `j > 1`, let `s_j` be the requested
minimum datum spacing and `lo`, `hi` the local minimum and maximum Z of
the stage bodies. Then the next datum is
`Z_j = Z_(j−1) + max(s_j, hi_(j−1) − lo_j + 0.5 mm)`.
The 0.5 mm is a nominal separation between stage envelopes.
Each intermediate shaft spans from the start of its driving output seat
to the end of the next input seat. The first and last shafts extend 5 mm
beyond their respective outer stage envelopes at the free end. A hollow
intermediate shaft has an inner radius half its outer radius. Complete
fits, keys or splines, axial retention, bearings and frame mounting in CAD.

A SolidCraft link exposes editable dimensions for the active stages. To change
the number or type of stages, change the design in RatioLab and create a new link.

## Default example and limits

Two 18/12/42 planetary stages (sun/planet/ring, module 2 mm, four planets
each) drive an 18/54 pinion/wheel pair (module 1.5 mm). The speeds are
3000 → 900 → 270 → −90 rpm, with a signed ratio of −100/3 and stage centre
distances of 30, 30 and 54 mm. Both planetary meshes are reported separately.

The default 12-tooth planets trigger rounded-rack undercut warnings. The
warnings describe root trimming; the nominal contact calculated for the
sun–planet and planet–ring meshes lies on the usable involutes (contact
ratios about 1.35349 and 1.11096, respectively; the external pair is about
1.64876). See [paired planetary rings](calculations.md#paired-planetary-rings)
for the neutral transverse polygon check and its scope. Neither this result
nor the preview qualifies full-assembly clearance over time, physical load
sharing or manufacturing. See the [construction presets](variants.md#optional-construction-presets)
for body options and their limits.
