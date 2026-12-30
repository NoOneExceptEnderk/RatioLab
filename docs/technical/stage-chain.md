# Ordered stage chains

The chain reuses ordinary, validated gear geometries and their right-hand
member speed conventions. Reference equations and standalone checks:

- Fixed-ring planetary: [KHK Gear Systems, §17.1, equations 17.1, 17.3
  and 17.7](https://khkgears.net/new/gear_knowledge/gear_technical_reference/gear_systems.html).
  Relative to the carrier, an external sun/planet mesh obeys
  `Zs(ωs−ωc) + Zp(ωp−ωc) = 0`, and the internal ring mesh gives
  `(ωs−ωc)/(ωr−ωc) = −Zr/Zs`. For `ωr=0`, `ωc=ωs/(1+Zr/Zs)`.
  The KHK 16/16/48 example gives `+1200 → +300 rpm`, planet `−600 rpm`.
  More generally, `Zs ωs − (Zs+Zr) ωc + Zr ωr = 0`. Fixing one member
  makes the ratio the negative output coefficient divided by the input
  coefficient, even at zero speed. At 18/18/54 teeth, sun input with the
  carrier fixed gives `+1200 → −400 rpm` at the ring; ring input with
  the sun fixed gives `+1200 → +900 rpm` at the carrier. Swapping the
  moving members inverts the ratio.
- Parallel pair: [KHK ABCs of Gears B, pp. 4–5, equations 1.1–1.2,
  p. 19, equations 2.13–2.14](https://khkgears.us/media/fqrlut1m/abcs-of-gearing-b.pdf).
  `i=ωp/ωw=−Zw/Zp`, and reference center distance
  `a=mn(Zp+Zw)/(2cos β)`; composition uses the modeled working axes.
  An internal mesh reverses the sign of the pitch-line constraint (KHK
  [Calculation of Gear Dimensions §4.1–4.2, tables 4.1 and 4.6](https://khkgears.net/new/gear_knowledge/gear_technical_reference/calculation_gear_dimensions.html)):
  `Zp ωp − Zr ωr = 0`. For 18/54 teeth the local ratio is `+3`
  forward and `+1/3` in reverse.
- Bevel pair: [KHK Gear Technical Reference §4.4, table 4.17, items
  5–8](https://www.khkgears.co.jp/gear_technology/basic_guide/khk372/).
  See [bevel pair](bevel-pair.md) for pitch equations and independent KHK
  benchmark. The wheel axis is +Z, the pinion axis +X; the nominal external
  rolling ratio is `−Zw/Zp`, reciprocal for reversed power flow.
- The [generated hypoid pair](hypoid.md#coordinates-and-reference-dimensions)
  uses the exact prescribed roll `ωp/ωw=−Zw/Zp` in its generating
  transformation. The pinion is +X through `(0,E,0)` and the wheel is +Z
  through the origin. No third-party hypoid dimension formula is substituted
  for that custom generating surface.
- The [offset face pair](face-gears.md#units-axes-and-dimensions) uses NASA
  CR-2000-209909 part 1 equation 24 and part 2 equations 63–69 expressed in
  the generated +X/+Z axes: `i=Zw/Zp`, reciprocal in reverse.
  A 24/72 pair with −10 mm shaft offset gives the same `+3` ratio as the
  intersecting pair and preserves the −10 mm offset when placed.
- [ZA and ZI worms](worm.md#wheel-envelope-in-the-applications-axes) use
  Houser & Su, pp. 18–19, equations 4–5 and 11–13. In these +X/+Z frames
  `i=h Zw/S`, for starts `S` and hand `h=±1`. One start and 30 teeth
  give `+1500 → ±50 rpm`; this is worm-driven and does not imply
  backdrivability.

## Rigid placement and shaft direction

Points and axial extents are in mm, angles in degrees at the document
boundary, right-handed rotations in radians internally, speeds in rpm.
Let `u` be the positive **travel** direction through a port, and `s=±1`
relate its standalone positive spin axis to `u`. Input travel points inward
from the mounting face; output travel points outward. The two faces of a
forward parallel pair give `s_in=s_out=+1`; its reverse flanges give
`s_in=s_out=−1`. Bevel and hypoid heel seats give `s_in=−1`, `s_out=+1`
in either I/O scheme. Face pairs use the upper-X pinion end and the
lower-Z backing face, so both signs are −1 in forward and +1 in reverse.
Right-hand angular velocity continuity gives
`ω_next,in = ω_prev,out s_prev,out / s_next,in`. The stage's own signed
ratio then gives `ω_next,out = ω_next,in / i_next`. The total signed ratio
is defined even at standstill: multiply local ratios and link polarities.
The inverse recovers input rpm, negative input reverses every moving member,
and zero input produces zero member rates.

Build a proper orthonormal basis `B=[x,u×x,u]` using the port's transverse
datum `x`. Relative roll `θ` about the incoming shaft gives
`R = B_prev,out Rz(θ) B_next,inᵀ` and `t = target − R p_next,in`.
The first stage uses its own incoming basis as the target and retains its
original incoming point. This maps all child points by `Rp+t`, vectors by
`Rv`; it preserves local shaft angle, center distance and signed skew.
No child rotation is reflected. Internal planets spin about their own
transformed axes and translate by the orbit of their transformed centers.

A synthetic independent hand check: place a +Z pair of interaxis 80 at a
90° roll, then its output displacement is +80Y. A 90° intersecting stage
connected next aligns its inward input axis (−X) to +Z. With its input
transverse datum +Y matching the rolled output datum +Y, its +Z output
transforms to +X. A hypoid input offset of −2 must remain −2 on the
transformed local Y direction; it cannot change the inter-axis distance.
With ratios `4, −3, −2, −2` and +1200 rpm, the respective outputs are
`+300, −100, −50, −25 rpm`; reversing and stopping give +25 and 0 rpm.

## Physical scope

The planner retains the ordinary tooth contours, supports and construction
dimensions. An interstage link replaces a removable plain cylindrical shaft
over its original span, runs into an actual circular bore, or terminates in
a nominal flange adapter. Only the backing through-bore depth is seated on
the face wheel; the tooth crest height is excluded. The worm uses its
negative-X journal end and positive-Z wheel face, or the real wheel hub for
a separate-rim construction. Unconnected bored ends remain open.

Reverse parallel and alternate planetary arrangements keep their existing
flanges, hubs and shafts. A drilled adapter repeats the flange pattern and
provides a central round shaft socket. A drilled annular stand-off is added
only where another part projects beyond the flange and there is enough radial
space inside the bolt circle. The internal pair keeps the complete toothed
ring; its annular neck starts on the exposed upper face and places the socket
above the pinion and its shaft/supports in either direction of drive. The
neck opening clears the radial envelopes of any parts that project above the
ring face, including a catalog pinion bearing block. For a drilled ring, the
original holes continue through the neck, flange and adapter at the original
pitch diameter. A narrow annulus is refused if clearance would leave less
than the required nominal wall or intersect the drilling. The link terminates
at the adapter's inner face. These are nominal plates and seats; the BOM
does not assign a fastener SKU or qualify the fits and load path.

If seat radii differ, a conical transition lies between the face datums.
The initial gap is the outward projection of both nominal
stage envelopes past their ports plus 0.5 mm. If a folded route returns
into the prefix, the planner extends a joint that opens a separating plane.
External terminals retain their modeled shaft, bore or flange adapter.

Supported geometry has one rotary input and one rotary output. Planetary
accepts all six ordinary schemes when their actual flange routes are clear.
Parallel, internal, bevel, hypoid and face pairs can use either rotary member
as input. The [coaxial/eccentric port adapters](stage-ports.md) handle
cycloidal, harmonic and Wolfrom stages. Nested trains, legacy Mixed as a
child, keyed/D-shaped or noncylindrical seats and a missing port are rejected.
Ordinary Mixed projects retain their existing reader and generator.

The [classic differential](differential.md#classic-configuration-direct-carrier-input-and-two-side-outputs)
has two side shafts and only the single constraint `A+B=2C`; prescribing the
preview speed difference does not physically secure either shaft. A dedicated
fixed-side construction would give a single output at `2C`, but the ordinary
model has no such attachment or role. The wrist has two independent inputs
and its output axis follows the carrier; even setting one input to zero
still moves that axis under drive. Equal and opposite input speeds require a
separate linkage and are not an ordinary one-input construction. A
[rack](rack.md) has linear travel in mm limited by its finite working
stroke. It cannot provide the rotary rpm and shaft seat required even
at the end of a chain.

Placement is nominal. At construction phase, the Rust planner checks oriented
boxes enclosing each body and circular cylinders enclosing each shaft span,
including the free span along both incident stages and the seats against
non-mating stages. It allows nominal contact at the mating seat. All three
spans use the same origin, basis `(x,y,u)` and axial stations as the emitted
shaft. For axial half-length `h` and radius `r`, the interval on a unit
candidate axis `n` extends `h |n·u| + r hypot(n·x, n·y)` to either side of the
projected center. This retains the actual transverse scaling of the emitted
shaft within the frame validation tolerance. In an orthonormal frame its
radial term is `r ‖n×u‖`, independent of shaft roll. A tapered free span uses
the larger of its two seat radii as a conservative bound.
The planner tests the envelope basis axes and their nonparallel cross
products. These are exhaustive separating-axis candidates for two boxes;
for a cylinder they can prove separation, but failure to find such an axis
does not prove a collision.
With a fixed roll, each interval boundary on an axis is affine in a
joint's gap. Increasing a gap translates its suffix and extends the free
span at the downstream end; the upstream end and first stage remain anchored.
The solver tries the latest feasible joint for each overlap and clears
projections by 0.05 mm. It reports a
blocking pair when no available extension proves separation along a tested
axis or the budget (128 corrections / 10 m added per joint) is exhausted.
This greedy envelope check can conservatively refuse a hollow, tapered or
interleaved shape, and does not certify continuous-motion clearance or optimize
global length.
Bore/shaft coincidence denotes nominal seats; faceting
may produce small apparent interferences at them. Supports, keys, fits,
axial retention and mechanical strength remain CAD/engineering work.
Assembly STEP/STL retain the placed coordinates and omit display state.
Profile exports remain local planes with explicit world frames. Editable
SolidCraft links, combination search and backlash proposals do not operate
on the full chain.

## Shared document contract

The source is an ordered list of 1–4 `{family, parameters, angle}` records
from ordinary model drafts. `parameters` includes `_decimal_inputs` when
present; `angle` is degrees as a JSON number or exact decimal string.
Rust reduces the exact rational degree value modulo 360 before sampling for
rotation. Import converts a decimal comma in angle text to a point while
preserving all digits and full turns.

The first record's `parameters` store the transmission's `input_rpm`,
`input_torque` and overall `efficiency`. Editing any of them from any
stage updates the first record. Older projects can retain different values
in later records. These do not contribute additional loads or losses.
`insert`, `move`, `remove` and `replace` prepare independent drafts. Their
positions are zero-based, and `move` takes the **final** position. The new
first stage inherits all three inputs and their exact sources unless a
replacement explicitly requests `keep_input=False`. Generate the entire
candidate successfully before recording it in history. Active position,
ghost visibility, motion phase and construction plane belong to the view.

`analysis.stage_parameters[i].summary` contains compact local dimensions and
standalone geometry metrics. Chain operating speeds and signed ratios are
in `analysis.kinematics.stage_results[i]`; unit-speed child evaluations do
not supply operating loads or speeds for these summaries.

The interactive BOM groups matching catalog items across the chain and shows
the number contributed by each stage. Different catalog codes stay in separate
rows. A selected subset keeps the source stage number for each item.

`ratiolab-stage-chain/1` contains `stages` with optional `quality` and
`component_sheets`. The format identifier differs from standalone project
JSON so older readers fail at import rather than loading only part of a
transmission.

For topology edits use `stage_chain.edit` (`stage_edit` on the web), which
also returns `old_to_new`: one entry per old stage, destination zero-based
or `null` for removal. A pure move can return a nonidentity map even for
equal drafts. Apply `component_sheets.remap_chain(before, after, old_to_new,
metadata)` on GTK once the new design is accepted; the browser can pass
`stage_remap` and the old `design_id` to `stage_generate`. Save results, not
the transient remap. A validated matching component moves with its stage.
Removed, changed or otherwise unmatched records (including interstage
shafts) are retained as inert `stage_chain_archive` component-sheet keys.
An unmatched stale chain sheet never supplies limits to a new component.
