# RatioLab user guide

[Documentation index](README.md) · [Download and installation](installation.md) · [Agent integration](mcp.md)

This guide follows the current source tree. Published installers, a local build
and the hosted browser can differ; check the running version and its release
notes for feature availability.

Quick paths: [Workspace](#workspace) · [Combine stages](#combine-stages) · [Settings and themes](preferences.md) ·
[Keyboard/mouse presets](keyboard-shortcuts.md) · [Preview and phase](#preview-and-motion) ·
[Tooth tips](tooth-tips.md) · [Projects and exports](#save-load-and-export) ·
[Metrology](#theoretical-gear-metrology) · [Working backlash](#solve-working-backlash).

Choose **Tooth type** for a single planetary stage or a single parallel
gear pair. To combine stages, use **Manage stages**. A cycloidal drive with
two opposing discs still forms one stage.

The **Rack and pinion** family converts pinion rotation to finite linear travel
along +X. Playback stops at its working limit; reverse input speed or reset to
move back. It has no rotary repetition period. Its explicit axial construction
retains the separate 0.003 mm vertex-trace limit; the general surface-detail
setting does not certify total rack/profile accuracy. See [rack](technical/rack.md).

An opt-in [mathematical CAD recipe](technical/mathematical-cad-contract.md)
supports source regeneration independently of preview meshes. Initial native
SolidCraft coverage is straight extrusions; other CAD constructions retain their
declared export/prototype limits.

## Combine stages

Start with an ordinary model. For example, set the pinion and wheel of a
**Parallel shaft reducer**, open the model catalog, choose **Bevel gear pair**
and select **Add stage**. The first card is the input, the last is the output.
Drag the new card before the parallel pair to put the bevel at the input, or
leave it last to turn the output axis. Confirm with **Add stage**.

- Combine up to four compatible single stages: parallel, internal, planetary,
  bevel, face, hypoid, worm, cycloidal, strain-wave or Wolfrom. Choose the
  driving member in **Motion** where available. Worm stages use worm input.
  Connections require round seats and space for shafts and adapters. Rack
  travel is linear; differentials need additional constraints. Nested trains
  and **Mixed multistage** cannot be stages. Mixed keeps its own editor.
- On the desktop, open the stage selector (for example, **Stage 1 of 4**)
  just above the results. Each row shows the stage number, thumbnail, name
  and signed ratio. A check mark identifies the active stage. Selecting a
  row switches the parameter editor and keeps the current view.
- Choose **Detail** for the selected stage’s results or **Assembly** to
  highlight that stage in the complete transmission and see the totals.
  When space is tight, both choices move into the stage selector.
  Switching stages or views does not create an undo step.
- Open **Manage stages** at the bottom right of the preview. You can also
  select a thumbnail here and choose **Edit selected stage** to return to
  the model controls. **Replace stage** changes only the active one. **Arrange stages**
  and **Remove stage** operate on the transmission, regardless of the model
  highlighted in the catalog. Instead of dragging, select a card and activate
  an arrow, including either end. **Apply order** makes one undoable change.
  **Escape** or **Cancel** discards the preview.
- The motion bar sets the signed input RPM of the entire transmission.
  Input torque and assumed overall efficiency also apply to the entire
  transmission. You can edit them from any stage. Adding, replacing,
  reordering or removing stages keeps all three settings. If an older
  project lists different values, RatioLab uses those of the first stage.
  Removing a middle stage reconnects its neighbours. A single remaining
  model returns to the ordinary editor unless a nonzero placement angle
  or negative input requires a one-stage project.
- In detail, results use the selected stage’s actual input and output speeds.
  In **Assembly view**, results show the total ratio, output speed and count.
  Signs refer to local shaft axes. At zero speed the ratios still apply.
  The grid in detail sits at the active stage's base. In **Manage stages**,
  toggle **Previous stage** and **Next stage** independently.
- On the desktop, **Manage stages → 3D assembly** has its own camera. Switch
  between **All stages** and **Isolate stage**. In either desktop viewer,
  click an exposed translucent part to edit its stage. If a neighbour blocks
  the active stage, it disappears until you orbit clear of it. Your visibility
  choices stay in effect. The active stage has priority where parts overlap.
  In the browser, use the thumbnails to switch between isolated stages.
- In the desktop manager, drag the **Angle (°)** slider or the dot on the
  **Dial**. **On axis** centres the input shaft; press it again to return to
  your previous camera. Release to commit one edit, or press **Esc** during
  the drag to restore the previous angle. **Interstage shafts** highlights
  the selected stage's connections.
- Choose **Assembly view** and drag the dot around the selected input shaft,
  including on coaxial stages. Downstream stages follow. If the shaft is
  edge-on, orbit the camera. Release for one undoable edit, or press **Esc**
  to cancel. Click a part to return to its stage in detail.
- **Snap rotation** starts at 15° from local zero. Choose 1°, 5°, 10°, 15°,
  30°, 45° or 90°, or apply a decimal increment greater than 0° and at most
  360°. Half steps round away from zero. Hold **Shift** to rotate freely,
  or turn snapping off. To bypass snapping, type a signed **Angle (°)** in
  the manager and press **Enter** or **Apply angle**. Whole turns are kept.
  In the desktop manager, press **Enter** on the focused dot to edit this field.

The planner checks nominal envelopes and can reject a folded layout. It does
not certify moving clearance, shaft fits or strength. Placed strain-wave
motion is prescribed; elastic analysis and interference checking for that
deformation are unavailable. Combination search and
working backlash adjustment require a standalone model. See
[placement and limits](technical/stage-chain.md).

## Workspace

On desktop, click the model thumbnail at the top left to open the illustrated
catalog. Choose a family and a construction, then **Use model**.

To follow the examples below, download the [20/60 gear pair](../examples/tools-01-base.config.json).
On GitHub, choose **Download raw file**. In RatioLab, choose **File → Open project…**
and select the saved `.json` file. The 20-tooth pinion drives the 60-tooth wheel
at one third of the input speed in the opposite direction.

The desktop preview shows the mechanism beside the parameter panel. Read the
results below the model, then use the motion controls to play, pause or inspect
a particular phase. The orientation cube and navigation controls are at the
upper right. The sliders icon opens **Display options** without resizing the preview.

![RatioLab desktop workspace with a 20-tooth pinion driving a 60-tooth wheel](../assets/screenshots/workspace.png)

**Tools** opens a menu over the preview. Scroll to see all seven entries in a
short window. Availability depends on the current model:

- [Components / measure…](#components-and-surface-measurements) opens the part list,
  measurements and [production and inspection sheets](component-sheets.md).
- [Check interference…](#check-interference) tests sampled positions.
  [Gear metrology…](#theoretical-gear-metrology) calculates inspection dimensions.
  [Solve working backlash…](#solve-working-backlash) proposes a new centre distance.
- [Bill of materials](#bill-of-materials) lists additional parts and mounting requirements.
  [Calculation report and Model notes](#calculation-report-and-model-notes) open
  different chapters of the same reader.

**Find combinations…** sits below the model selector. See [combination search](#find-geometric-combinations)
for quick and advanced searches. The [illustrated Tools exercises](tutorials/tools.md)
in nine languages show the desktop 0.2.2 Tools revision. Some controls have moved
or changed names since then. See the [browser guide](web-app.md#use-the-workspace)
for the web interface.

On desktop and in the browser, the parameter panel has three tabs below the model:

- **Dimensions:** geometry, tooth counts, modules, profiles and clearances.
- **Motion:** input/output members, operating speed, torque and nominal loads.
- **Assembly:** bearings, fits, housing/flanges, standard hardware and existing eccentric shaft construction options.

Parameters update the preview and calculations automatically. Main geometry,
shafts/bores and output connections are grouped. Look under **Advanced tooth
geometry** for profile parameters and clearances. Nominal operating loads are
collapsed under **Motion**. Results show the effective ratio and direction,
output speed and a relevant geometric dimension. For single gears, they show
pitch diameter, tooth count and width. The calculation report treats nominal
torque as an operating assumption. It gives no torque capacity rating.

Ordinary dimension edits prepare the next geometry and preview in the background.
You can continue editing; only the latest matching request replaces the model.
Export and geometry-dependent tools wait for the accepted result. Explicit
project loads and refreshes can still take time to finish.

The panel remembers the active section, advanced group and scroll position when
your choices change the fields. Linked dimensions explain their source. Use
**Change source…** to open the relevant **Assembly** section.

The house beside the RatioLab logo opens [your projects](#save-load-and-export).
**File** groups project commands, recent files, reset and update actions with
their keyboard shortcuts. The document line identifies the file and unsaved
changes. The second toolbar has **Undo / Redo** and the current model on the
left, **Language** and **Settings** on the right. The bottom bar shows model
status and component count.

At the top right, **CAD Connections** sits beside **Export**. Choose SolidCraft
or Autodesk Fusion and connect. To send a model, click **Import in SolidCraft**
or **Import in Fusion** after the document, parameters and connection pass
their checks. The arrow still lets you switch CAD applications. When available,
**Update to v…** opens the release notes and update options.

With an analysis tool open, choose **Expand tool** beside **Tools**
to give the panel the workspace area. **Restore workspace** returns to the
previous split positions and view without losing selections or tool inputs.
In panels with a diagram and a form, each side scrolls independently.
Closing the tool or pressing Escape also restores the workspace.

Hover over a parameter or the model name for a compact adjacent guide. Move into the guide to read or expand its original schematic; leaving both the parameter and guide dismisses it. Use the information button or **F1** for keyboard/touch access, and **Escape** or the close button to dismiss. Passive hover does not move input focus.

On desktop, choose **Dark** (default) or **Light** in **Settings → Appearance →
Color mode**. The browser also has theme controls under **Appearance**. Use **Language** to
change interface text. The choices match the documentation languages: English,
Italiano, Español, Français, Deutsch, Português (Portugal), Русский, 简体中文 and
தமிழ். Both choices apply immediately and are remembered for future sessions.
They do not change numeric text, units, model identifiers, project files or history.
Parameter explanations, model limits, technical messages and the desktop
[report chapters](#calculation-report-and-model-notes) use the selected language.
Localized schematics use numbered references with translated legends. The full
original calculation report stays in English. Exported calculation data keep
their original field names and values. Desktop preferences are saved in the user profile; web
preferences are saved for the current browser and site. A failed preference save
keeps the selection for the current session and displays a notice.

On desktop, open **Settings** in the second toolbar or press **Ctrl+,**.
The settings pages are listed in the left sidebar. **Appearance** contains
light/dark color mode, theme previews and text size (100%, 125% or 150%). Choose
RatioLab, Slate, Nord or Warm as a starting palette. Expand **Interface colors**
or **3D view colors** to edit a color with the picker or a hex value; press Enter
or leave the field to confirm a typed value. The reset arrow restores that
color, and **Restore preset colors** resets the selected palette's edits.
Personalizations are retained separately for each preset and light/dark mode.

**Export theme…** saves the current palette as a RatioLab theme JSON file;
**Import theme…** adds it as the imported theme for its light/dark mode. Imported
themes keep their original colors for reset, and edits can be exported again.
Theme files contain appearance colors only. Projects, model parameters, mouse
presets and keyboard bindings stay independent. The 3D controls change view
background, grid, orientation labels and selection highlighting; part colors
remain those of the model.

**Controls** selects mouse navigation, adjusts zoom and orbit sensitivity,
reverses the scroll direction and lets you customize keyboard shortcuts.
**General** contains the interface
language, parameter hover help and access to release notes and updates.
Turning hover help off keeps the information buttons and **F1** available.
Preferences apply immediately and are remembered independently of projects.

In **Controls**, choose **RatioLab**, **FreeCAD**, **Fusion**, **SOLIDWORKS**,
**Inventor** or **SolidCraft**, then select **Apply preset** to set both keyboard
and mouse controls. **Mouse navigation** can also be chosen separately without
replacing your keys; its description shows the active mouse gestures. Sensitivity
and zoom direction are preserved when applying a preset. Click a command's
shortcut to record a replacement; **Apply** confirms it and **Escape** cancels.
Enable **Sequence of two keys** for a view command such as FreeCAD's **V, F**.
**Clear shortcut** disables an assignment, the row's reset button restores its
preset binding, and **Restore RatioLab controls** restores the original keyboard
and mouse mappings.
Conflicting assignments and prefixes are rejected before changing the active
keys. View shortcuts work when the preview or orientation cube has focus;
click the preview first. File and history shortcuts retain their application
scope. See [keyboard and mouse presets and references](keyboard-shortcuts.md).

The [Settings guide](preferences.md) explains which preferences are shared,
mode-specific or exported, and how to reset or replace an imported palette.

The **Explode** slider in **Display options** shows the assembled pose at **0.00**. It opens gradually when the preview geometry can follow a clear translation path. If the path is blocked or cannot be verified for the visible components, the first step opens a clearance gap and the remaining travel increases it up to **1.00**. Moving the slider pauses motion and **Play** reassembles the view, except in [Mixed multistage](#mixed-multistage). **Initial pose** returns to the assembled pose. Geometry exports and package previews use nominal assembly coordinates. Component selection and surface measurements follow the displayed pose. Changing the amount clears existing measurement points.

Double-helical planetary reducers open by stage. The sun, planets and ring of each stage stay in mesh, and parts that cannot slide clear along the display path move together. For the single-stage reducer, show **Supports** or **Housing** to see the opening around the gearset.

Invalid input remains visible, with a field message when the generator identifies the cause. Geometry actions are blocked immediately while a geometry update is pending. Invalid geometry stops motion; the last valid model of the same family remains visible with an explicit warning that it does not match the current parameters. An incomplete or unconfirmed RPM entry keeps motion at the last valid speed. Pressing Enter, leaving the speed field or requesting a save/export confirms the entry; failed confirmation shows a field error and blocks geometry exports and CAD transfers until the speed is corrected, while prior motion continues. No automatic correction replaces an invalid numeric entry on focus loss.

Desktop and browser highlight all identified dimensions involved in a shared
constraint, independently of the message language. For example, equal planet
spacing involves the sun and planet tooth counts and the number of planets;
the second stage identifies its own tooth fields. The accompanying remedy
explains which dimensions can change. Apply one of the suggested changes and
recheck the model; suggestions do not silently edit other parameters. Errors
without field metadata remain general messages, and internal calculation
failures are reported separately from invalid input. These are geometric
construction constraints, not strength or manufacturing checks.

Numeric fields omit unnecessary leading and trailing zeros when you press Enter or leave a completed entry. Automatically displayed values use up to six decimal places (scientific notation for very small values), while calculations and saved projects retain their full precision. Explicitly entered decimal places are preserved, apart from redundant zeros; no additional decimal rounding is applied to typed input.

Projects preserve extra decimal sources in `_decimal_inputs`; keep those sources
consistent with their numeric parameters when editing JSON. Named analytic
results can include twenty-place decimal records, while sampled geometry uses
binary64 and GPU/binary STL coordinates use binary32. Displayed decimal places,
arithmetic precision and geometric interpolation are different quantities; see
[the precision contract](technical/rust-kernel.md#numerical-precision-and-sampled-geometry).

Saved configurations from earlier versions still load their geometry and kinematics. Obsolete material, stress and production settings are ignored and omitted from newly saved configurations and reports. Previously exported files remain independent snapshots.

## Agent integration

RatioLab includes an offline **MCP server** with 13 tools for discovering the
catalog, creating/editing/saving projects, Undo/Redo, inspecting components and
BOMs, searching combinations, checking discrete interference and exporting
STEP/STL/SVG/DXF or headless packages. The same generators and validators are
used by the desktop app. Files stay in an explicitly configured workspace;
project revisions prevent stale edits and existing outputs are preserved.

Native installers include the `RatioLab-MCP` console companion (`.exe` on
Windows). Python installations provide `ratiolab-mcp`; headless use needs no
GTK/OpenGL session, CAD application, API key or additional Python packages.
See [MCP.md](mcp.md) for commands, Codex/client configuration, tool contracts
and limits. MCP projects exchange compatible JSON files with the GUI; the
server maintains its own project handles rather than controlling an open window.

## Active catalog

These fifteen families are available, in this order:

| Family | Main variants or purpose |
|---|---|
| Spur gear | Single involute gear |
| Helical gear | Adjustable helix angle and hand |
| Double helical gear | Joined helices or separated by a groove |
| Planetary gearbox | Single stage with spur, helical or double-helical teeth |
| Cycloidal reducer | Single or dual disc with opposing eccentrics. See the [15:1 worked example](tutorials/cycloidal-drive-generator.md). |
| Strain wave reducer | Cup, flat cup, silk hat; generated matching ring |
| Worm and wheel | Cylindrical ZA / ZI with generated wheel |
| Parallel shaft reducer | Single gear pair with spur, helical or double-helical teeth |
| Internal gear reducer | Fixed axes; spur, helical, double helical |
| Bevel differential | Wrist or classic configuration; straight or spiral bevel gears |
| Wolfrom / 3K reducer | Two-rim spur, helical or double helical; sun input, fixed first ring, second ring output |
| Bevel gear pair | Straight, spiral, circular Zerol-style or herringbone teeth; 90° shafts; reversible ports |
| Hypoid gear pair | Generated spiral pinion; signed shaft offset; reversible ports |
| Rack and pinion | Finite spur, helical or double-helical rack; rotary input and linear output |
| Face gear pair | Generated face wheel and spur/helical/joined or separated double-helical pinion; 90° shaft directions and signed offset |

Unsupported families are rejected by both the interface and generator. Previously exported files remain independent artifacts.

### Mixed multistage

Existing **Mixed multistage** projects open in their original editor.
For a new transmission, use **Manage stages**. In the original editor,
use **+** and **−** in **Dimensions** to add a stage or remove
the last one. Select a stage in **Power path** to edit its type, tooth counts
and module. Each stage's output drives the next stage's input. Set the first
input RPM in the motion controls; the path shows each stage's output RPM.
Planetary stages use sun input, a fixed ring and carrier output. Parallel
stages use an external spur pinion and wheel and reverse the rotation.

For a parallel stage, type a precise **Wheel angle** (**Angle [°]** on web),
use a direction button (0°, 90°, 180° or 270°), or open **+Z** Top view and
drag the wheel handle in the assembled preview. The wheel stays at the
working centre distance from the pinion; later stages follow the relocated
axis. Release to apply or press **Esc** while dragging to cancel.
**Stage spacing** sets a minimum axial distance between successive stages.

In **Assembly**, select the stage's **Carrier** or driven **Wheel** body.
Ordinary models use a model-wide [Construction preset](technical/variants.md#optional-construction-presets).
From stage 2 onward, choose a plain solid or hollow **Incoming connection**. These are
nominal shafts; Mixed has no automatic bearing or hardware selectors, shaped
shaft connections or alternative drive members.

Signed RPM controls the preview: zero stops motion and negative RPM reverses
it. **Explode** separates whole stages along the shaft direction while
allowing playback. **Find combinations…** does not search Mixed trains.
Save a project to keep editable parameters. STEP, STL and profile exports
describe nominal assembled geometry, with no animation, CAD joints or native
mathematical CAD recipe. The [technical reference](technical/mixed.md)
explains the default undercut warnings, placement and connection limits.

### Wolfrom / 3K reducer

Choose **Wolfrom / 3K reducer** for a sun-driven compound planetary train. Each
planet has two rigidly connected toothed portions. The first meshes with the sun
and fixed ring; the second meshes with the output ring. The common carrier is
an internal moving member. This arrangement differs from the carrier-output
planetary model above.

Set the sun, first-planet, second-planet and output-ring tooth counts and first
normal module. The fixed-ring count and second normal module are derived to preserve pitch
centres. Face widths and the axial gap describe the two separate tooth layers.
Invalid tooth phases, singular stationary-output sets and incompatible profiles
are rejected. Input RPM accepts both signs and zero; a negative signed ratio
means that the output reverses relative to the sun.

Choose **Spur**, **Helical** or **Double helical** teeth. Helical variants expose
a signed sun helix angle; both compound rims and rings use the opposite hand.
Double helices can be joined or separated by a central groove in each layer.
That groove is separate from the axial gap between the two compound rims.
The angle changes the transverse pitch size and interaxis distance; the same
tooth counts retain the same ideal ratio.

The [default nominal example](../examples/wolfrom-spur.config.json) is 600:1. This is an equation result, not a measured
ratio, efficiency or allowable load. Both paired ring profiles and their contact
checks are recorded in the calculation report. Automatic bearing/hardware
selection and one-rim variants are outside this construction. See the
[Wolfrom equations, clocking and limits](technical/wolfrom.md).

### Bevel differential

Choose **Bevel differential** with its default **Wrist** configuration to generate three bevel gears,
two independent input stub shafts, an open carrier and a drilled output flange.
Belts, pulleys and motors are not generated; add the external drive in your CAD.
Set the module, input/output tooth counts, face width, shaft diameters and flange
dimensions in Dimensions and Assembly. **Supports** reveals the carrier and
nominal bearing envelopes and is enabled on the first visit to this family.

The choices are independent. In Assembly, **Output connection** selects the
original drilled flange, a solid shaft or a hollow shaft. Solid and hollow
shafts have an extension measured beyond the output carrier face. Hollow shafts
have a real continuous coaxial passage through the output gear/shaft/hub
assembly, with a minimum 1 mm shaft wall. This is the local output passage;
it does not establish an unrestricted cable route through the whole wrist or
through its tilt range. Flange-only dimensions and the hollow-passage dimension
are hidden when they do not apply.

**Carrier construction** offers the original open carrier or split members
with open bearing-seat halves. The split cheeks and bridges remain separate
parts; bridge lap tabs have matching joining holes, an axial clearance gap and
at least 1 mm layer thickness. Bridge ends butt against the cheek faces. Choose
the joining hole diameter and complete fastener selection, axial retention and
clamping in CAD; no stock fasteners or validated clamp capacity are inferred.

In Dimensions, **Side / output tooth ratio** offers custom counts, 1:1 teeth
or **Relative spin reduction 2:1**. The latter derives twice as many output
teeth as side teeth (up to 30 side teeth), reducing relative output spin by
two while retaining the carrier mean-speed equation. Derived output teeth are
read-only with **Change source…**; choose Custom to edit both counts. Exploring
presets preserves the earlier custom count in the current editing session.
Old configurations retain the original flange/open construction and their
custom counts. A
[hollow shaft / split carrier example](../examples/differential-wrist-hollow-split.config.json)
demonstrates the independent choices.

Set signed **Input A speed** in the motion bar and **Input B speed** under Motion.
The **Tilt**, **Spin** and **Combined** buttons demonstrate 12/12, 12/−12 and
12/0 rpm inputs. Both signs refer to the same world +X direction, although the
input shafts emerge on opposite sides. Equal speeds rotate the carrier about X;
opposing speeds rotate the output about its carrier's Z axis. Results
show both output speeds rather than a single reduction ratio. No combined power
balance or output torque is calculated without independent load data.

The ideal equations are `carrier = (A+B)/2` and
`output spin = (side teeth/output teeth) × (B−A)/2`. Output spin is relative to
the moving carrier. The working flanks are exact spherical involutes, with an
optional logarithmic spiral trace. Pressure angle is transverse. The planar end
caps form a custom blank, not a KHK standard full-depth blank. The generator
checks the common normal, root domain and continuous availability of ideal tooth
engagement; combinations with gaps between successive contacts are rejected.
Face width is limited to one third of the cone distance. Bearings and retention
require completion in CAD. STEP/STL share the preview surfaces in the nominal
pose; SVG/DXF are sections, not cutting templates. Start with the
[example configuration](../examples/differential-wrist.config.json).

The construction selector offers **Straight bevel** and **Spiral bevel**.
Spiral exposes an unsigned angle (0–45°) and local input hand (−1 or +1).
Both inputs use the selected local hand; the perpendicular output uses the
opposite hand. Sections retain fixed circular bores. Zero angle reproduces the
straight geometry exactly. Profile refinement and spiral trace chords use a
0.003 mm sampling criterion; this is not a global surface-error proof or a
manufacturing tolerance. Faceted surfaces, especially at zero backlash, still
need discrete motion checks. See the
[spiral example](../examples/differential-wrist-spiral.config.json) and the
[equations, references, custom blank and geometry limits](technical/differential.md).

The independent **Differential configuration** selector also offers **Classic**:
direct carrier input, two coaxial side outputs and an internal spider bevel on
a carrier-fixed pin. The perpendicular wrist output shaft/flange is removed.
A drilled annular carrier input mount clears side output A; the full mount
thickness is reserved before the side output's exposed extension. Choose solid,
hollow or flanged connections for both side outputs. Hollow side passages are
local; the spider and pin can obstruct a route through the complete mechanism.
Spider pin diameter and positive radial running clearance are explicit; axial
retainers and all mounting/fastening interfaces remain nominal.

For Classic, set **Carrier input speed** in the motion bar and **Prescribed side
speed difference B−A** under Motion. Outputs are `A=C−(B−A)/2` and
`B=C+(B−A)/2`, with all signs about world +X. The difference is a visualization
boundary condition, not a second motor or a speed split predicted from loads.
**Equal**, **A held** and **Counterrotate** demonstrate 12/0, 12/24 and 0/24 rpm
carrier/difference settings. A held is a prescribed zero side speed, not a
physical differential lock. Results and component roles identify the carrier
input, two outputs and internal spider; no output torque or traction is inferred.
The [classic example](../examples/differential-classic.config.json) can be
opened directly. No crown/pinion input stage, belts, pulleys or motors are generated.

## Preview and motion

### Orient and pan the preview

Drag with the **left mouse button** to orbit, with the **right mouse button** to
pan, and scroll to zoom. The **Pan** hand toggle also lets you pan with a left
or touch drag. Pan changes only the camera; it does not move mechanism parts.

Click a face, edge or corner of the orientation cube to choose one of 26 views;
drag the cube to orbit. **Home** restores and fits the isometric view. **Fit**
centres the model at the current orientation. With the cube focused, keys **1–6**
choose Front, Back, Right, Left, Top and Bottom; arrows orbit and **Home** fits.
The cube uses the same Z-up orientation as the preview.

The adjacent **Display options** icon retains Navigate/Select/Measure, Supports,
Housing, Section and the continuous Explode slider. Section and explosion remain
preview-only; pan and orientation do not edit the project or nominal exports.

**Supports**, **Housing**, **Exploded** and **Section** control the view. Cycloidal output pins remain visible when Supports is disabled, in both single and dual disc variants.

Open **Display options** in the viewport to toggle **Phase dimples** and
**Phase lines** independently. Both move with the part. The
line follows a diameter through the axis, with aligned segments on either
side of a bore. It targets a 75% span on the face or along the rack, adjusted
to the available material. Rotate the view to see marks on the back, such as
those on the face wheel. The separate **Engrave phase markers** choice in
**Export → STEP for CAD** controls which marks become part of the solid.

Use **Play / Pause** and **Initial pose** below the results. **I/O connections**
opens the Motion parameters. Playback uses the project's input RPM on
desktop and in the browser. The speed slider runs from 0 to 1,000 rpm.
The ±1 buttons adjust the speed in the selected direction. Click the circular
arrow to reverse the input at the same speed. At zero you can choose the
direction for the next slider or ±1 adjustment.

Enter a signed value between −100,000 and +100,000 rpm in the numeric field.
Press Enter or leave the field to apply it. Decimal points and commas are
accepted. Above 1,000 rpm the slider stays at its maximum while the model
uses the full value. Changing speed preserves the displayed pose. All inputs
at zero freeze the phase.

The **reference phase slider** beside the playback buttons pauses and seeks
the existing preview motion. For rotary models it shows one 0–360° reference
turn, which can be only part of a complete labelled assembly cycle. For rack
models its range follows the finite working stroke. The readout shows position
in mm, and **Motion → Remaining travel** shows the distances to the −X and +X
limits. Both follow playback and **Initial pose** automatically. Seeking does not
change RPM, tooth clocking, model dimensions, Undo history or export geometry.
It returns an exploded preview to the assembled view. Invalid/pending geometry,
unsupported motion and all-zero operating rates disable the slider.

Dragging the RPM slider previews the chosen number while the model retains its
applied speed. Release the slider to apply the final value as one Undo step.
Keyboard adjustments apply on key release; Save/Export also confirms a pending
slider choice. Cancelling the gesture leaves the applied speed unchanged.

Starting motion returns from exploded view to the assembly pose, except in
Mixed multistage. At high speeds, video sampling may cause visual aliasing.

Animation illustrates kinematics. It does not verify continuous contact, collisions, force, fatigue or usable travel. CAD and STL exports use the nominal assembly pose; package previews use the nominal pose and chosen export scope while preserving the displayed view.

The preview panel shows geometry warnings for single-gear undercut and gear-pair interference. They update from calculation data when dimensions change; full warnings remain available in the calculation report and model notes.

### Check interference

On desktop, **Tools → Check interference…** checks every component, including
hidden supports and housing. Choose a **Motion resolution**: **Quick** (30°),
**Intermediate** (10°), **Fine** (2°) or **Manual**. Review the predicted pose
count, boundary tolerance in mm and time limit, then choose **Start check**.
You can follow progress or **Cancel**. For periodic motion, the report compares
the full period of the labelled parts’ orientations and orbits with the portion
actually checked. For **Rack and pinion**, the check samples the rack’s finite
working stroke. There is no rotational period.

Select a finding to highlight both parts at the reported phase. **Restore preview**
returns to your previous view. Filtering the list leaves all findings in the
report. The check leaves parameters, Undo history and export geometry unchanged.
Edits, invalid input, switching documents or closing the tool invalidate old results.

The checker measures Euclidean distances on the shared preview/STL triangles,
including holes, concavities and 3D frames. Analytic cylinders in STEP can differ
from these facets. It separates positive clearance, boundary contact / unresolved
potential overlap, intersection with an interior witness, and containment with
positive surface margin. Expected constructed interfaces are annotated; their
intersections remain visible and suspect. Any reported depth is a witness
clearance lower bound, not exact penetration / minimum translation distance.
Results give the minimum sampled surface distance for each pair and observed
class. For meshing teeth this distance differs from [tangential backlash](#solve-working-backlash).

For a recognised, unresolved contact between a gear bore and its shaft on one
standalone parallel pair, **ISO 286 fit** lets you compare H7/g6, H7/h6, H7/k6
and H7/p6 at matching nominal diameters from 1 to 100 mm. For example, the
[20/60 pinion](../examples/tools-01-base.config.json) has a 6 mm bore. H7/h6
gives a theoretical diametral clearance of 0 to 20 µm. A zero surface distance
still calls for a fit check. These temporary choices leave the model unchanged.
Save **TXT** or **JSON** before closing to retain the fit details with the report.

**Collisions between sampled poses can go undetected.** The default limits
are 721 poses, 128 parts, 300,000 triangles and 120 seconds. Under **Check limits**
you can adjust the counts up to 10,000 poses, 128 parts and 1,000,000 triangles.
The maximum time is 3,600 seconds. Unfinished or unsupported checks are explicitly incomplete. Rigid
closed triangle surfaces and the known prescribed flexspline material map are
supported. The flexspline is rebuilt at each pose from its immutable reference
coordinates with the same triangle connectivity; stale or missing references,
unknown deformation and arbitrary warps fail explicitly. Generated worm and
bevel working geometry and the prescribed strain-wave envelope do not establish
continuous clearance or elastic response. Near-collinear triangulation faces
retain topology and use edge/point distances, with altitude below tolerance / 100.

## Components and surface measurements

Open **Tools → Components / measure…** on desktop. In **Components**, click a
visible surface or select a part in the list. Click **+** to add another part
or the check mark to remove it from the selection. You can also hold Ctrl or
Shift while clicking in the preview. **Clear selection** removes the
highlight. Source indices distinguish parts with identical names. Row tooltips
show the original name and role. Expand **Component details** for source names,
roles, BOM codes and sampled bounds. Display names do not rename parts in exports
or projects. **Isolate** shows just the selected parts, including explicitly
selected supports or housing. **Restore view** restores the previous filters.
Selection and inspection do not change parameters or Undo history. Changing only
RPM keeps component selections and isolation while clearing measurements tied to
the previous operating revision. Geometry edits and document replacement clear
obsolete selections and measurements.

Select the pinion in the [20/60 project](../examples/tools-01-base.config.json).
Compare the sampled preview bounds with **Nominal dimensions**: the tip diameter
is 44 mm, the pitch diameter 40 mm and the bore 6 mm. Facets can fall slightly
inside a nominal diameter. With one part selected, choose **PDF sheets…** to
enter [production data and inspection limits](component-sheets.md), or open
**Gear metrology…** for a supported gear.

In **Measure**, choose which references to use:

- **Surfaces:** pick two visible points. The first pick pauses motion; you can
  rotate and zoom before the second. Read the straight-line distance from A to B
  in mm. **XYZ coordinates** shows the world coordinates and their differences.
  **Measurement details** identifies the nominal, motion, inspection or exploded pose.
  Measurements use preview/STL facets. Six decimals indicate display precision;
  they cannot establish an exact CAD diameter or manufacturing tolerance.
  For animated flexible or warped parts, choose **Use nominal pose** first.
- **Axes and bores:** on a standalone parallel pair, choose two recognised
  shaft axes or circular bore centres in the model or list. Use the assembled
  view with section, explosion and tooth detail off. The references lie at
  Z = 0. Choosing the two bore centres in the example gives **80 mm**.
  Hidden shafts appear temporarily. **Reset points** starts a new measurement.

The **Components** tab offers **STEP**, **STL**, **DXF / SVG** and **Package**
for the chosen source indices only. Supports, housing and hardware are
included only when selected. These files retain nominal assembly coordinates,
source names/indices, selective BOM quantities and explicit subset metadata;
view explosion, section and motion never become export geometry. Selected
packages include portable CAD scripts/assets and checksums. Their parameter
JSON and calculation report describe the source configuration; replay the CAD
script to recreate the subset. These shortcuts open the same export choices as the header, with Selected components
chosen. Confirm the scope, source indices/names, format and destination before exporting.

## Find geometric combinations

**Find combinations…** searches the selected parallel, internal, conventional
planetary, Wolfrom, cycloidal, strain wave, worm, bevel, hypoid or face-gear
assembly. Both search modes require a single stage. Automatic tooth selection
keeps that stage count. Both cycloidal disc configurations are available.
Enter the desired **|input speed / output speed|** and any size limits. Quick
search accepts a diameter limit for coaxial constructions and separate X and Y
limits for other layouts. Results also show the Z dimension. Advanced search
accepts limits on all three axes and the same diameter limit for coaxial
designs. The diameter is measured about the assembly axis through the
outermost generated point. Enter **∞** to leave an XYZ axis unrestricted.

Use **Input and output** to choose the driving member, the output member and,
where applicable, the fixed member. The search keeps these choices and the
selected shaft connections fixed for every proposal.

Quick search compares the current assembly with compatible alternatives from
the family catalog, including bearings, bushings, replaceable pin sleeves and
standard assembly hardware where available. It preserves the specified shaft
and bore diameters. Each gear geometry keeps its best matching assembly under
the selected ranking. At equal ratio error and envelope volume, a fitted
component takes precedence over an unspecified interface. The proposal lists
the actual fittings and quantities generated.

**Advanced search…** carries over the signed ratio, size limits, tooth
choices, I/O and compact-search setting. A ratio such as **−1:4**
becomes **0.25** with opposite rotation. With automatic variants, the selected
proposal supplies the initial variant and fittings. Before a proposal exists,
Advanced starts from a matching variant and the model’s compatible options.
Choose one assembly in **Construction** to hold its components fixed during
the search. Revisiting Easy preserves Advanced-only budgets, Z limits and
custom grids. The project changes when you apply a proposal.

In **Quick search**, **Vary dimensions for a smaller envelope** is on by
default. Alongside tooth or roller counts, the search tries smaller modules
and face widths. On a cycloidal drive it samples the roller pitch radius
together with the eccentricity, ring roller size and the output pin circle.
A diameter limit guides these samples. The proposals can change the disc
thickness and the output pin size or count, while respecting the selected
roller construction, shaft diameters, eccentric seat and specified clearances.
Depending on the construction it also samples neighbouring
planet counts, pressure and helix angles, profile shift and centre-distance
increase. It measures the complete generated assembly, including
supports, and lists the smallest XYZ envelope volumes found within the ratio
tolerance and dimensional limits. Each proposal shows its changed dimensions
and an independent preview. **Apply proposal** makes one undoable change.
Clear the checkbox to search tooth or roller counts at the current dimensions
for the chosen construction.

The Search dock guides you through **Desired ratio**, **Parameters to explore**
and **Compare results**. The ratio example and accepted interval update as you
enter the target and relative tolerance. A ratio below 1 describes an output
speed greater than the input speed. For a displayed ratio of **1:3**, enter
approximately **0.333333** with a suitable relative tolerance and choose the
direction separately. Direction follows the selected members and
their displayed axes, rather than an assumed reducer direction.

**Compare results by** selects closest ratio, smallest nominal XYZ envelope,
or highest minimum usable profile contact ratio. Compact/contact ranking first
requires the requested ratio and size limits to pass. Contact comparison uses
the lowest generated `profile_contact_total` across the cylindrical meshes;
it is available for parallel, internal and planetary constructions. Other
constructions report this criterion as unavailable. **Advanced** can require a
minimum usable contact ratio; zero leaves this filter off. Neither contact
ranking nor envelope volume is a strength or continuous-clearance assessment.
The report records exclusion counts for ratio, geometry, normalization, size
and contact constraints, so a search with no matches can be diagnosed.

**More dimensions** includes the current construction's module, width and any
supported pressure angle, helix angle, balanced profile shift or centre-distance
increase. Opening Advanced directly keeps these dimensions locked. Entering from Quick carries over its compact-search choice. **Vary size parameters**
opens this section, enables the module, width or cycloidal layout dimensions
for the selected construction, and selects **Smallest envelope**. You can
adjust their ranges or choose **Keep current** for any field before searching.
Quick and Advanced use the same search and ranking. For each stage the search
indexes the ratios its allowed tooth counts can produce. It skips whole groups
of dimensions when those stages cannot meet the requested ratio or direction.
Planetary and Wolfrom searches also check whether the selected number of
equally spaced planets can mesh at the required tooth phases.
It alternates between compatible tooth sets and dimension samples, so a short
search can reach several parts of a large grid. For compact searches it also
tries coupled dimensions from the construction, using only values on the
selected grids in Advanced. The generator checks each proposed assembly and
its locked parameters. Closing and reopening a desktop search in the same document and
construction retains request drafts, but never makes old results current.

For each available tooth/roller count, planet count, module, width or cycloidal
pitch radius, choose **Keep current** or **Vary**. Set **From**, **To** and **Step**
with ordinary numeric fields. Counts must be whole numbers. The initial cycloidal
ring roller range covers the supported counts from 6 to 60. The search tries
those closest to the target ratio first, within the range you set. Other tooth
counts start in a local ±4 window clipped to the parameter limits. Strain wave
teeth use step 2. Planet count and continuous dimensions start locked.
The finite candidate count updates immediately. Invalid required
inputs show a field message and disable Search until corrected.

For nonuniform lists or compound grids, choose **Custom values (advanced)** for
that parameter and enter comma-separated numbers or inclusive `low:high:step`
grids. Range and Custom values keep separate drafts when you switch between
them; only the selected mode is searched. **Keep current** preserves these
drafts too. No custom list is automatically resampled into a range. Each varying
parameter accepts at most 1,000 distinct values.

**Overall size limits** groups the XYZ limits; the active limits stay visible
in the dock, including while settings are collapsed. **Advanced** contains time
and candidate budgets and the full technical report. Default budgets are 50,000
geometry trials and 30 seconds. The summary counts combinations excluded by
ratio or planet spacing separately from geometry trials. All contribute to coverage. A complete
search accounts for every combination in the selected finite domain. If a budget
or cancellation stops the search early, the summary reports partial coverage.
For no matches, review ratio, ranges and size
limits; for partial coverage, also review the Advanced budgets before another
search. No constraint is relaxed automatically. Generation and surface section
construction are cooperative stop units.

Other dimensions, variants, number of stages, I/O, bearings and hardware stay
fixed. A candidate that would silently normalize a fixed dimension or an
enumerated value is rejected. This is a finite local search, not continuous
optimization or a global optimum claim.

Each retained proposal passes the definitive generator and uses its actual
signed analysis ratio, including reverse connections and all stages. XYZ limits
use the nominal bounding box of the **sampled shared preview/STL surface** in
world axes and millimetres, including all generated supports, housing and
hardware regardless of view filters. This is the export pose rather than a
motion swept envelope. Analytic circles in STEP can extend slightly beyond the
sampled bound. No interference, strength or load rating is inferred.

Proposals show ratio, error, overall XYZ size in mm and human-readable parameter
changes as **Current → Proposed**, with ratio magnitude and rotation direction
shown separately. Speed increases use the **1:x** form on the result card
and in search proposals. Results and Apply stay visible while comparing. Open **Edit
search settings** to return to the form; **Results** returns to the existing
comparison until an edit invalidates it. Search and Cancel remain at the bottom
of the dock.
The default ranking uses ratio error, bounding box volume, then XYZ lengths; at most 100
best proposals from the visited domain are retained. Equivalent parameter sets
are deduplicated; equal ratios with different geometry remain separate. Select
a proposal and press **Apply selected** to change the current
document as one Undo step. Undo/Redo preserve its identity, path, save checkpoint and other
families. Search itself never modifies parameters. Model/request edits, invalid
numeric drafts, replacement and closing invalidate old proposals; Apply also
invalidates interference checks. **Save report…** records the grids,
locked baseline, budgets, coverage and retained proposals.

## Input and output connections

Open **Motion → Drive · input and output**. For a gear pair, choose the
driving member under **Input**. The other member becomes the output.
**Reset arrangement** appears after you change the default connections.

For planetary, cycloidal and strain-wave drives, choose **Fixed member**
first, then **Input**. The third member becomes the output. If you fix the
current input, its former position as driver goes to the previously fixed
member. All six arrangements are available with standard construction.
A printed FDM cycloidal shaft always drives the eccentric. In older two-stage
planetary projects each stage keeps its own selectors.
[Mixed multistage](#mixed-multistage) uses fixed stage roles.

For a differential, enter input B or the prescribed side-speed difference
B−A at the top of **Motion**. The bar below the preview controls input A
or carrier C. The classic differential uses B−A to set both side speeds.

Wolfrom connections are fixed. Expand **Motion details** for individual
member speeds and the sign convention. A worm
drive always uses the worm as input and the wheel as output. Projects saved
with wheel input open with worm input. Output-driven strain-wave operation is
an ideal kinematic relation pending hardware-specific breakaway data. See
[Input and output connections](technical/io-models.md).

## Shaped shaft connections

Open **Assembly → Shaft connections** to select a standard, D-shaped or keyed
connection for each compatible port. The profile uses the existing bore
diameter. A D-shaped bore has a radial flat depth. Both shaped profiles support
diametral allowance and angular clocking. Keyed bores use nominal Ø6, 8, 10 or
12 mm dimensions and include a catalog key when the hub is long enough.

Ports that use a ring or a carrier without a supported shaft bore show the
standard connection. A shaped bore replaces the matching reference shaft where
the model has one. Complete the mating shaft and axial retention in CAD. The
preview, STEP/STL and machining report share the selected profile.

## Printed cycloidal eccentric shaft

Cycloidal models offer **Eccentric shaft construction → FDM · printed shaft + 2 through bolts** in both modes. The printed shaft/cam stack is held by an asymmetric pair of off-axis M3 bolts, with removable bearing retainers, recessed heads, washers and nuts. It uses dedicated NSK 6804 eccentric bearings. Both single and dual disc builds keep the shaft and its metal reinforcement visible without Supports.

The selector preserves the entered shaft diameter and disc thickness. If they are incompatible, use **Apply compatible FDM dimensions** explicitly: input shaft Ø17 mm, bearing seat Ø32.2 mm and disc thickness 16 mm. The seat is linked to the 6804 bearing plus allowance. With eccentric input, choose either pin flange output with a fixed ring or **Ring / housing output with a fixed pin flange**. Housing output adds an annular six-hole load flange and a separate eight-hole stationary frame connection while preserving the two-bolt shaft. Other driving members and general automatic hardware require the standard construction. Example configurations are in [`examples/`](../examples/). Assembly, fit calibration, limitations and primary research sources are in [PRINTED-SHAFT.md](technical/printed-shaft.md). This is an untested physical prototype, without a load rating or a universal motor coupling.

## Bearings and hardware

**Face gear pair:** choose the pinion tooth type, both tooth counts, normal
module and band width. **Band setting beyond reference radius** places the pinion
span and the generated face teeth; inner and outer limits depend on undercut,
pointing and ideal engagement checks. Width is along the pinion shaft, so mapped
face-band ends can curve slightly. Advanced **Face addendum coefficient** controls
the custom stub crest; backing thickness and bores are independent. For double helical, **Joined** gives continuous teeth through the centre.
**Separated** adds a groove and exposes **Central band relief**. Joined trims
a common circular tooth band inside the supported pinion span; its radial width
can be slightly smaller than the pinion axial width. Positive speeds use pinion world +X through (0,offset,2rp) and face
wheel world +Z; the positive ratio follows these perpendicular right-hand axes.
**Signed shaft offset** shifts the pinion along world Y: zero gives intersecting
axes, a nonzero value gives skew axes at the same 90° direction angle. This
regenerates the face teeth and differs from radial band setting along the pinion
shaft. Absolute offset must be below half the reference wheel radius; geometric
checks may be tighter. Complete shafts/supports in CAD. See
[generation and limits](technical/face-gears.md).

**Rack and pinion:** choose **Spur teeth**, **Helical teeth** or **Double helical teeth**.
Set pinion and rack tooth counts, normal module, face width and base below the
roots. The matching rack trace follows the signed pinion helix; double helices
can join or have a central groove. Results show mm per pinion revolution, signed
linear speed and conservative working stroke. Positive +Z pinion rotation moves
the rack toward world +X. Preview stops at the stroke end: reverse input speed
or select Initial pose to return. Complete guide, mounting and end stops in CAD.
Fixed rectangular rack ends include untothed lands for the tooth sweep. Exports
retain the nominal initial pose. See [equations and limits](technical/rack.md).

**Hypoid gear pair:** choose the tooth counts, wheel reference module and width,
master spiral angle and signed shaft offset. The pinion is generated from the
master wheel with the offset included in the conjugacy equation. Shaft directions
are 90°; their shortest distance is the absolute offset. The sign mirrors the
construction and determines the trace hands. This first custom construction allows
up to 6% of the reference cone distance; branch, root-wall, regularity and connected
engagement checks can reject additional combinations. Module and pressure angle
refer to the chosen master, not standard hypoid manufacturing dimensions. Complete
supports and validate the exported pair for your application. See
[method and limits](technical/hypoid.md).

**Bevel gear pair:** two gear blanks on intersecting 90° shafts. **Tooth type**
offers straight, spiral, Zerol-style and **Herringbone**. Herringbone exposes
the spiral angle and pinion heel-band hand. Zerol-style exposes the developed
trace curvature radius and hand, with zero mean spiral angle.
Set pinion/wheel teeth, outer module, face width along the pitch cone and both
bores. Motion → Drive connections swaps the input and output without swapping
the physical bore assignments. Positive speeds use pinion world +X and wheel
world +Z. The result cards show both pitch-cone angles. Shafts, supports and
retention are completed in CAD. These custom spherical-involute blanks are not
a standard cutter design; see [equations and limits](technical/bevel-pair.md).

The verified local NSK catalog provides nominal open deep groove ball bearing dimensions and official source links. It does not automatically substitute sealed variants, other clearances or manufacturers. Linked dimensions are highlighted and locked in the interface.

**Existing parallel-shaft trains** with two or three stages retain their
original construction and identifiers. See [parallel trains](technical/parallel.md)
for clearance and catalog limitations.
Each stage has its own tooth counts, normal module, face width and helix angle
when applicable. The mating wheel automatically has the opposite helix hand.
Double helices offer **Joined** teeth or **Separated** halves with a positive
central groove per stage; the groove is part of that stage’s total face width.
In Assembly,
**Centre-line turn · stage 2** sets the signed turn from the first to the second
centre line; stage 3 has its own relative turn. Shaft axes remain parallel.
Zero is straight, +90° folds left and −90° right viewed from above (+Z).
Each intermediate wheel, connecting hub and following pinion share a shaft.
The generator rejects nonmating swept-envelope overlap. These constructions use
manual shaft dimensions; automatic bearings/hardware and the working-backlash
solver remain single-stage features. See the [equations and limits](technical/parallel.md)
and the folded [two-stage](../examples/parallel-two-stage-folded.config.json) and
[three-stage](../examples/parallel-three-stage-folded.config.json) examples.

Automatic bearing and hardware options cover supported single spur/helical/double helical gears, planetary and cycloidal assemblies, plus fixed-axis shaft supports: **both shafts for single-stage parallel reducers**, and **the pinion shaft only for internal reducers**. The internal ring output still needs a dedicated annular bearing/support. The new supports share their real seats, shafts, applicable grooves, keys and spacers across preview, CAD, STL and BOM. Forward/reverse connections preserve the physical shaft ownership of rotating hardware.

Bearing-in-bore and common flange screws are disabled with reasons for parallel/internal pairs; their independent bearing blocks do not form a common frame. Generic automation is explicitly disabled for crossed-axis worm and deforming strain-wave constructions and the dedicated printed eccentric construction. Catalog omissions, such as keys or external retainers unavailable at a selected shaft diameter, are explained beside the controls and in BOM requirements. Existing supported assemblies retain their flange fastener options.

Grooves, keyways and through holes are represented in the shared geometry. Commercial hardware is simplified: threads, drive recesses and bearing raceways are not fully modelled. Codes are assigned only when selected from the catalog; unresolved envelopes remain **TO BE DEFINED**. Custom spacers are **MANUFACTURE** items.

## Desktop updates

The header shows **Update to [version]** when a newer downloadable release is
available. Open **Release notes and updates…** from the project menu for a
manual check, its result and the automatic-check preference. **Update now**
downloads and verifies the package before handing it to the supported native
installer. Closing uses **Save / Discard / Cancel**. The exact action depends on
the installation format; see [updates and release notes](updates.md).

## Save, load and export

On desktop, click the house between **RatioLab** and **File** to see all open
projects. The active project appears first with a larger thumbnail. Folder
names distinguish files with the same name; numbers distinguish untitled
projects. A dot marks unsaved edits. Select a row to resume editing that
project, or press **Esc** to return to the current one. Each project keeps
its own drafts, undo history, selected stage, camera and motion phase.

**New project**, **Open project…** and **Recent projects…** leave your other
projects open. Selecting a file that is already open returns to its in-memory
edits without reloading it. Missing or invalid files leave your work intact.
Home lists recent files separately and omits those already open.
**Save** and **Save As…** apply only to the active project. New desktop
projects default to `.rtlb`. Each file is a ZIP archive with a versioned
`manifest.json` (`ratiolab-project/1`), `project.json` and a model thumbnail
(`preview.png`) for Home. The preview is optional when opening a project.
The project includes stage order, angles, parameters, quality settings and
component sheets. Undo history and recovery drafts stay separate.

**Open…** also accepts existing `solidcraft-riduttori/1` and
`ratiolab-stage-chain/1` JSON files. **Save** keeps their original format.
Use **Save As…** with an `.rtlb` name to convert one, or type `.json` to
exchange a configuration with other software. If you omit the extension,
RatioLab adds `.rtlb`. You cannot overwrite another open project's file.

Use **×** on a Home row to close that project, or **File → Close project**
to close the active one. Closing the last project exits RatioLab. Closing the
window or restarting for an update checks all projects with unsaved edits.
Choose **Save**, **Discard** or **Cancel** for each. Cancelling leaves all
projects open, retains earlier saves and cancels pending discards.

**Undo / Redo** restore parameters, family, variant and assembly options. Consecutive edits to one field are grouped for 0.7 seconds; switching fields, saving or traversing history starts a new group. Reset defaults is undoable. Animation and view controls do not add history. Numeric text keeps its full float precision through focus changes; incomplete text remains an unsaved edit and cannot be saved as a normal configuration.

Each project has its own recovery record for unsaved edits, including incomplete
numeric text, under `projects/recovery/` in the per-user application data
directory. On the next launch, choose **Restore**, **Discard recovery** or
**Keep for later** for each record. Each restored draft opens separately;
if its file is already open, the draft becomes an untitled copy. Corrupt records
are reported and kept until explicitly discarded. Saving or deliberately
discarding clears that project's recovery; forced termination leaves it
available. Recovery contains the current draft and clean checkpoint, while
the in-memory undo history is limited to 200 changes. The project line reports
filesystem failures affecting recovery. Recent paths are shared in
`projects/recent-projects.json`.

Default keyboard shortcuts: Ctrl+N (New), Ctrl+O (Open), Ctrl+S (Save),
Ctrl+Shift+S (Save As), Ctrl+Z (Undo), Ctrl+Shift+Z or Ctrl+Y (Redo), Ctrl+W
(Close project), and Ctrl+E (Export). Desktop assignments can be changed in
[Settings → Controls](keyboard-shortcuts.md); the browser retains its existing
bindings. File actions and close wait for an active export or CAD operation.

**Export…** starts with **Complete assembly**. Choose **Selected components**
explicitly for a subset. The count and expandable component list identify source
indices and names, including duplicate names. An empty or invalidated selection
cannot export; select current components in Tools → Components. Selection alone,
hiding components, isolation, explosion, section and animation do not change the
export scope or nominal geometry.

Choose the format, review its description and destination, then press **Export**.
The export interpolation request is independent of preview detail; procedural
surfaces use it while existing profiles and explicit meshes keep their sampling.
**Surface detail…** edits these project settings. Project Save/Save As always
retains the complete editable model. A selected package's configuration and
calculations describe the source model, with explicit subset metadata; they do
not become a new editable subset mechanism.

The destination folder is remembered. Available formats are:

- **STL for 3D printing:** a binary assembly STL and a `.stl-parts/` folder with one STL per component.
- **STEP for CAD:** a `.step-export/` folder with `assembly.step`, one STEP per component in `step-parts/`, and approximation details in `step-info.json`. All catalog families and their variants are supported without a SolidCraft installation.
- **SVG / DXF profiles:** a `.profiles-export/` folder with closed outer contours and holes, in local section coordinates. `profiles.json` records axial positions, rotations and world placement. Helical and deformed parts are explicitly labelled **sections only**, rather than complete extrusion profiles or manufacturing developments.
- **Complete package:** one `.package/` folder containing standalone assembly/component STEP, SVG/DXF profiles, STL files, parameter JSON, CAD script and required assets, preview PNG, BOM and calculation reports. `manifest.json` lists checksums for every exported file.
- **BOM and calculations:** TXT, CSV and JSON component lists plus `.calculations.txt` and `.calculations.json` reports.

For assembly references, select **Engrave phase markers** in **STEP for CAD**
and choose **Dimples**, **Lines** or **Dimples and lines**. Each export dialog
starts at **None**. The selected marks become shallow, flat-bottomed recesses
on eligible end faces. The assembly and individual STEP files show the same
marks in the nominal assembly pose. Use that pose as your reference when
orienting the physical parts. On a wheel with both marks, the dot distinguishes
the two orientations 180° apart that share the same line.

After an export succeeds, a persistent confirmation shows its output name and
destination. **Open folder** opens that export's destination, even if you later
choose a different folder for future exports. **Dismiss** closes the confirmation.
Failures and cancellations appear there too; a previous successful result is
labelled **Last export**. The same feedback applies to selected-component exports.

STL coordinates are in **millimetres**; select mm in the importer because STL has no unit field. Complete assembly includes all parts, including hidden supports, housing and nominal commercial components. Selected components includes only the listed source positions; hidden selected parts are included. Individual parts retain assembly coordinates and can be arranged on the slicer bed. STL export does not require SolidCraft.

STEP declares millimetres and retains distinct named bodies in their nominal assembly positions. Proven circular constructions with constant radius and axis become true cylindrical surfaces, including invariant bores in twisted parts. Tooth contours retain their sampled segments; helical, grooved and deformed surfaces keep their shared planar geometry where a whole cylindrical wall cannot represent them. `step-info.json` reports the measured radial difference from the sampled wall triangles, sampled and theoretical CAD volumes, and their difference. This is a limited circular-surface improvement, not an analytical reconstruction of tooth flanks or freeform geometry. CAD reader mass properties can introduce their own numerical approximation.

SVG uses physical `mm` dimensions and a one-to-one coordinate scale. DXF declares `$INSUNITS=4` (mm), with closed `OUTER` and `HOLES` polylines. Both retain the sampled section contours. Their XY coordinates are local to each section; apply the occurrence transform in `profiles.json` when positioning them in an assembly. A section through a deformed flexspline is not its undeformed manufacturing shape.

STEP, profile and complete-package folders are published only after every file succeeds. Existing exports are preserved; failed operations clean their temporary output. The complete package waits for a finished PNG before publication. Its preview shows the chosen export scope in nominal coordinates with the current camera, including hidden exported components; the displayed view and selection are restored even if capture fails. STL assembly/component exports also preserve existing results and remove newly created files if publication fails. An interrupted process can leave a hidden staging directory or reservation file; these do not represent a completed export.

### Bill of materials

Open **Tools → Bill of materials → Current model** to check which additional
parts the construction calls for. The table distinguishes parts to buy or
make, parts still to select and interfaces to complete in CAD. Look here for
quantities, nominal sizes and catalog references for bearings, bushings or
fasteners where specified. A CAD interface can identify a location and diameter
while leaving the quantity open. Use **Full report** for the complete component
inventory, machining and remaining requirements.

The window has its own 3D view and selection. Select a row to highlight its
parts, or click a part to find its row. **Highlight** makes surrounding parts
nearly transparent; **Isolate** hides them. For a group, choose **Single part**
to step through the individual pieces or **All parts** to see them together.
Each check mark covers a whole lot. Marks stay with the open document while the
list matches and are omitted from project files and Undo history.

In the [20/60 project](../examples/tools-01-base.config.json), select the
support for the wheel’s 8 mm shaft. **Configure support** opens the selector
under **Assembly** when a compatible choice is available. Choosing a catalog
support can set both shafts to the same diameter. The **Cycloidal example**
has its own list, preview and check marks, separate from your model.

In **Full report**, use **Previous** and **Next** to step through search
matches, or **Copy all** to copy the report. **Save TXT** in the BOM window
writes the bill of materials. Standalone BOM and calculation exports describe
the complete source model. Selected geometry exports include a selective BOM
and the original model’s calculations.

### Calculation report and model notes

On desktop, **Tools → Calculation report** opens **Summary**. Check the signed
ratio, centre distance, working backlash and usable contact ratio where available.
**Motion and torque** shows the operating assumptions and calculated speeds.
**Toothing** gives profile and inspection dimensions. For the equations behind
the results, see [nominal calculations](technical/calculations.md).

**Tools → Model notes** opens **Assumptions and limits** in the same reader.
Review geometry warnings, mounting requirements and the limits of the
calculation. Links to the relevant checks and bill of materials depend on
the design. Press **Ctrl+F** to search across chapters, including collapsed
topics and the original text. **Enter** and **Shift+Enter** move between matches.

The reader’s first four chapters follow the interface language. **Full text**
shows the original calculation report in English. From any chapter, **Copy all**
and **Save TXT** give you that entire English report, including the assumptions
and limitations, even when you opened the reader through **Model notes**.

## Create in Autodesk Fusion

Under **CAD integrations**, install and run **RatioLabBridge** in Fusion, then use
**Connect / check Fusion** and **Create in Fusion**. Each send adds a new component
containing STEP solids, child components, RatioLab parameters and BOM metadata.
See the [Fusion setup and transfer guide](fusion360.md) for installation, supported
designs, import checks and the distinction between STEP solids and native Fusion
parametric features.

## Create in SolidCraft

Under **CAD integrations**, **Connect SolidCraft** connects to the authenticated local control service on port 7878 or launches the configured AppImage. **Create in SolidCraft** adds a new unique group to the active CAD document. Finish any active sketch before insertion. Save the document as `.solidcraft` or export it from CAD.

Each send creates a separate group; changing the generator does not update existing CAD bodies. Regenerate and remove the old group when replacing a design. Straight parts use native sketches and extrusions where possible. Twisted and other shared surfaces use faceted STEP BRep solids with explicit hole walls. CAD uses the same sampled coordinates as the preview rather than an interpolated smooth loft.

**Create parametric model** in the SolidCraft setup panel adds an editable set of dimensions. Open **Change Parameters** in SolidCraft and edit the starred inputs, such as `SpurModule1`, `HelicalModule1`, or `CycloidalDiscThickness1`. Numbering continues from parameters already in that CAD document.

- Native equations rebuild supported tangent-join external cylindrical gears and their round shafts and hubs directly in SolidCraft. Their assembly placements are set on import. After changing a gear, check the mesh with its mating part.
- The native ZA worm pair uses Coil and the RatioLab axial profile for the worm. The wheel lofts one nominal tooth sector and joins its copies in a circular pattern. Worm length rebuilds in SolidCraft. For the other dimensions, edit the starred parameters and use **Regenerate parametric model** in RatioLab to update both bodies. Import a new native ZA pair when changing hand or starts, or when adding or removing an optional bore or journal.
- Linked models use RatioLab's original generator. Edit the dimensions in SolidCraft, select the linked model if the document contains several, then use **Regenerate parametric model** in RatioLab's SolidCraft setup panel. RatioLab validates the dimensions, recalculates the entire model including member placements, and updates its CAD geometry. The link and its source dimensions are saved in the SolidCraft document. Keep the managed asset in RatioLab's `solidcraft-parametric` data folder for future updates.

Dense linked solids may use fewer axial sections to fit the SolidCraft B-rep reader. For explicit sections, the link records the maximum measured displacement at omitted sample points. Retained transverse profiles come directly from the RatioLab generator. For procedural sweeps, the link records any adjusted sweep interpolation tolerance. Very dense configurations can still exceed the SolidCraft reader's capacity. Check downstream references after edits that change a model's topology.

A checkpoint spans modelling batches and STEP imports. Failed commands or imports request restoration of the prior document and history. Imports with warnings are rejected. If a connection is interrupted, check SolidCraft before retrying: a received operation may still be running.

Compatible command scripts can also be replayed with:

```bash
solidcraft-cli run model.script.json --out part.step
```

For a complete package, run this command from **inside the package directory**. Its STEP references are relative to that directory, so the whole package can be moved together. The CAD script retains the existing native-sketch/faceted-surface path; the standalone `assembly.step` uses the circular-surface improvements described above.

## Theoretical gear metrology

On desktop, open **Tools → Gear metrology…** or select one compatible gear
in **Components** and choose **Gear metrology…**. The tool starts with that
selection and highlights the member being measured. Check the named source
component before recording a result. Compatible Wolfrom members also support
this cylindrical-profile query.

Choose **Gauge balls** or **Rollers**, enter the diameter in mm and click
**Calculate**. Read the theoretical dimension over gauges on external teeth
or between gauges on internal teeth. Check tooth-count parity, contact radius
and radial margins to the ends of the usable involute. The contact diagram
is schematic. **Theoretical Ø** restores the calculated reference diameter,
which follows the profile when it changes. A manually entered diameter stays
fixed. Check that the actual gauge is available and can reach the teeth.

This tool supports external/internal spur teeth. Balls make point contacts;
axial rollers make line contacts with the same ideal transverse dimension.
Helical and double-helical measurements explicitly report unsupported.
Unavailable solutions explain root/blend or beyond-tip contacts, inability to
seat, or conservative gauge/jaw-clearance limits. Conservative root/tip-circle
checks may exclude usable gauges. Axial instrument access, finite roller length,
tolerances and elastic contact are not calculated.

For external spur gears choose **Wildhaber** and select the number of teeth
to span. Check that the result shows the chosen count. If a background operation
interrupted the calculation, click **Calculate** when it becomes available.
The report lists the recommended count, usable counts and their contact radii. Internal and helical
flat-jaw spans remain unsupported; a missing usable span is not replaced by a
guessed value. Desktop gauge diameter and method drafts survive closing and
reopening against the same document geometry.

For the [20/60 pinion](../examples/tools-01-base.config.json), check **W3 = 15.250402 mm**
and **W4 = 21.154665 mm**. Switch to **Rollers** and enter `3.4` mm for a
dimension over rollers of **44.413967 mm**. These are theoretical values.
Supply inspection limits from the drawing.

**Add to sheet…** opens an editable draft for the selected component. Review
the extra inspection row and choose **Apply to project** to update the sheet.
**Export PDFs** also applies the sheet to the project before writing the files.
The automatic rows stay in place. **Cancel** discards the draft. After a
geometry change, review and transfer the dimensions again. Applying the new
sheet archives the previous revision with its transferred dimensions. Save
the project to retain the sheets. The [desktop PDF export](component-sheets.md#exported-files)
creates `production.pdf`, `inspection.pdf` and `sheet-data.json` in one folder.

**TXT + JSON** saves the query and its source component, revision, parameters
and actual involute geometry in a new folder under the export destination.
If a gauge cannot seat, you can save the diagnosis but cannot transfer a
reading. Queries alone do not change project parameters or Undo history.
Editing parameters, including incomplete input, clears the old result; calculate
again after the model updates. Standard calculation reports and analysis exports
also include the default theoretical gauge measurement, nominal/generated tooth
thickness, and every geometrically usable external-spur Wildhaber tooth span.
These results quantify geometry and provide no safe thin-tip limit or strength
rating. See the [equations and supported domains](technical/calculations.md).

## Accuracy and limitations

Use Settings > Model precision (also available as Export > Surface detail) on
desktop, or View > Surface detail in the browser,
to choose independent preview and export interpolation thresholds in mm. Presets
are editable; blank fields retain part defaults. These settings affect procedural
swept surfaces, while transverse profiles and explicit mesh/station constructions
retain their sampling. They do not specify total tooth or manufacturing accuracy.
Export-only edits retain the displayed mesh; export detail is generated on demand.
The desktop comparison calculates model-specific sweep and complete-model error
bounds for each preset and the current entries, in mm and µm. Requested thresholds
remain separate from verified total bounds; unsupported totals say **Not bounded**.
The project, undo/redo and recovery preserve the settings. See the
[precision editor and scope](preferences.md#model-precision-and-geometric-deviation) and
[representation details](technical/geometry-representations.md).

These are dimensional design models, not certified production designs. Materials, manufacturing tolerances, lubrication, seals, fastening details, strength, bearing life and load capacity must be defined and verified. Reports provide nominal geometry, contact ratios, kinematic relations and static force estimates using assumed operating data; no ISO/AGMA strength verification is performed.

External cylindrical gears use a rounded normal rack envelope at the root, with trimming against the usable involute where undercut occurs. The tool's normal circular corner becomes an ellipse in transverse helical sections. Internal gears use a circular blend tangent to the involute and dedendum circle; a pinion-cutter envelope and cutter interference checks remain unimplemented. Involutes and root curves use adaptive midpoint/quarter checks at a nominal 0.015 mm chord threshold. Shared circular profiles use a maximum radial sampling deviation of 0.002 mm where specified. These sample thresholds do not certify global analytical profile error. Tool parameters, method, domain and usable involute limits are recorded in the calculation and CAD/profile metadata. The reports retain nominal contact ratios and additionally report usable primary-involute contact after root trimming/blending and any enabled topping or semitopping. Worm wheels use the matching screw helicoid envelope, including the swept generating-tip root transition. Strain-wave rings use the full swept outline of a thickened matching flexible tooth under the prescribed ellipse pitch-arc/normal map; the same material map drives animation and interference checks. Numerical ring enclosure relief is recorded separately from reference tooth backlash. These constructions and the spherical involute bevel flanks are documented with their supported domains and numerical limits in the [worm](technical/worm.md), [strain-wave](technical/strain-wave.md) and [differential](technical/differential.md) references. Tubes and freeform surfaces use their documented sampling. Complex bodies have a 250,000 face limit.

Strain-wave deformation is prescribed, without an elastic or loaded-contact solution. Reference tooth-thickness allowance does not establish loaded rotational lost motion. Nominal interface contact is not proof of torque transmission. Tests on presets do not certify all parameter combinations.


## Solve working backlash

For a **standalone parallel external pair**, open **Tools → Solve working backlash…** and
enter the desired **working transverse tangential backlash** in mm. This is the
circumferential clearance at the working pitch circles; it differs from the
configured reference tooth allowance and from normal or radial backlash. Spur,
helical and double-helical pair variants are supported. Internal, planetary and
individual-gear centre adjustment is unavailable.

On desktop, try `0.50` mm with the [20/60 project](../examples/tools-01-base.config.json).
Choose **Calculate and compare**. The proposed centre distance changes from
**80 mm** to **80.466750 mm** with the same tooth profiles. Compare the
**Current** and **Proposed** columns for working backlash, centre distance and
usable contact ratio. Check **Full report** for the sampled coverage, findings
and resource limits.

The tool solves the exact centre-distance relation, generates a candidate,
checks its usable involute contact ratio and runs a discrete interference
check in the background. Expand **Discrete interference settings** to choose
a finer angular step, more poses or more time. The default 30° step gives
37 poses for this example. Even a complete set of samples can miss collisions
between poses and cannot establish strength. Same-member boundary contacts
remain unresolved interfaces and appear separately from suspect intersections.

Expand **3D preview** to inspect the proposal independently. The project's parameters,
main view, inspection pose, motion and Undo history remain unchanged during a
query. **Cancel / clear** requests a stop and clears the proposal.
Unreachable targets or rejected geometry explain the reason; partial or suspect
interference results cannot be applied.

After reviewing a ready proposal, choose **Apply to model**.
It changes only the centre-distance parameter as one Undo step. Undo restores
the previous parameters; Redo reapplies them. Parameter edits (including
incomplete input), Undo/Redo, document replacement and closing the tool clear
old proposals. The ordinary calculation report reflects the applied model.
**Export TXT + JSON** saves the separate query, its source revision and parameters,
requested/proposed values, full discrete check and proposed/applied context in a
new folder under the export destination.


## Tooth tips: topping and semitopping

For cylindrical gears and reducers, and rack and pinion, expand the member's
**tooth tips** group in Dimensions. Each gear/rim and stage has its own controls;
identical planets share the corresponding rim settings.

- **Topping removal** is radial material removed from the existing tooth head.
- **Semitopping height** is measured from the finished head after topping.
- **Semitopping angle** is the virtual ramp pressure angle in the normal rack
  plane; when enabled it must be larger than the working pressure angle.

Both amounts default to zero and can be combined. Changes affect the actual
preview/export geometry and are saved in projects and history. Excessive
removal, a vanished top land or insufficient effective contact is rejected.
In the browser, expand **All model parameters** to reach the per-member groups.
See the [step-by-step guide, examples and report interpretation](tooth-tips.md)
and [construction equations and supported domains](technical/variants.md#cylindrical-topping-and-semitopping).


## Empty numeric fields on desktop

Confirm an empty model field with Enter or by moving focus elsewhere. The app
uses zero if the current construction accepts it. Otherwise it searches upward
from the declared lower bound, checking the actual geometry. Discrete counts
are scanned in order; continuous fields refine the first feasible boundary to
one millionth of the input unit, rather than stopping at the input step. Other entered values
and their decimal sources are preserved. For example, the minimum module depends
on the existing bore; an enabled semitopping ramp must also respect the working
pressure angle. The current accepted off-grid value is included as an upper
bound. A search limit or an incompatible remaining draft keeps export blocked
and the last accepted preview visible; it never substitutes an unverified value.
Typing a replacement number cancels an obsolete search.

Desktop orientation commands, the navigation cube, tooth focus, reset cam and
return to the model animate for about 0.35 seconds. Manual camera gestures
interrupt the transition and retain control of the displayed view.
