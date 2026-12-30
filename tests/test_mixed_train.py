# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed multistage adapter contract.

Confirmed conventions under test: signed_ratio is input/output (the approved
P/P/pair/P example totals -1000/9), rotation_rad is the pair placement angle
in radians and zero for planetary stages, parallel stages keep their real
overlapping input/output seats [0,10] because their axes differ, and the
approved example pair is pinion 18 / wheel 54.
"""
import copy
import unittest
from math import cos, isclose, pi, radians, sin

from parameter_errors import ParameterError


class SpecsTests(unittest.TestCase):
    def test_specs_are_six_tuples_with_approved_defaults(self):
        from mixed_train import specs
        result = specs()
        self.assertTrue(result)
        for spec in result:
            self.assertEqual(len(spec), 6, spec)
        fields = {spec[0]: spec for spec in result}
        self.assertEqual(fields['stage_count'][2:], (3, 1, 4, 1))
        self.assertEqual(fields['input_rpm'][2], 3000)
        self.assertEqual(fields['input_rpm'][3:5], (-100000, 100000))
        self.assertEqual(fields['bore'][2], 6)
        self.assertEqual(fields['width'][2], 10)
        for n in range(1, 5):
            self.assertEqual(fields[f'module{n}'][2], 1.5 if n == 3 else 2)
            self.assertEqual(fields[f'sun{n}'][2], 18)
            self.assertEqual(fields[f'planet{n}'][2], 12)
            self.assertEqual(fields[f'planets{n}'][2], 4)
            self.assertEqual(fields[f'pinion{n}'][2], 18)
            self.assertEqual(fields[f'wheel{n}'][2], 54)
            self.assertEqual(fields[f'angle{n}'][2], 10)
        for n in range(2, 5):
            self.assertEqual(fields[f'spacing{n}'][2], 29)
        self.assertIn('input_torque', fields)
        self.assertIn('efficiency', fields)

    def test_registration_in_geometry(self):
        from geometry import VARIANTS, defaults, get_specs
        from mixed_train import specs
        self.assertIn('mixed', VARIANTS['planetary'])
        self.assertEqual(get_specs('planetary', 'mixed'), list(specs()))
        base = defaults('planetary', 'mixed')
        self.assertEqual(base['variant'], 'mixed')
        self.assertEqual(base['stage_count'], 3)
        self.assertEqual(base['input_rpm'], 3000)
        self.assertEqual(base['sun1'], 18)
        self.assertEqual(base['module3'], 1.5)


class OptionsTests(unittest.TestCase):
    def test_option_keys_shapes_and_defaults(self):
        from mixed_train import options
        result = options()
        for n in range(1, 5):
            self.assertIn(f'kind{n}', result)
            self.assertIn(f'body{n}', result)
            self.assertEqual(f'link{n}' in result, n > 1)
        for key, value in result.items():
            self.assertEqual(len(value), 3, key)
            label, choices, default = value
            self.assertIsInstance(label, str)
            self.assertTrue(choices)
            self.assertIn(default, choices, key)
        for n, kind in ((1, 'planetary'), (2, 'planetary'), (3, 'parallel'), (4, 'planetary')):
            self.assertEqual(result[f'kind{n}'][2], kind)
            self.assertEqual(result[f'body{n}'][2], 'standard')
        self.assertEqual(result['link2'][2], 'plain')
        self.assertEqual(set(result['link2'][1]), {'plain', 'hollow'})

    def test_body_choices_cover_both_stage_families(self):
        from mixed_train import options
        bodies = options()['body1'][1]
        self.assertEqual(bodies['standard'], 'Standard')
        # Union of the mixed_ui BODIES lists (duplicated here: mixed_ui is GUI).
        expected = {'standard', 'single_disc', 'cage', 'straight_arms', 'lobed',
                    'skeleton', 'split_cage', 'hub', 'double_hub', 'webbed',
                    'perforated', 'spoked'}
        self.assertEqual(set(bodies), expected)


class NormalizeTests(unittest.TestCase):
    def test_defaults_and_active_only(self):
        from mixed_train import normalize
        v = normalize({})
        self.assertEqual(v['variant'], 'mixed')
        self.assertEqual(v['stage_count'], 3)
        self.assertEqual(v['input_rpm'], 3000)
        self.assertEqual(v['bore'], 6)
        self.assertEqual(v['width'], 10)
        self.assertEqual(v['kind1'], 'planetary')
        self.assertEqual(v['kind3'], 'parallel')
        self.assertEqual(v['module3'], 1.5)
        self.assertEqual(v['angle3'], 10)
        self.assertEqual(v['spacing2'], 29)
        self.assertEqual(v['link2'], 'plain')
        self.assertEqual(v['body2'], 'standard')
        # Inactive stage drafts are dropped, sources with them.
        v = normalize({'stage_count': 2, 'sun3': 24, 'pinion4': 12, 'spacing3': 5,
                       'angle4': 90, 'module4': 3})
        self.assertNotIn('sun3', v)
        self.assertNotIn('pinion4', v)
        self.assertNotIn('spacing3', v)
        self.assertNotIn('angle4', v)
        self.assertNotIn('module4', v)
        self.assertEqual(v['stage_count'], 2)
        self.assertEqual(v['sun2'], 18)

    def test_precise_sources_keep_active_keys_only(self):
        from mixed_train import normalize
        from precise_numbers import PreciseFloat, SOURCE_KEY
        supplied = {'stage_count': 2, 'input_rpm': PreciseFloat(1500, '1500'),
                    'sun3': PreciseFloat(24, '24'), 'width': PreciseFloat(12, '12')}
        v = normalize(supplied)
        sources = v.get(SOURCE_KEY, {})
        self.assertEqual(sources.get('input_rpm'), '1500')
        self.assertEqual(sources.get('width'), '12')
        self.assertNotIn('sun3', sources)
        self.assertIsInstance(v['input_rpm'], PreciseFloat)

    def test_invalid_options_are_rejected_not_silently_fixed(self):
        from mixed_train import normalize
        with self.assertRaises(ValueError):
            normalize({'link2': 'keyed'})
        with self.assertRaises(ValueError):
            normalize({'kind1': 'bevel'})
        with self.assertRaises(ValueError):
            normalize({'body1': 'lobed_wing', 'kind1': 'planetary'})
        for key, body in (('body1', 'hub'), ('body3', 'single_disc')):
            with self.subTest(key=key), self.assertRaises(ParameterError) as caught:
                normalize({key: body})
            self.assertEqual(caught.exception.fields, (key,))
        # An unsupported link must never degrade to plain.
        v = normalize({'link2': 'plain'})
        self.assertEqual(v['link2'], 'plain')

    def test_numeric_validation(self):
        from mixed_train import normalize
        with self.assertRaises(ParameterError):
            normalize({'input_rpm': 200000})
        with self.assertRaises(ParameterError):
            normalize({'input_rpm': -200000})
        with self.assertRaises(ParameterError):
            normalize({'stage_count': 5})
        with self.assertRaises(ParameterError):
            normalize({'sun1': 18.5})
        with self.assertRaises(ParameterError):
            normalize({'angle3': 400})
        with self.assertRaises(ParameterError):
            normalize({'spacing2': -1})
        v = normalize({'input_rpm': -3000})
        self.assertEqual(v['input_rpm'], -3000)

    def test_planetary_assembly_rules_map_stage_fields(self):
        from mixed_train import normalize
        with self.assertRaises(ParameterError) as caught:
            normalize({'sun1': 18, 'planet1': 13, 'planets1': 4})
        self.assertEqual(set(caught.exception.fields), {'sun1', 'planet1', 'planets1'})
        with self.assertRaises(ParameterError) as caught:
            normalize({'kind1': 'planetary', 'sun1': 12, 'planet1': 12,
                       'planets1': 6})
        self.assertEqual(caught.exception.constraint, 'planetary.overlap')
        self.assertIn('planet1', caught.exception.fields)

    def test_parallel_reduction_rule(self):
        from mixed_train import normalize
        with self.assertRaises(ParameterError) as caught:
            normalize({'kind3': 'parallel', 'pinion3': 30, 'wheel3': 25})
        self.assertEqual(set(caught.exception.fields), {'pinion3', 'wheel3'})


class CompositionTests(unittest.TestCase):
    """Approved example: P/P/pair/P, 90° wheel axis, 3000 → 900 → 270 → −90."""

    @classmethod
    def setUpClass(cls):
        from mixed_train import generate
        cls.design = generate({'stage_count': 4, 'angle3': 90})

    def test_stage_speeds_axes_and_ratios(self):
        rows = self.design.analysis['kinematics']['stage_results']
        self.assertEqual(len(rows), 4)
        for row, want in zip(rows, (900., 270., -90., -27.)):
            self.assertTrue(isclose(row['output_rpm'], want, abs_tol=1e-9), row)
        # signed_ratio is input/output: (10/3)^3 · (−3) = −1000/9.
        self.assertTrue(isclose(self.design.analysis['signed_ratio'],
                                -1000 / 9, rel_tol=1e-12))
        for row, ratio in zip(rows, (10 / 3, 10 / 3, 3., 10 / 3)):
            self.assertTrue(isclose(row['ratio'], ratio, rel_tol=1e-12), row)
        self.assertEqual([row['kind'] for row in rows],
                         ['planetary', 'planetary', 'parallel', 'planetary'])
        self.assertEqual([row['pressure_deg'] for row in rows], [25., 25., 20., 25.])
        # rotation_rad: pair placement angle in radians, zero for planetary.
        self.assertEqual([row['rotation_rad'] for row in rows], [0., 0., pi / 2, 0.])
        pair = rows[2]
        self.assertAlmostEqual(pair['origin_xy'][0], 0., places=9)
        self.assertAlmostEqual(pair['origin_xy'][1], 0., places=9)
        self.assertAlmostEqual(pair['output_xy'][0], 0., places=9)
        self.assertAlmostEqual(pair['output_xy'][1], 54., places=9)
        fourth = rows[3]
        self.assertAlmostEqual(fourth['origin_xy'][1], 54., places=9)
        self.assertAlmostEqual(fourth['output_xy'][1], 54., places=9)
        # Datum planes: the 29 mm spacing dominates the envelope clearance.
        for i, row in enumerate(rows):
            self.assertAlmostEqual(row['z_mm'], 29. * i, places=9)

    def test_member_rates_from_rust(self):
        rows = self.design.analysis['kinematics']['stage_results']
        rates = rows[0]['rates_rpm']
        for key, want in (('sun', 3000.), ('carrier', 900.),
                          ('planet', -2250.), ('ring', 0.)):
            self.assertTrue(isclose(rates[key], want, abs_tol=1e-9), (key, rates))
        pair = rows[2]['rates_rpm']
        self.assertTrue(isclose(pair['pinion'], 270., abs_tol=1e-9))
        self.assertTrue(isclose(pair['wheel'], -90., abs_tol=1e-9))

    def test_ports_carry_identity_stage_rpm_and_pivot(self):
        rows = self.design.analysis['kinematics']['stage_results']
        planets = []
        for part in self.design.parts:
            port = part.port
            for key in ('member', 'role', 'rpm', 'stage', 'pivot_xy'):
                self.assertIn(key, port, part.name)
            self.assertTrue(part.name.startswith(f'S{port["stage"]}_'), part.name)
            row = rows[port['stage'] - 1]
            member = port['member']
            if '_Shaft_' in part.name:
                axis = 'origin_xy' if member == 'input' else 'output_xy'
                speed = row['input_rpm'] if member == 'input' else row['output_rpm']
                self.assertEqual(part.center, port['pivot_xy'])
            else:
                axis = 'output_xy' if member == 'wheel' else 'origin_xy'
                speed = row['rates_rpm'][member]
            self.assertEqual(port['pivot_xy'], tuple(row[axis]), part.name)
            self.assertAlmostEqual(port['rpm'], speed, places=9, msg=part.name)
            if '_Planet_' in part.name:
                self.assertEqual(member, 'planet', part.name)
                planets.append(port['stage'])
                self.assertAlmostEqual(port['orbital_rpm'], row['output_rpm'], places=9)
            else:
                self.assertNotIn('orbital_rpm', port, part.name)
        self.assertCountEqual(planets, [1]*4 + [2]*4 + [4]*4)
        parts = {p.name: p for p in self.design.parts}
        pin = parts['S4_Pin_planet_1']
        self.assertEqual(pin.port['member'], 'carrier')
        self.assertEqual(len(pin.outer), 48)
        self.assertEqual(len(parts['S4_TieRod_ring_1'].outer), 32)
        self.assertEqual(pin.center, parts['S4_Planet_1'].center)
        for value, expected in zip(pin.center, (30., 54.), strict=True):
            self.assertAlmostEqual(value, expected, places=9)
        self.assertEqual(parts['S4_Housing_tubular'].port['rpm'], 0.)

    def test_pair_placement_rotates_bodies_and_windows(self):
        from mixed_train import generate
        angle = radians(137.5)
        c, s = cos(angle), sin(angle)
        for body in ('hub', 'perforated'):
            with self.subTest(body=body):
                values = {'stage_count': 2, 'kind2': 'parallel', 'body2': body}
                original, placed = [next(p for p in generate(dict(values, angle2=a)).parts
                                         if p.name == 'S2_Wheel') for a in (0, 137.5)]
                for value, expected in zip(placed.center, (72*c, 72*s), strict=True):
                    self.assertAlmostEqual(value, expected, places=9)
                self.assertEqual(placed.center, placed.port['pivot_xy'])
                self.assertEqual(placed.holes[0], original.holes[0])
                x, y = original.outer[0]
                self.assertAlmostEqual(placed.outer[0][0], c*x-s*y, places=9)
                self.assertAlmostEqual(placed.outer[0][1], s*x+c*y, places=9)
                if body == 'hub':
                    x, y, z = original.mesh[0][0][0]
                    px, py, pz = placed.mesh[0][0][0]
                    self.assertAlmostEqual(px, c*x-s*y, places=9)
                    self.assertAlmostEqual(py, s*x+c*y, places=9)
                    self.assertEqual(pz, z)
                else:
                    x, y = original.holes[1][0]
                    px, py = placed.holes[1][0]
                    self.assertAlmostEqual(px, c*x-s*y, places=9)
                    self.assertAlmostEqual(py, s*x+c*y, places=9)

    def test_split_cage_bridges_follow_shifted_carrier(self):
        from mixed_train import generate
        design = generate({'stage_count': 2, 'kind1': 'parallel', 'angle1': 137.5,
                           'body2': 'split_cage'})
        row = design.analysis['kinematics']['stage_results'][1]
        bridges = [p for p in design.parts if 'CageBridge' in p.name]
        self.assertTrue(bridges)
        for part in bridges:
            self.assertEqual(part.port['member'], 'carrier')
            self.assertEqual(part.port['pivot_xy'], tuple(row['origin_xy']))
            self.assertAlmostEqual(part.port['rpm'], row['output_rpm'], places=9)
            self.assertEqual(len(part.outer), 48, part.name)

    def test_shafts_follow_rust_recipe(self):
        shafts = [p for p in self.design.parts if '_Shaft_' in p.name]
        # The composed continuous shafts only; child shafts were removed.
        by_role = {}
        for p in shafts:
            by_role.setdefault(p.port['role'], []).append(p)
        self.assertEqual(len(by_role['input']), 1)
        self.assertEqual(len(by_role['intermediate']), 3)
        self.assertEqual(len(by_role['output']), 1)
        first = by_role['input'][0]
        # The first input starts 5 mm outside the first envelope (z_min −6.6)
        # and ends at the input seat end (10).
        self.assertAlmostEqual(first.z, -11.6, places=9)
        self.assertAlmostEqual(first.width, 21.6, places=9)
        from math import hypot
        self.assertAlmostEqual(max(hypot(x, y) for x, y in first.outer), 3.,
                               places=9)
        self.assertEqual(first.port['rpm'], 3000.)
        self.assertEqual(first.port['stage'], 1)
        intermediates = sorted(by_role['intermediate'], key=lambda p: p.z)
        # Stage 1 output seat start 10.2 → stage 2 input seat end 29+10.
        self.assertAlmostEqual(intermediates[0].z, 10.2, places=9)
        self.assertAlmostEqual(intermediates[0].width, 28.8, places=9)
        self.assertAlmostEqual(intermediates[0].port['rpm'], 900., places=9)
        # The last intermediate follows the shifted pair output axis.
        self.assertAlmostEqual(intermediates[2].z, 58., places=9)
        self.assertAlmostEqual(intermediates[2].center[1], 54., places=9)
        self.assertAlmostEqual(intermediates[2].port['rpm'], -90., places=9)
        last = by_role['output'][0]
        self.assertAlmostEqual(last.z, 97.2, places=9)
        self.assertAlmostEqual(last.width, 11.4, places=9)
        self.assertAlmostEqual(last.port['rpm'], -27., places=9)
        self.assertAlmostEqual(last.center[1], 54., places=9)

    def test_real_seats_and_envelopes_in_plan_inputs(self):
        inputs = self.design.analysis['mixed_plan_inputs']
        stages = inputs['stages']
        self.assertEqual(inputs['input_rpm'], 3000)
        self.assertEqual(inputs['bore'], 6)
        first = stages[0]
        # Planetary stage 1: tooth plane from the sun, output seat from the
        # carrier flange, envelope across the whole housing (width 10, bore 6).
        self.assertEqual((first['z_min'], first['z_max']), (-6.6, 16.6))
        self.assertEqual((first['input_start'], first['input_end']), (0., 10.))
        self.assertEqual((first['output_start'], first['output_end']), (10.2, 13.2))
        pair = stages[2]
        # Real parallel pair: both axial seats are [0,10]; axes differ.
        self.assertEqual((pair['input_start'], pair['input_end']), (0., 10.))
        self.assertEqual((pair['output_start'], pair['output_end']), (0., 10.))
        self.assertAlmostEqual(pair['center_distance_mm'], 54., places=9)
        self.assertEqual(pair['link'], 'plain')
        self.assertEqual(pair['angle'], 90)
        self.assertEqual(stages[1]['spacing'], 29)

    def test_prefixes_names_and_mesh_registration(self):
        import re
        names = [p.name for p in self.design.parts]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, r'^S[1-4]_')
            self.assertEqual(len(re.findall(r'S[1-4]_', name)), 1, name)
        meshes = self.design.analysis['meshes']
        self.assertEqual(len(meshes), 7)
        for mesh in meshes:
            self.assertNotIn('forces', mesh)
            self.assertIsNone(mesh['torque_factor'])

    def test_apply_rates_refreshes_without_geometry(self):
        from mixed_train import apply_rates
        before = copy.deepcopy(self.design)
        clone = copy.deepcopy(self.design)
        clone.values['input_rpm'] = 0
        apply_rates(clone)
        rows = clone.analysis['kinematics']['stage_results']
        for row in rows:
            self.assertEqual(row['input_rpm'], 0.)
            self.assertEqual(row['output_rpm'], 0.)
            for value in row['rates_rpm'].values():
                self.assertEqual(value, 0.)
        # The kinematic ratio does not depend on the operating speed.
        self.assertTrue(isclose(clone.analysis['signed_ratio'], -1000 / 9,
                                rel_tol=1e-12))
        for port in [p.port for p in clone.parts if p.port]:
            self.assertEqual(port['rpm'], 0.)
            if 'orbital_rpm' in port:
                self.assertEqual(port['orbital_rpm'], 0.)
        # No geometry generation and no identity drift.
        self.assertEqual(len(clone.parts), len(before.parts))
        for original, updated in zip(before.parts, clone.parts):
            self.assertEqual(original.name, updated.name)
            self.assertEqual(original.z, updated.z)
            self.assertEqual(original.center, updated.center)
            self.assertEqual(original.outer, updated.outer)
        clone.values['input_rpm'] = -3000
        apply_rates(clone)
        rows = clone.analysis['kinematics']['stage_results']
        for row, want in zip(rows, (-900., -270., 90., 27.)):
            self.assertTrue(isclose(row['output_rpm'], want, abs_tol=1e-9), row)
        for original, updated in zip(before.parts, clone.parts, strict=True):
            for key in ('name', 'z', 'center', 'outer', 'holes', 'mesh', 'stations'):
                self.assertEqual(getattr(original, key), getattr(updated, key))
            self.assertEqual(original.port['pivot_xy'], updated.port['pivot_xy'])
            self.assertAlmostEqual(updated.port['rpm'], -original.port['rpm'], places=9)
            if 'orbital_rpm' in original.port:
                self.assertAlmostEqual(updated.port['orbital_rpm'],
                                       -original.port['orbital_rpm'], places=9)

    def test_zero_and_reverse_start(self):
        from mixed_train import generate, normalize
        for speed, output in ((0, 0), (-3000, 27)):
            design = generate({'stage_count': 4, 'input_rpm': speed, 'angle3': 90})
            self.assertAlmostEqual(design.analysis['output']['rpm'], output, places=9)
            self.assertAlmostEqual(design.analysis['signed_ratio'], -1000 / 9, places=9)

    def test_default_is_three_stages(self):
        from mixed_train import generate
        design = generate({})
        rows = design.analysis['kinematics']['stage_results']
        self.assertEqual(len(rows), 3)
        self.assertAlmostEqual(rows[-1]['output_rpm'], -90., places=9)

    def test_centre_distance_summary_has_one_value_per_stage(self):
        from engineering import report_text
        from mixed_train import generate
        design = generate({})
        label = 'Stage centre distances: '
        expected = [label + '30.000 / 30.000 / 54.000 mm']
        self.assertEqual([line for line in design.metrics if line.startswith(label)],
                         expected)
        self.assertEqual([line for line in report_text(design).splitlines()
                          if line.startswith(label)], expected)
        self.assertEqual([mesh['stage'] for mesh in design.analysis['meshes']],
                         [1, 1, 2, 2, 3])

    def test_single_stage_planetary(self):
        from mixed_train import generate, normalize
        design = generate(normalize({'stage_count': 1}))
        self.assertEqual(len(design.analysis['kinematics']['stage_results']), 1)
        self.assertAlmostEqual(design.analysis['kinematics']['stage_results'][0]
                               ['output_rpm'], 900., places=9)
        self.assertTrue(isclose(design.analysis['signed_ratio'], 10 / 3,
                                rel_tol=1e-12))
        shafts = [p for p in design.parts if p.port.get('member') in
                  ('input', 'intermediate', 'output')]
        self.assertEqual(len(shafts), 2)

    def test_stage_count_in_the_report_uses_the_singular_for_one_stage(self):
        from engineering import report_text
        from mixed_train import generate
        self.assertIn('1 mixed stage · ', report_text(generate({'stage_count': 1})))
        self.assertIn('3 mixed stages · ', report_text(generate({})))


if __name__ == '__main__':
    unittest.main()
