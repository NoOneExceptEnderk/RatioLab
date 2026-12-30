# Strain-wave motion in a placed stage

The chain reuses the ordinary strain-wave geometry, material references and
[speed equation](strain-wave.md#reference-and-coordinate-conventions).
In the harmonic child's local frame, positive spin is about +Z:
`2ωwave + Zflexωflex − (Zflex+2)ωcircular = 0`. The fixed member has zero
speed. For 60 flex teeth and a fixed ring, a local wave input of −300 rpm
gives +10 rpm at the flexspline. A +900 rpm train input through a
sign-preserving link and a conical stage of ratio −3 gives that same local
input, and a total input/output ratio of +90. Reversal changes the rate signs;
at zero rpm the signed ratios stay defined.

The front ends integrate independent material and wave angles relative to
the chain phase `p`, in radians. A coordinate with speed `ω` uses
`θ = (ω / reference_rpm) p + offset`. At a speed edit at `p0`, the new offset
is `old_offset + p0 (old_rate − new_rate)`, independently for both angles.
An edit can therefore stop or reverse the drive without a jump.

For a transformed stage with orthonormal basis `R` and origin `o`, a point
`P` enters the shader already in world space. The shader takes its axial
coordinate in `Rᵀ(P−o)`, replaces the two transverse coordinates by the
ordinary [pitch-arc map](strain-wave.md#prescribed-pitch-arcnormal-map) and
returns the point through `R` and `o`. Normals are transported in the same
local transverse basis; the axial normal component is retained. The rigid
drag-preview matrix is applied afterward. Flat, cup and hat variants keep
their own immutable material coordinates and per-stage coefficients, even
when the chain contains different flexspline dimensions.

Cycloidal and Wolfrom eccentric/planet orbits use two rates in the same
phase system: absolute spin about the moving body's nominal center and
translation by the orbit of that center around the stage axis. The Rust
planner places both pivot and center as points, and the axis as a direction.

The animation is a prescribed display deformation. STEP/STL represent the
nominal assembled shape. Moving interference on a placed flexspline remains
incomplete; no elastic, loaded-contact or continuous-motion clearance claim
is made. Exploded and tooth detail views show nominal geometry. Nominal
packing bounds stay separate from the strain-wave display.
