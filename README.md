# RatioLab

RatioLab is a free, open-source app for parametric gear and reducer design.
Change a tooth count, watch the transmission turn in 3D and export the parts for CAD or 3D printing.

**[Open in your browser](https://ratiolab.dev/app/)** · [Install the desktop app](#download-and-install) · [Try the 20/60 example](#your-first-gear-pair) · [User guide](docs/user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/screenshots/ratiolab-banner.png">
  <img src="assets/screenshots/ratiolab-banner.gif" alt="RatioLab’s 4:1 planetary gearbox: 20 rpm input, 5 rpm output. The animation shows motion controls below the results.">
</picture>

[Watch the planetary gears turn (GIF)](assets/screenshots/ratiolab-banner.gif?raw=true)

English · [Italiano](README.it.md) · [Español](docs/readme/es.md) · [Français](docs/readme/fr.md) · [Deutsch](docs/readme/de.md) · [Português (Portugal)](docs/readme/pt.md) · [Русский](docs/readme/ru.md) · [简体中文](docs/readme/zh-CN.md) · [தமிழ்](docs/readme/ta.md)

Choose one of nine languages under **Language**. Desktop and browser each remember your choice separately from your projects.

This page describes the current source, including the new desktop tools. The hosted web app may differ. See [what’s changed](CHANGELOG.md).
Desktop **0.2.6** saves projects as JSON. In builds from the current source, new desktop projects default to `.rtlb`.

## Your first gear pair

How fast does a 60-tooth wheel turn when a 20-tooth pinion drives it?

1. Download the [20/60 project](examples/tools-01-base.config.json). On GitHub, choose **Download raw file**.
   In RatioLab, choose **File → Open project…** and select the saved `.json` file.
   To start from scratch, choose **Parallel shaft reducer** and **Spur** in the catalog, then **Use model**.
2. Under **Dimensions**, check the external spur pair: 20 pinion teeth, 60 wheel teeth and module **2 mm**.
   In **Advanced tooth geometry**, leave the centre distance increase at **0 mm**.
   For **1,500 rpm** at the pinion, type `1500` in the input speed field and press Enter.
3. Press **Play**, then pause and drag the phase slider to follow the teeth through the mesh.
   [View the full workspace screenshot](assets/screenshots/workspace.png).

The wheel makes one turn for every three turns of the pinion: a **3:1 reduction**.
The signed input/output ratio is **−3:1** because the gears turn in opposite directions.
Expect **−500 rpm** at the wheel and **80 mm** between the shafts: `2 × (20 + 60) / 2`.

Try **750 rpm**. The wheel now turns at **−250 rpm**. The ratio and centre distance stay the same.
Compare with **Undo** and **Redo**, then choose **File → Save As…** to keep a copy.
To [exchange editable projects with the browser](docs/web-app.md#use-the-workspace), end the filename with `.json`.

## Choose a transmission

See the [table of 15 mechanism families](docs/user-guide.md#active-catalog) or click the model thumbnail in RatioLab to open the illustrated catalog.

| Design task | Start with |
|---|---|
| Design one gear | Spur, helical or [double helical](docs/technical/variants.md#double-helical-joined-and-separated), with joined or separated helices. |
| Connect parallel shafts | A [parallel shaft reducer](docs/technical/parallel.md) or an [internal gear pair](docs/technical/fixed-internal-root.md). |
| Keep input and output on the same axis | A [planetary gearbox](docs/technical/variants.md#planetary-paired-internal-contact), [Wolfrom / 3K](docs/technical/wolfrom.md), [cycloidal](docs/tutorials/cycloidal-drive-generator.md) or [strain wave](docs/technical/strain-wave.md) reducer. |
| Connect intersecting or skew shafts | A [bevel](docs/technical/bevel-pair.md), [hypoid](docs/technical/hypoid.md) or [face gear](docs/technical/face-gears.md) pair, or a [worm and wheel](docs/technical/worm.md). |
| Split motion or drive a linear slide | A [bevel differential](docs/technical/differential.md) or a [rack and pinion](docs/technical/rack.md) with finite travel. |

**Have a target ratio?** For a supported single stage, open [Find combinations…](docs/user-guide.md#find-geometric-combinations)
below the model selector. Quick search compares designs within your size limits. Advanced search lets you set
ranges and steps. Check whether the search finished before applying a proposal.

**Need another stage?** Choose **Add stage** in the catalog. Use [Manage stages](docs/user-guide.md#combine-stages)
to arrange up to four compatible stages. Switch between individual stage results and assembly totals.

## Inspect the design on desktop

Use **Display options** for sections and exploded views. Open **Tools** for checks specific to your model.

| Tool | What to look for |
|---|---|
| [Components / measure…](docs/user-guide.md#components-and-surface-measurements) | Isolate a part, measure between surfaces or check the 80 mm between bore centres. Prepare an [inspection sheet](docs/component-sheets.md) for one part. |
| [Check interference…](docs/user-guide.md#check-interference) | Inspect a pair of parts at the sampled position where they come closest. |
| [Gear metrology…](docs/user-guide.md#theoretical-gear-metrology) | Calculate a span across several teeth or a dimension over rollers. Review the theoretical contact margins, then check axial access for the instrument on the actual part. |
| [Solve working backlash…](docs/user-guide.md#solve-working-backlash) | Before applying a change, compare centre distance and usable contact ratio in the **Current** and **Proposed** columns. |
| [Bill of materials](docs/user-guide.md#bill-of-materials) | Check quantities and sizes for specified bearings and fasteners, and see which interfaces still need work in CAD. |
| [Calculation report](docs/user-guide.md#calculation-report-and-model-notes) | Check speeds, torque and tooth dimensions against the [equations](docs/technical/calculations.md). |
| [Model notes](docs/user-guide.md#calculation-report-and-model-notes) | Review the assumptions, geometry warnings and assembly requirements for this design. |

The report reader shows chapters in your language. **Full text**, **Copy all** and **Save TXT**
give you the complete original calculation report in English.

**Before making parts:** RatioLab models nominal geometry and ideal motion. Surface measurements use
sampled geometry. Collisions can occur between samples. Display precision does not set manufacturing tolerances.
[Review the limits](docs/user-guide.md#accuracy-and-limitations) and verify fits, retention, strength and service life.

## Export and connect to CAD

[Export](docs/user-guide.md#save-load-and-export) the assembly or selected parts as **STEP** solids, **STL** meshes
or **SVG/DXF** profiles without a CAD app. A complete package includes the project, component lists and calculations.

On desktop, work offline or send models to [SolidCraft](docs/user-guide.md#create-in-solidcraft) or
[Autodesk Fusion](docs/fusion360.md). The bundled Fusion add-in receives STEP solids and parameters.
Finish constraining the assembly in CAD. The included [local MCP server](docs/mcp.md) lets an agent edit
projects and export files without opening the app.

The [browser app](docs/web-app.md) calculates locally using WebAssembly, Web Workers and WebGL.
Keep downloaded JSON files: clearing site data can erase drafts. Native CAD connections and updates
are desktop features. The MCP server runs separately from the browser.

## Download and install

**Desktop release 0.2.6** bundles Python, GTK, all required libraries, nine languages and fonts for Chinese and Tamil.

| Your computer | Download | What to do |
|---|---|---|
| Windows 11, 64-bit Intel/AMD | [Windows Setup](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | Open the installer, then launch RatioLab from Start. |
| macOS 15+, Apple Silicon (M1 or newer) | [Apple Silicon DMG](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | Open the DMG and drag RatioLab to Applications. |
| macOS 15+, Intel | [Intel DMG](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | Open the DMG and drag RatioLab to Applications. |
| Ubuntu 24.04+ / compatible Linux, x86-64 | [Debian/Ubuntu package](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [Other Linux installer](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | Open the `.deb` with your software installer. For the `.run`, follow the installation guide. |

Linux requires glibc 2.39 or newer. A compatible graphics driver is required on all systems.
Windows Setup is unsigned; macOS uses ad-hoc signing without Apple notarization.
Your system may show an unrecognized-publisher warning or block launch.

[Installation guide, requirements and removal](docs/installation.md) · [All release files and checksums](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [Changelog](CHANGELOG.md)

## Documentation

- **Worked projects:** [Planetary gearbox](docs/tutorials/planetary-gear-generator.md) · [Cycloidal reducer](docs/tutorials/cycloidal-drive-generator.md) · [More examples](examples/) · [Illustrated Tools exercises for desktop 0.2.2](docs/tutorials/tools.md)
- **Workspace:** [Documentation index](docs/README.md) · [Settings and themes](docs/preferences.md) · [Keyboard and mouse](docs/keyboard-shortcuts.md)
- **Technical references:** [Input and output connections](docs/technical/io-models.md) · [Tooth tips](docs/tooth-tips.md) · [Rust engine and numerical precision](docs/technical/rust-kernel.md)

## Community

Visit the [website](https://ratiolab.dev) or share a design on [Discord](https://discord.gg/G8NVHNg6J).
When [reporting a problem](https://github.com/NoOneExceptEnderk/RatioLab/issues), include your version, operating system,
steps and a sample project if possible. For unclear translations, include the language and a screenshot.

[Contribute examples, documentation, translations or code](CONTRIBUTING.md) · [Build from source](docs/development.md) · [Source](src/) · [Tests](tests/) · [Docs](docs/)

[![Support RatioLab on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## License

Copyright © 2026 **NoOneExceptEnderk**. Licensed under [GNU GPL version 3 only](LICENSE) (`GPL-3.0-only`).
See [COPYRIGHT](COPYRIGHT) for attribution and notices. Third-party components retain their own licenses.
