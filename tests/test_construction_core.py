# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
import re
import unittest
from collections import defaultdict
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from bom import presentation
from cad_export import write as write_step
from construction_presets import PRESETS, apply
from geometry import circle_info, generate, profile_sections
from geometry_quality import project, representation, with_quality
from solid_geometry import faces, kernel_part, signature, step
from stl_export import triangles
from tooth_view import cylindrical_view


class ConstructionCoreTests(unittest.TestCase):
    def test_explicit_helical_construction_is_stable_across_quality_and_project_reload(self):
        for preset, storage in (('double_hub', 'mesh'), ('perforated', 'stations')):
            with self.subTest(preset=preset):
                nominal = generate('helical', {'construction_preset': preset})
                self.assertTrue(getattr(nominal.parts[0], storage))
                baseline = signature(nominal.parts[0])
                changed = with_quality(nominal, {'preview_mm': .1, 'export_mm': .001})
                saved = json.loads(json.dumps(project(changed)))
                reopened = generate(saved['family'], saved['parameters'], quality=saved['quality'])
                self.assertEqual(reopened.quality, changed.quality)
                self.assertEqual(reopened.values, changed.values)
                for purpose in ('preview', 'export'):
                    with self.subTest(purpose=purpose):
                        self.assertEqual(signature(representation(changed, purpose).parts[0]), baseline)
                        self.assertEqual(signature(representation(reopened, purpose).parts[0]), baseline)

    def test_ring_tie_rods_match_their_seats_only_for_nonstandard_carriers(self):
        baseline = generate('planetary', {'variant': 'two_stage'})
        legacy = {p.name: p for p in baseline.parts if '_TieRod_ring_' in p.name}
        self.assertEqual(len(legacy), 8)
        self.assertTrue(all(len(p.outer) == 96 for p in legacy.values()))
        for preset in PRESETS['planetary'].keys() - {'standard'}:
            with self.subTest(preset=preset):
                design = generate('planetary', {'variant': 'two_stage',
                                                 'construction_preset': preset})
                parts = {p.name: p for p in design.parts}
                for name, old in legacy.items():
                    rod = parts[name]
                    stage, position = name.split('_TieRod_ring_')
                    self.assertEqual(rod.center, old.center)
                    self.assertEqual(rod.outer.radius, old.outer.radius)
                    for seat_part in ('Ring', 'Retainer_ring_lower', 'Retainer_ring_upper'):
                        hole = parts[f'{stage}_{seat_part}'].holes[int(position)]
                        self.assertEqual(len(rod.outer), len(hole))
                        self.assertEqual(len(hole), 32)
                        for (x, y), (u, v) in zip(rod.outer, hole, strict=True):
                            self.assertAlmostEqual(rod.center[0] + x, u)
                            self.assertAlmostEqual(rod.center[1] + y, v)

    def test_tooth_view_uses_the_active_sweep_with_hubs(self):
        for family, values, index, preset in (
            ('helical', {'helix': -30}, 0, 'hub'),
            ('helical', {'helix': -30}, 0, 'double_hub'),
            ('parallel', {'variant': 'double', 'gap': 1}, 1, 'double_hub'),
            ('parallel', {'variant': 'two_stage'}, 1, 'hub'),
        ):
            with self.subTest(family=family, preset=preset):
                baseline = generate(family, values)
                expected = cylindrical_view(baseline, index)
                design = generate(family, dict(values, construction_preset=preset))
                part = design.parts[index]
                view = cylindrical_view(design, index)
                for got, want in zip(view.target, expected.target, strict=True):
                    self.assertAlmostEqual(got, want)
                for got, want in zip(view.up, expected.up, strict=True):
                    self.assertAlmostEqual(got, want)
                self.assertAlmostEqual(view.depth, expected.depth)
                self.assertTrue(part.mesh)
                self.assertGreater(part.width, baseline.parts[index].width)
                profile = next((p for p in design.analysis['tooth_profiles'] if p['part'] == part.name), {})
                self.assertIn('tooth_sweep', profile)
                sweep = profile['tooth_sweep']
                self.assertAlmostEqual(part.z + sweep['offset_mm'], baseline.parts[index].z)
                self.assertEqual(sweep['width_mm'], baseline.parts[index].width)
                self.assertEqual(sweep['twist_deg'], baseline.parts[index].twist)

    def test_interactive_bom_maps_cage_components_without_counting_them_as_pins(self):
        for values, stage in (
            ({'construction_preset': 'cage'}, 1),
            ({'construction_preset': 'split_cage'}, 1),
            ({'variant': 'mixed', 'stage_count': 2, 'kind1': 'parallel',
              'angle1': 137.5, 'body2': 'split_cage'}, 2),
        ):
            with self.subTest(values=values):
                design = generate('planetary', values)
                rows = presentation(design)['rows']
                pins = [r for r in rows if r['kind'] == 'planet_pin']
                expected_pins = {i for i, p in enumerate(design.parts)
                                 if re.fullmatch(rf'S{stage}_Pin_planet_\d+', p.name)}
                self.assertTrue(expected_pins)
                self.assertEqual({i for r in pins for i in r['indices']}, expected_pins)
                self.assertEqual(sum(r['quantity'] for r in pins), len(expected_pins))

                bridges = {i for i, p in enumerate(design.parts)
                           if 'CageBridge' in p.name and not p.name.endswith('_tie')}
                ties = {i for i, p in enumerate(design.parts)
                        if 'CageBridge' in p.name and p.name.endswith('_tie')}
                split = values.get('construction_preset') != 'cage'
                self.assertEqual(len(bridges), len(expected_pins) * (2 if split else 1))
                self.assertEqual(len(ties), len(expected_pins) if split else 0)
                for kind, indices in (
                    ('split_cage_bridge' if split else 'cage_bridge', bridges),
                    ('cage_bridge_tie', ties),
                ):
                    group = [r for r in rows if r['kind'] == kind]
                    self.assertEqual({i for r in group for i in r['indices']}, indices)
                    self.assertEqual(sum(r['quantity'] for r in group), len(indices))
                    for row in group:
                        self.assertEqual(row['status'], 'make')
                        self.assertEqual(row['group'], 'Planet carriers')
                        self.assertEqual(row['quantity'], len(row['indices']))
                        self.assertIn('Ø', row['dimensions'])
                        if kind != 'cage_bridge_tie':
                            self.assertIn('journal', row['dimensions'])
                            self.assertEqual('through-bore' in row['dimensions'], split)

    def test_standard_is_an_exact_noop(self):
        for family in PRESETS.keys() & {'planetary', 'parallel', 'spur', 'helical', 'double'}:
            with self.subTest(family=family):
                implicit = generate(family)
                explicit = generate(family, {'construction_preset': 'standard'})
                self.assertEqual([kernel_part(p) for p in implicit.parts],
                                 [kernel_part(p) for p in explicit.parts])

    def test_planetary_presets_change_the_structure_and_keep_the_output_seat(self):
        baseline = generate('planetary')
        original = {p.name: p for p in baseline.parts}
        volumes = set()
        for preset in PRESETS['planetary']:
            with self.subTest(preset=preset):
                design = generate('planetary', {'construction_preset': preset})
                parts = {p.name: p for p in design.parts}
                flange = parts['S1_Flange_output']
                self.assertEqual(flange.holes[:4], original[flange.name].holes)
                self.assertEqual(kernel_part(parts['S1_Sun']), kernel_part(original['S1_Sun']))
                self.assertEqual(design.analysis['kinematics'], baseline.analysis['kinematics'])
                self.assertEqual('S1_PlanetCarrier_lower' in parts, preset != 'single_disc')
                self.assertEqual('S1_Bearing_planetcarrier_envelope' in parts, preset != 'single_disc')
                changed = [p for p in parts.values()
                           if p.name not in original or kernel_part(p) != kernel_part(original[p.name])]
                if preset in ('cage', 'split_cage'):
                    bridges = [p for p in changed if p.name not in original]
                    self.assertEqual(len(bridges), 3 if preset == 'cage' else 9)
                    for part in bridges:
                        self.assertEqual(part.port, flange.port)
                        radius = max(hypot(*q) for s in part.stations
                                     for q in s['outer']) if part.stations else circle_info(part.outer)[2]
                        for planet in (p for p in design.parts if p.name.startswith('S1_Planet_')):
                            distance = hypot(part.center[0]-planet.center[0], part.center[1]-planet.center[1])
                            self.assertGreater(distance, max(hypot(*q) for q in planet.outer)+radius)
                volumes.add(round(sum(signature(p)['volume_mm3'] for p in design.parts
                                      if p.port.get('member') == 'carrier'), 5))
                for part in changed:
                    self.assertIn('CLOSED_SHELL', step(part, part.name))
        self.assertEqual(len(volumes), len(PRESETS['planetary']))

    def test_wheels_have_distinct_volumes_and_preserve_tooth_sections(self):
        for family in ('spur', 'helical', 'parallel', 'double'):
            baseline = generate(family)
            index = 1 if family == 'parallel' else 0
            gear = baseline.parts[index]
            plain = signature(gear)
            volumes = {round(plain['volume_mm3'], 5)}
            for preset in PRESETS[family]:
                if preset == 'standard':
                    continue
                with self.subTest(family=family, preset=preset):
                    design = generate(family, {'construction_preset': preset})
                    body = design.parts[index]
                    self.assertEqual(body.outer, gear.outer)
                    self.assertEqual(body.holes[:1], gear.holes[:1])
                    self.assertEqual(body.port, gear.port)
                    info = signature(body)
                    volume = info['volume_mm3']
                    volumes.add(round(volume, 5))
                    if 'hub' in preset:
                        self.assertGreater(volume, plain['volume_mm3'])
                        self.assertGreater(info['max'][2], plain['max'][2])
                    else:
                        self.assertLess(volume, plain['volume_mm3'])
                    self.assertIn('CLOSED_SHELL', step(body, body.name))
            self.assertEqual(len(volumes), len(PRESETS[family]))

    def test_hubs_keep_or_explicitly_reject_catalog_bearing_seats(self):
        baseline = generate('helical', {'bearing_mode': 'gear'})
        variant = generate('helical', {'bearing_mode': 'gear', 'construction_preset': 'double_hub'})
        old, new = (kernel_part(next(p for p in d.parts if p.catalog_code))
                    for d in (baseline, variant))
        self.assertAlmostEqual(old.pop('z'), new.pop('z'))
        self.assertEqual(old, new)
        for mode, preset in [('gear', 'hub'), ('shaft', 'double_hub')]:
            with self.subTest(mode=mode, preset=preset):
                with self.assertRaisesRegex(ValueError, 'move a catalog bearing seat'):
                    generate('helical', {'bearing_mode': mode, 'construction_preset': preset})

    def test_failed_construction_does_not_change_generated_design(self):
        design = generate('spur', {'teeth': 24, 'bore': 41})
        baseline = [kernel_part(p) for p in design.parts]
        with self.assertRaisesRegex(ValueError, 'material|space'):
            apply(design, 'spoked')
        self.assertEqual([kernel_part(p) for p in design.parts], baseline)

    def test_helical_openings_are_axial(self):
        design = generate('helical', {'construction_preset': 'perforated'})
        gear = design.parts[0]
        self.assertGreater(len(gear.holes), 1)
        self.assertGreater(max(hypot(*p) for p in gear.outer), 0)
        self.assertGreater(len(profile_sections(gear)), 2)
        for station in gear.stations:
            self.assertEqual(station['holes'], gear.holes)

    def test_cage_rejects_an_assemblable_gearset_without_bridge_clearance(self):
        design = generate('planetary', dict(planets=6, module=.7, sun=18, planet=12,
                                             pressure=25, bore=3, plate=2))
        parts = list(design.parts)
        with self.assertRaisesRegex(ValueError, 'space for cage bridges'):
            apply(design, 'cage')
        self.assertEqual(design.parts, parts)

    def test_compound_wheel_adds_single_hub_on_the_unoccupied_face(self):
        design = generate('parallel', {'variant': 'two_stage', 'construction_preset': 'hub'})
        parts = {p.name: p for p in design.parts}
        wheel = parts['S1_Wheel']
        self.assertLess(wheel.z, 0)
        self.assertAlmostEqual(signature(wheel)['max'][2], parts['Compound_1_Hub'].z)
        self.assertEqual(wheel.port['rigid_group'], parts['Compound_1_Hub'].port['rigid_group'])
        with self.assertRaisesRegex(ValueError, 'compound stage'):
            generate('parallel', {'variant': 'two_stage', 'construction_preset': 'double_hub'})

    def test_mesh_wheel_rotation_carries_the_tooth_faces(self):
        from math import pi
        from construction_core import rotate_wheel_geometry

        body = generate('parallel', {'construction_preset': 'webbed'}).parts[1]
        original = body.mesh[0][0][0]
        rotate_wheel_geometry(body, pi/2)
        rotated = body.mesh[0][0][0]
        self.assertAlmostEqual(rotated[0], -original[1])
        self.assertAlmostEqual(rotated[1], original[0])
        self.assertEqual(rotated[2], original[2])
        self.assertGreater(signature(body)['volume_mm3'], 0)

    def test_grooved_and_twisted_parts_triangulate_and_export_as_solids(self):
        cases = [('double', {'variant': 'separated', 'gap': 2}, 'reinforced_web', 0),
                 ('parallel', {'variant': 'double', 'gap': 1}, 'spoked', 1),
                 ('helical', {'helix': -30}, 'double_hub', 0)]
        for family, values, preset, index in cases:
            with self.subTest(family=family, preset=preset), TemporaryDirectory() as temp:
                plain = generate(family, values).parts[index]
                body = generate(family, dict(values, construction_preset=preset)).parts[index]
                expected = faces(plain)[0][0]
                face = faces(body)[0][0]
                for actual, expected_point in zip(face, expected):
                    for a, b in zip(actual, expected_point):
                        self.assertAlmostEqual(a, b)
                adjacency = defaultdict(set)
                for a, b, c in triangles(body):
                    adjacency[a].update((b, c))
                    adjacency[b].update((a, c))
                    adjacency[c].update((a, b))
                self.assertTrue(adjacency)
                pending, visited = [next(iter(adjacency))], set()
                while pending:
                    vertex = pending.pop()
                    if vertex not in visited:
                        visited.add(vertex)
                        pending.extend(adjacency[vertex] - visited)
                self.assertEqual(len(visited), len(adjacency))
                path = Path(temp)/'wheel.step'
                write_step(path, [body], explicit_topology=True)
                text = path.read_text()
                self.assertEqual(text.count('MANIFOLD_SOLID_BREP('), 1)
                self.assertEqual(text.count('CLOSED_SHELL('), 1)
