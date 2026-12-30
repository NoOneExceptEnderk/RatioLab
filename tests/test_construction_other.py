# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import csv
import json
import tempfile
import unittest
from pathlib import Path

import bom
import selected_export
from cad_export import write
from construction_presets import choices
from geometry import generate, VARIANTS
from motion import build_plan, IDENTITY
from parameter_errors import ParameterError
from solid_geometry import faces, signature


CASES = {
    'internal': ('Ring_output', 'drilled', 'flanged', 'stepped_ring'),
    'cycloidal': ('Flange_output', 'lobed', 'skeleton', 'two_sided_pin_support'),
    'harmonic': ('Circular_spline_generated', 'drilled', 'hub', 'hollow'),
    'wolfrom': ('Carrier_upper', 'lobed', 'skeleton', 'cage_ring_output'),
    'differential': ('Carrier_cheek_A', 'cage', 'windowed'),
    'rack': ('Rack', 'through_bore', 'counterbore', 'hub_pinion'),
    'worm': ('Wheel_generated', 'hub', 'web', 'separate_rim'),
    'bevel': ('Bevel_wheel', 'hub', 'web', 'flange'),
    'hypoid': ('Hypoid_wheel', 'shaft_pinion', 'flanged_ring', 'bolted_ring'),
    'face': ('Face_wheel', 'hub', 'annular', 'flanged'),
}


def part(design, name):
    return next(p for p in design.parts if p.name == name)


class OtherConstructions(unittest.TestCase):
    def test_registered_presets_change_the_solid(self):
        from construction_presets import apply

        for family, (name, *presets) in CASES.items():
            design = generate(family)
            default = {p.name: signature(p) for p in design.parts}
            self.assertIs(apply(design, 'standard'), design)
            self.assertEqual(default, {p.name: signature(p) for p in design.parts})
            previous = [default]
            for preset in presets:
                with self.subTest(family=family, preset=preset):
                    self.assertIn(preset, choices(family, design.values['variant']))
                    shaped = generate(family, {'construction_preset': preset})
                    signatures = {p.name: signature(p) for p in shaped.parts}
                    self.assertNotIn(signatures, previous)
                    previous.append(signatures)
                    self.assertIn(name, signatures)

    def test_rack_counterbores_have_shoulders_and_move_with_rack(self):
        for variant in VARIANTS['rack']:
            with self.subTest(variant=variant):
                rack_design = generate('rack', {'variant': variant, 'construction_preset': 'counterbore'})
                pinion, rack = rack_design.parts
                solid = faces(rack)
                original_side = faces(generate('rack', {'variant': variant}).parts[1])[:-2]
                self.assertEqual(solid[:len(original_side)], original_side)
                shoulders = [face for face in solid
                             if all(abs(z-rack.width*.68) < 1e-8 for loop in face for _, _, z in loop)]
                self.assertEqual(len(shoulders), 3)
                self.assertTrue(all(len(face) == 2 for face in shoulders))
                self.assertGreater(build_plan(rack_design).matrix(1, .2)[12], 0)
                self.assertNotEqual(build_plan(rack_design).matrix(0, .2), IDENTITY)
                self.assertFalse(pinion.mesh)
        self.assertNotIn('tapped', choices('rack'))

    def test_split_output_parts_share_pose_and_export_real_step(self):
        for family, preset, name, attachment in (
                ('worm', 'separate_rim', 'Wheel_generated', 'Wheel_Hub'),
                ('hypoid', 'bolted_ring', 'Hypoid_wheel', 'Hypoid_Wheel_Hub'),
                ('cycloidal', 'two_sided_pin_support', 'Flange_output', 'Flange_output_lower')):
            with self.subTest(family=family):
                design = generate(family, {'construction_preset': preset})
                indexes = {p.name: index for index, p in enumerate(design.parts)}
                plan = build_plan(design)
                a, b = indexes[name], indexes[attachment]
                self.assertNotEqual(plan.matrix(a, .7), IDENTITY)
                for x, y in zip(plan.matrix(a, .7), plan.matrix(b, .7)):
                    self.assertAlmostEqual(x, y)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / 'parts.step'
                    write(path, [design.parts[a], design.parts[b]])
                    self.assertGreaterEqual(path.read_text().count('CLOSED_SHELL('), 2)

    def test_wheel_shaft_references_follow_the_actual_bore(self):
        cases = (
            ('worm', 'standard', dict(bore=6, wheel_bore=10), 'Wheel_generated', 'Ø10 mm nominal'),
            ('worm', 'standard', dict(bore=6, wheel_bore=0), 'Wheel_generated', 'Size to define'),
            ('worm', 'separate_rim', dict(bore=6, wheel_bore=10), 'Wheel_Hub', 'Ø10 mm nominal'),
            ('worm', 'separate_rim', dict(bore=6, wheel_bore=0), 'Wheel_Hub', 'Size to define'),
            ('hypoid', 'bolted_ring', dict(offset=-2, output_bore=12), 'Hypoid_Wheel_Hub', 'Ø12 mm nominal'),
            ('hypoid', 'bolted_ring', dict(offset=-2, output_bore=0), 'Hypoid_Wheel_Hub', 'Size to define'),
            ('face', 'annular', dict(output_bore=12), 'Face_wheel', 'Ø108.601628 mm nominal'),
            ('face', 'annular', dict(output_bore=0), 'Face_wheel', 'Ø104.881628 mm nominal'),
        )
        for family, preset, values, target, size in cases:
            with self.subTest(family=family, preset=preset, **values):
                design = generate(family, dict(values, construction_preset=preset))
                rows = bom.presentation(design)['rows']
                index = design.parts.index(part(design, target))
                references = [row for row in rows if row['status'] == 'interface' and row['group'] == 'Wheel axis']
                self.assertEqual(len(references), 1)
                self.assertEqual(references[0]['indices'], [index])
                self.assertEqual(references[0]['dimensions'], size)
                self.assertIsNone(references[0]['quantity'])
                if target.endswith('_Hub'):
                    counted = [(row['status'], row['quantity'], row['indices']) for row in rows
                               if row['quantity'] is not None and index in row['indices']]
                    self.assertEqual(counted, [('make', 1, [index])])

    def test_wheel_bom_exports_distinguish_the_pilot_from_the_shaft_bore(self):
        for family, values, hub, bore in (
                ('worm', dict(construction_preset='separate_rim', bore=6, wheel_bore=10), 'Wheel_Hub', 10),
                ('worm', dict(construction_preset='separate_rim', bore=6, wheel_bore=0), 'Wheel_Hub', 0),
                ('hypoid', dict(construction_preset='bolted_ring', offset=-2, output_bore=12), 'Hypoid_Wheel_Hub', 12)):
            with self.subTest(family=family, **values), tempfile.TemporaryDirectory() as tmp:
                design = generate(family, values)
                stem = Path(tmp) / family
                report = bom.export(design, stem)
                self.assertEqual(json.loads(stem.with_suffix('.bom.json').read_text()), report)
                rows = [row for row in report['rows'] if hub in row['positions']]
                self.assertEqual([(row['category'], row['quantity']) for row in rows], [('MANUFACTURE', 1)])
                dims = rows[0]['dimensions']
                self.assertIn('pilot', dims)
                if bore:
                    self.assertIn(f'shaft bore Ø{bore} mm', dims)
                else:
                    self.assertNotIn('shaft bore', dims)
                self.assertIn(dims, stem.with_suffix('.bom.txt').read_text())
                with stem.with_suffix('.bom.csv').open(encoding='utf-8-sig', newline='') as source:
                    self.assertEqual(next(row['dimensions'] for row in csv.DictReader(source)
                                          if row['positions'] == hub), dims)
                index = design.parts.index(part(design, hub))
                selected_stem = Path(tmp) / 'selected'
                bom.export(selected_export.subset(design, [index]), selected_stem)
                selected = json.loads(selected_stem.with_suffix('.bom.json').read_text())
                self.assertEqual([(row['positions'], row['source_indices'], row['dimensions'])
                                  for row in selected['rows']], [([hub], [index + 1], dims)])

    def test_face_annular_bom_export_reports_the_generated_passage(self):
        for bore, passage in ((12, '108.601628'), (0, '104.881628')):
            with self.subTest(output_bore=bore), tempfile.TemporaryDirectory() as tmp:
                design = generate('face', {'construction_preset': 'annular', 'output_bore': bore})
                stem = Path(tmp) / 'face'
                report = bom.export(design, stem)
                note = next(note for note in report['requirements'] if note.startswith('Annular wheel passage:'))
                self.assertIn(f'Ø{passage} mm', note)
                self.assertIn(note, stem.with_suffix('.bom.txt').read_text())

    def test_shaft_support_diameters_describe_generated_journals(self):
        for family, values, label, size in (
                ('hypoid', dict(construction_preset='shaft_pinion', offset=-2, bore=6),
                 'Pinion shaft support', 'Ø9.6 mm nominal'),
                ('worm', dict(journal_length=0, journal_diameter=12),
                 'Worm shaft support', 'Size to define')):
            with self.subTest(family=family):
                design = generate(family, values)
                row = next(row for row in bom.presentation(design)['rows'] if row['label'] == label)
                self.assertEqual(row['dimensions'], size)

    def test_incompatible_mounting_has_a_parameter_error(self):
        with self.assertRaises(ParameterError):
            generate('differential', {'carrier_style': 'split', 'construction_preset': 'windowed'})
        with self.assertRaises(ParameterError):
            generate('rack', {'base': 1, 'construction_preset': 'counterbore'})
        with self.assertRaisesRegex(ParameterError, 'bearing-block plane'):
            generate('cycloidal', {'bearing_mode': 'shaft', 'construction_preset': 'two_sided_pin_support'})
        with self.assertRaisesRegex(ParameterError, 'round, unmodified bore'):
            generate('face', {'output_shaft_profile': 'd_shaft', 'construction_preset': 'hub'})

    def test_printed_cycloidal_shaft_and_support_keep_separate_motion(self):
        opts = {'eccentric_design': 'fdm_bolted', 'variant': 'dual',
                'construction_preset': 'two_sided_pin_support', 'io_scheme': 'eccentric_ring_output'}
        d = generate('cycloidal', opts)
        parts = {p.name: i for i, p in enumerate(d.parts)}
        low = part(d, 'Flange_pincarrier_lower')
        self.assertIn('Bearing_eccentric_1_NSK_6804', parts)
        self.assertIn('Eccentric_printed_base', parts)
        self.assertEqual(low.port['member'], 'output')
        plan = build_plan(d)
        self.assertEqual(plan.matrix(parts[low.name], .7), IDENTITY)
        self.assertNotEqual(plan.matrix(parts['Eccentric_printed_base'], .7), IDENTITY)
        self.assertNotEqual(plan.matrix(parts['Ring_pin_carrier'], .7), IDENTITY)

    def test_differential_bridges_abut_the_bearing_cheeks(self):
        for preset in ('cage', 'windowed'):
            for configuration in ('wrist', 'classic'):
                with self.subTest(preset=preset, configuration=configuration):
                    params = {'construction_preset': preset, 'configuration': configuration}
                    if configuration == 'wrist':
                        params['input_b_rpm'] = 4
                    d = generate('differential', params)
                    cheek = part(d, 'Carrier_cheek_A')
                    bridge = part(d, 'Carrier_rear_bridge')
                    self.assertAlmostEqual(max(x for x, _ in bridge.outer), cheek.z)
                    plan = build_plan(d)
                    self.assertNotEqual(plan.matrix(d.parts.index(bridge), .6), IDENTITY)
                    walls = [p for p in d.parts if p.name.startswith('Carrier_cage_wall_')]
                    for wall in walls:
                        self.assertEqual(plan.matrix(d.parts.index(wall), .6),
                                         plan.matrix(d.parts.index(bridge), .6))

    def test_wolfrom_cage_and_ring_are_independent_members(self):
        d = generate('wolfrom', {'construction_preset': 'cage_ring_output'})
        positions = {p.name: i for i, p in enumerate(d.parts)}
        plan = build_plan(d)
        carrier = plan.matrix(positions['Carrier_upper'], .6)
        self.assertNotEqual(carrier, IDENTITY)
        self.assertEqual(carrier, plan.matrix(positions['Carrier_cage_bridge_1'], .6))
        self.assertNotEqual(carrier, plan.matrix(positions['Ring_output'], .6))
        self.assertEqual(IDENTITY, plan.matrix(positions['Ring_fixed'], .6))

    def test_wolfrom_cage_reports_three_bridges_and_keeps_external_requirements(self):
        standard = generate('wolfrom', {'plate': .8})
        design = generate('wolfrom', {'construction_preset': 'cage_ring_output', 'plate': .8})
        rows = bom.presentation(design)['rows']
        bridges = next(row for row in rows if row['kind'] == 'wolfrom_cage_bridge')
        self.assertEqual(bridges['quantity'], 3)
        self.assertEqual([design.parts[i].name for i in bridges['indices']],
                         [f'Carrier_cage_bridge_{i}' for i in range(1, 4)])
        self.assertIn('open carrier', ' '.join(standard.metrics))
        self.assertIn('Open nominal assembly', ' '.join(standard.notes))
        self.assertIn('3 bridges', ' '.join(design.metrics))
        self.assertNotIn('open carrier', ' '.join(design.metrics))
        self.assertNotIn('Open nominal assembly', ' '.join(design.notes))
        self.assertIn('no housing is generated', ' '.join(design.notes))
        with tempfile.TemporaryDirectory() as tmp:
            stem = Path(tmp) / 'wolfrom'
            report = bom.export(design, stem)
            row = next(row for row in report['rows'] if 'Carrier_cage_bridge_1' in row['positions'])
            self.assertEqual((row['category'], row['quantity']), ('MANUFACTURE', 3))
            self.assertIn('Carrier bridge journals locate both plates', stem.with_suffix('.bom.txt').read_text())
            calculations = stem.with_suffix('.calculations.txt').read_text()
            self.assertIn('3 bridges', calculations)
            self.assertNotIn('Open nominal assembly', calculations)

    def test_harmonic_hub_stops_short_of_a_wide_hat_flange(self):
        d = generate('harmonic', {'variant': 'hat', 'cup_length': 4,
                                 'flange_width': 16, 'construction_preset': 'hub'})
        flex = part(d, 'Flexspline_hat')
        collar = part(d, 'Circular_spline_generated')
        self.assertGreater(collar.z, flex.z+d.values['diaphragm'])
