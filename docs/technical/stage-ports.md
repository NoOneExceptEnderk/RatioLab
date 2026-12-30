# Cycloidal, strain-wave and Wolfrom stage ports

These members all rotate about the ordinary model's +Z axis. A stage chain
uses the nominal shaft ends of the selected input and output members:

| Construction | Rotary attachments |
|---|---|
| Single- or dual-disc cycloidal | The separate round eccentric shaft engages every cam bore. An integral eccentric keeps its stepped body and gains a coaxial socket on its journal end. The pin flange uses its actual bored seat. A moving ring gets an adapter on the side opposite the other active member. |
| Strain-wave cup, flat cup and hat | The wave generator uses its circular bore or the exposed face of its rigid mount. The flexspline uses the bore of its rigid diaphragm or attaches to the rigid hat flange; its deforming tooth band is never used as a seat. The circular spline uses its own annulus, with the opposite end used when the wave generator is also active. |
| Two-rim Wolfrom, spur or helical | The sun shaft already provides a round interface. The exposed second ring carries a separate output adapter. Its neck reaches past the carrier and pins before closing into a bored web. The first ring remains fixed. |

An unmodeled shaft is represented by a straight round blank with an 8 mm
terminal extension. The interstage link replaces that blank over its complete
span. A stepped eccentric, flange, carrier, gear, neck or web is never marked
as a removable shaft. The adapter closes at least 0.25 mm past the ordinary
bodies on its side. Around axially overlapping parts, the neck checks radial
envelopes with a 0.05 mm construction allowance and requires at least 0.5 mm
of uninterrupted annular material. The nominal web bore uses the driven pin
shaft diameter, the strain-wave diaphragm bore, or the Wolfrom sun shaft
diameter, as applicable. Where the hat has no diaphragm bore, the preferred
shaft radius is twice the diaphragm thickness, capped at the radius of a
centered disk clearing the actual rigid attachment opening. These are
geometric datums. Complete torque transfer,
bolts, tolerances, material, bearing support and axial retention in CAD.

Direct cup/flat-cup diaphragm pilots and direct wave-generator pilots use the
smallest inscribed radius across the engaged sampled bore sections, less
0.001 mm radially. This keeps the analytic STEP pilot or equal-radius link
inside the faceted mate even at a chord midpoint. Geometry quality does not
resample these explicit bore sections. This allowance is a numerical geometry
margin; it does not specify a fit class.

The motion model and the existing ordinary generators remain the authority
for teeth, member rates and prescribed flex. A radial sleeve clearance check
encloses off-axis bodies by their orbit radius plus their own profile radius.
For prescribed flex, with ellipse axes `a ≥ b`, ellipse point `E`, outward
unit normal `n`, and signed normal offset `d`, `E·n ≥ b`. Hence the outer
bound for `|E + d n|` is `a + d` when `d ≥ 0` and
`sqrt(a² + 2 b d + d²)` otherwise. The per-vertex deformation weight blends
this bound with the circular reference bound. These conservative checks can
reject a build with insufficient proven space. They do not qualify gear
contact, elastic behavior, load capacity or whole-chain swept clearance.

Noncircular external profiles are unsupported on moving chain seats. A moving
cycloidal eccentric in the printed two-bolt construction also requires a
different connection: the protruding fixing hardware is outside the nominal
round-seat contract. Cycloidal output-shaft keys, retaining rings and shims
require their original machined shaft, so drafts that generate them are
rejected for chains. A request the ordinary generator does not fulfill
(for example, a key unavailable at the selected shaft diameter) does not
block the round port. Bolt-only mounting requirements remain available.

## Rate convention and references

Positive member rates always refer to ordinary local +Z, even after the
child is placed on an inclined axis. An input port points from the exposed
shaft end inward; an output points outward. `speed_sign` is the direction
of that travel axis relative to ordinary +Z. This distinction matters, for
example, when the strain-wave input travels from the mouth into the cup.

- Cycloidal, with eccentric, pin flange and ring rates `we`, `wo` and `wr`:
  `we + (N−1) wo − N wr = 0` for `N` ring rollers and `N−1` lobes.
  At 60 rpm and 16 rollers, the pin flange runs at −4 rpm with the ring fixed;
  the ring runs at +3.75 rpm with the pin flange fixed. See
  [calculations](calculations.md#cycloidal) and
  [Wolters et al., US9321595B2 Fig. 20](https://patents.google.com/patent/US9321595B2/en#description).
- Strain wave: `2 ww + Zf wf − (Zf+2) wc = 0` for wave, flex and circular
  spline rates. A 60-tooth flex and 62-tooth circular spline give −30:1
  (fixed circular spline) or +31:1 (fixed flex). See
  [Yu and Ting, Kinematic Model](https://gearsolutions.com/features/application-of-finite-element-analysis-for-the-strain-wave-gear-tooth-surfaces-design-and-modification/)
  and the [prescribed map](strain-wave.md).
- Wolfrom: with sun `S`, fixed ring `Rf`, planet rims `P1`, `P2` and
  second ring `Ro`, `i=(1+Rf/S)/(1−Rf P2/(P1 Ro))`. The 18/162, 72/59,
  135-tooth benchmark gives +600:1. See
  [Singh et al., §II-D eqs. 7–8](https://arxiv.org/html/2510.07197v1#S2.SS4)
  and [the construction notes](wolfrom.md). Their numerator and mesh
  relation apply here; their optimization constraint on ring size does
  not define the RatioLab tooth-profile family.

Swapping the input and output with the same fixed member inverts its ratio.
With a fixed topology, all member rates reverse with input speed and become
zero at standstill; the geometric ratio does not change.

## API contract

`eligible(family, parameters)` raises `ValueError` for unsupported drafts.
`ports(child)` receives the validated ordinary child at unit input RPM,
before extracting its motion. It adds stage-only solids atomically, records
their attachments in `child.analysis['stage_ports']`, and returns two port
records plus the zero-based indices of the replaceable solid shafts. The
part `port` dictionaries carry the authoritative ordinary member's rate
from `analysis['kinematics']`; `motion.build_plan` provides their rigid
motion. The chain planner places these parts and computes link speeds.
The harmonic tooth band still uses its separate deformation mapping.
