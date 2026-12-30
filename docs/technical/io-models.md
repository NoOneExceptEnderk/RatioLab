<a id="modelli-adattati-ai-collegamenti-di-ingresso-e-uscita"></a>

# Models adapted to input and output connections

The **Drive · input and output** panel selects which members drive the mechanism, provide the output and attach to the frame. It also adapts the geometric connections.

<a id="cosa-cambia"></a>

## What changes

| Family | Adaptation of alternative arrangements |
|---|---|
| Conventional planetary, including double-helical | Shafts and retainers that assumed a fixed ring are removed; independent hubs for the sun, carrier and ring. Carrier passages leave the central shaft clear. Old covers that would intersect the new mounts are removed |
| Conventional two-stage planetary | Output of the first stage and input of the second connected by two hubs and an intermediate plate: the connection changes with the selected members. External mounts and fixed members remain independent |
| Single-/double-disc cycloidal | The ring wall spans the disc stack. Plain pins are integral circular lobes. Optional roller bearings use pockets. Ring output uses the solid ring and leaves the external support and frame attachment to CAD |
| Harmonic, cup/flat cup/hat | Flexspline mount only on the bottom/diaphragm or rigid flange; generator shaft and annular ring mount on the open side. The flexible toothed part is not treated as a rigid hub |


<a id="come-leggere-gli-attacchi"></a>

## Reading the mounts

- Orange: input, flange with **4 nominal holes**.
- Green: output, flange with **6 nominal holes**.
- Grey: member to be fixed, flange with **8 nominal holes**.

Hubs touch the face of the indicated member or occupy its bore as a nominal shaft. Coaxial connections use distinct radial bands and axial positions. The extension comes from the family's shaft dimension, where present, or from 8 mm; flanges and walls come from the model dimensions. The geometry follows parameter changes.

When you choose a new arrangement with adapted mounts, **Supports** is enabled to show them. You can hide them again. Preview, STEP, STL and bill of materials use the same solids; JSON and metadata retain the existing arrangement identifiers. The JSON report contains `mount_interfaces`, with member, role, supporting part, axis and dimensions; `interstage_mounting` describes the connection between the two stages.

Alternative planetary and cycloidal arrangements use manual shaft dimensions. The panel provides a button for switching to manual dimensions. Cycloidal ring rollers are selected independently in Assembly.

[Mixed multistage](mixed.md) uses fixed member roles: sun to carrier with the
ring fixed, or pinion to wheel. It connects each stage to the next by a
nominal solid or hollow shaft.

<a id="limiti-meccanici"></a>

## Mechanical limits

Worm drives use worm input and wheel output. Output-driven strain-wave
arrangements require hardware-specific breakaway data. See
[Strain-wave backdrivability](calculations.md#strain-wave-backdrivability).

These are **nominal mounts**, not industrial joints already sized for service. The holes are actually present, but do not represent a selection of commercial bolts. Torque transfer between shaft and hub (key, spline, clamping or another method) remains to be defined, together with tolerances, bearings, axial retainers and frame. Contact between two solids does not automatically create a CAD constraint.

Fixed flanges require an external frame; moving housings require suitable supports. Load capacity, fatigue, stiffness and the complete swept envelope are not verified. The geometric check concerns the reference pose.

<a id="riferimenti"></a>

## References


## Wolfrom fixed topology

The two-rim Wolfrom (spur, helical or double helical) has one supported connection: sun input, first ring
fixed, second ring output. The carrier and compound planets are internal moving
members. Its exposed second annulus is the output interface; the model does not
add the alternative-arrangement mounting flanges described above. Reversing input
RPM changes speed signs without changing member ownership. See the [Wolfrom
reference](wolfrom.md) for the derived module, clocking and nominal connection
limits. No physical backdrivability result follows from this kinematic choice.
