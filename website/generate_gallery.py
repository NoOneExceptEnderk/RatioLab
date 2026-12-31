# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Generate the home gallery from the local RatioLab kernel and examples."""
from dataclasses import replace
from hashlib import sha256
import json
from math import atan2, cos, sin
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODELS = HERE / "assets"
sys.path[:0] = [str(ROOT / d) for d in ("src", "webapp", "website")]

from component_geometry import preview_explosion_layout
from engine_bridge import Engine
from generate_showcase import SCENES, encode_scene, motion_descriptor
from gallery import GALLERY
from geometry import generate
from motion import build_plan


EXAMPLES = {
    "planetary": ("planetary-hardware", {"variant": "spur"}),
    "cycloidal": ("cycloidal-hardware", {"variant": "single", "ring_roller_bearing": "692"}),
    "parallel": ("parallel-helical-shafts", {"width": 17.4}),
    "worm": ("worm", {"worm_bushing": "GSM-1214-06"}),
    "harmonic": ("harmonic", {}),
}

# Open the planetary gearbox to reveal the train. Keep the full cycloidal
# assembly: the flange and its hardware move with the six output pins.
OMIT = {
    "planetary": {
        "Cover_input", "Cover_output", "Housing_tubular", "S1_Retainer_ring_upper",
        "S1_Flange_output", "Bearing_output_envelope", "S1_Shaft_output",
        "S1_Shaft_output_Key", "Retainer_output_Shim", "Retainer_output_Seeger",
        *(f"S1_TieRod_ring_{i}" for i in range(1, 5)),
        *(f"Mounting_{i}_{part}" for i in range(1, 5)
          for part in ("Spacer_tierod", "Washer_upper", "Washer_lower", "Screw", "Nut")),
    },
}


def indexed_buffers(mesh, buffers, raw):
    """Share only byte-identical vertices, including normals and wave coordinates."""
    fields = ["positions", "normals"]
    if "material" in mesh:
        fields.append("material")
    columns = [np.frombuffer(buffers[mesh[k]], "<f4").reshape(-1, 3) for k in fields]
    rows = np.hstack(columns)
    _, first, indices = np.unique(rows.view(f"V{rows.strides[0]}").ravel(),
                                  return_index=True, return_inverse=True)
    views = {}
    for name, data in zip(fields, columns, strict=True):
        key = "materials" if name == "material" else name
        views[key] = dict(byteOffset=len(raw), length=3 * len(first), componentType="float32")
        raw.extend(data[first].tobytes())
    views["indices"] = dict(byteOffset=len(raw), length=indices.size, componentType="uint32")
    raw.extend(indices.astype("<u4").tobytes())
    return views


def components(design, plan, raw):
    family = design.family
    if not plan.supported or plan.warps:
        raise ValueError(f"{family}: unsupported motion")
    app = Engine()
    preview = app.pack_design(design, plan)
    omit = OMIT.get(family, set())
    if omit - {p.name for p in design.parts}:
        raise ValueError(f"{family}: assembly changed, check the open view")
    rows = [p for p in preview["parts"] if p["name"] not in omit]
    bounds = preview["bounds_mm"]
    if omit:
        # Repack the stack with RatioLab's own spacing algorithm. Retain the
        # original indices for mesh buffers, BOM and the complete motion plan.
        shown = replace(design, parts=[design.parts[p["index"]] for p in rows])
        boxes = [(p["bounds_mm"]["minimum"], p["bounds_mm"]["maximum"]) for p in rows]
        offsets, _, _ = preview_explosion_layout(shown, boxes)
        bounds = dict(minimum=np.min([lo for lo, _ in boxes], axis=0).tolist(),
                      maximum=np.max([hi for _, hi in boxes], axis=0).tolist())
    else:
        offsets = [p["explosion_offset_mm"] for p in rows]
    meshes = []
    for row, offset in zip(rows, offsets, strict=True):
        i = row["index"]
        part = design.parts[i]
        mesh = dict(name=part.name, role=part.role, sourceIndex=i,
                    bomCode=row["bom_code"], explosion=offset, bounds=row["bounds_mm"],
                    transform=motion_descriptor(design, plan, i),
                    bufferViews=indexed_buffers(row["mesh"], app.buffers, raw))
        if i in plan.flex:
            flex, wave, a, b, radius, length, diaphragm = plan.deformation(i, 0)
            mesh["deformation"] = dict(
                kind="strain-wave", flexRate=plan.rates[i][0], waveRate=plan.rates[i][1],
                flexOffset=flex, waveOffset=wave, ellipseAxes=[a, b], pitchRadius=radius,
                bodyLength=length, diaphragm=diaphragm, center=[*part.center, 0],
                arcCoefficients=preview["motion"]["wave_arc_coefficients"],
            )
        meshes.append(mesh)
    return meshes, bounds


def helical_pair(pair, plan, raw):
    """Mount two real bearing-in-bore examples on the reference pair's axes."""
    meshes, mounts = [], {}
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    v = pair.values
    for i, (code, sign) in enumerate((("626", 1), ("6201", -1))):
        target = pair.parts[i]
        args = {k: v[k] for k in ("module", "pressure", "backlash", "width", "input_rpm")}
        args.update(teeth=v["pinion" if i == 0 else "wheel"], helix=sign*v["helix"],
                    profile_shift=sign*v["profile_shift"], bearing_mode="gear", bearing=code,
                    hardware_mode="standard", hardware_bolts=False, hardware_keys=False)
        unit = generate("helical", args)
        gear = unit.parts[0]
        # Recover the assembly's tooth orientation and verify the entire paired
        # contour before reusing its motion. The only difference is in the hubs.
        angle = atan2(*target.outer[0][::-1]) - atan2(*gear.outer[0][::-1])
        c, s = cos(angle), sin(angle)
        rotation = np.array([[c, s], [-s, c]])
        if (gear.width != target.width or gear.twist != target.twist or
                not np.allclose(np.asarray(gear.outer) @ rotation, target.outer, rtol=0, atol=1e-9)):
            raise ValueError(f"{target.name}: bearing assembly does not match the reference teeth")
        mounts[target.name] = dict(parameters=args, center=target.center, angle=angle,
                                   rate=plan.rates[i][0])
        group, _ = components(unit, build_plan(unit), raw)
        for mesh in group:
            name = mesh["name"]
            mesh.update(mount=target.name, sourceName=name,
                        name=target.name if name == "Gear" else f"{target.name}_{name}")
            view = mesh["bufferViews"]["positions"]
            xyz = np.frombuffer(raw, "<f4", view["length"], view["byteOffset"]).reshape(-1, 3).astype(float)
            xyz[:, :2] = xyz[:, :2] @ rotation + target.center
            low, high = np.minimum(low, xyz.min(0)), np.maximum(high, xyz.max(0))
        meshes.extend(group)
    return meshes, dict(minimum=low.tolist(), maximum=high.tolist()), mounts


def profile_paths(design):
    """Top profiles with the actual bore, fastener holes and installed phasing."""
    parts = {part.name: part for part in design.parts}
    profiles = []
    for name in ("S1_Sun", "S1_Planet_1", "S1_Planet_2", "S1_Planet_3", "S1_Ring"):
        part = parts[name]
        dx, dy = part.center
        profiles.append("".join(
            "M" + "L".join(f"{dx+x:.5f},{-dy-y:.5f}" for x, y in loop) + "Z"
            for loop in [part.outer, *part.holes]
        ))
    return profiles


def scene(key: str) -> dict:
    family, *counts = key.split("-")
    example, overrides = EXAMPLES[family]
    values = json.loads((ROOT / f"examples/{example}.config.json").read_text())["parameters"]
    if family == "planetary":
        # Use the site's straight-tooth 18/18/54 train with the example's fitted hardware.
        del values["helix"], values["gap"]
        values["sun"], values["planet"] = map(int, counts)
    values.update(overrides, input_rpm=60)
    design = generate(family, values)
    plan = build_plan(design)
    raw = bytearray()
    if family == "parallel":
        meshes, bounds, mounts = helical_pair(design, plan, raw)
    else:
        meshes, bounds = components(design, plan, raw)
    ratio = design.analysis["signed_ratio"]
    info = dict(format="ratiolab-showcase/3", id=key, family=family,
                title=SCENES[family]["title"], units="mm", parameters=values,
                signedRatio=ratio, ratioMagnitude=abs(ratio), referenceRPM=plan.reference_rpm,
                omittedParts=[p.name for p in design.parts if p.name in OMIT.get(family, ())],
                license="GPL-3.0-only", copyright="Copyright (C) 2026 NoOneExceptEnderk",
                scope="RatioLab preview surfaces and nominal motion. Explosion separates the visible parts only.")
    if family == "parallel":
        info.update(mounts=mounts, scope="Two RatioLab helical bearing-in-bore assemblies. "
                    "The reference parallel pair supplies center distance, tooth alignment and rates only.")
    return dict(meshes=meshes, metadata=info, bounds=dict(min=bounds["minimum"], max=bounds["maximum"]),
                profiles=profile_paths(design) if family == "planetary" else None,
                geometryBuffer=dict(uri=key + ".bin", byteOrder="little-endian",
                                    byteLength=len(raw), sha256=sha256(raw).hexdigest()), raw=raw)


def source_provenance():
    files = [p for p in (ROOT / 'src').rglob('*') if p.suffix in ('.py', '.json')]
    files.extend(ROOT / f'examples/{name}.config.json' for name, _ in EXAMPLES.values())
    files.extend([HERE / name for name in ('generate_gallery.py', 'generate_showcase.py', 'gallery.py')])
    return {'sourceHashes': {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
                             for p in sorted(files)}}


def main():
    provenance = source_provenance()
    with TemporaryDirectory(dir=HERE) as tmp:
        stage = Path(tmp)
        for key in GALLERY:
            data = scene(key)
            raw = data.pop("raw")
            data["metadata"].update(provenance)
            (stage / f"{key}.bin").write_bytes(raw)
            (stage / f"{key}.json").write_text(encode_scene(data))
            print(f"{key}: {len(data['meshes'])} parts, {len(raw):,} bytes")
        if source_provenance() != provenance:
            raise RuntimeError("RatioLab changed during generation; please regenerate.")
        for path in sorted(stage.iterdir()):
            path.replace(MODELS / path.name)


if __name__ == "__main__":
    main()
