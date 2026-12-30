# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import stage_chain as chain
from test_stage_chain import stage


class RigidStageTests(unittest.TestCase):
    def test_face_reverse_uses_backing_bore_and_preserves_signed_offset(self):
        for scheme, expect_ratio, sign in [('forward', 3, -1), ('reverse', 1/3, 1)]:
            with self.subTest(scheme=scheme):
                design = chain.generate([stage('face', offset=-10, width=3, io_scheme=scheme)])
                row, = design.analysis['stage_chain']['stages']
                self.assertAlmostEqual(row['signed_ratio'], expect_ratio)
                self.assertEqual([row[k]['speed_sign'] for k in ('input', 'output')], [sign, sign])
                wheel = row['output' if scheme == 'forward' else 'input']
                pinion = row['input' if scheme == 'forward' else 'output']
                self.assertAlmostEqual(pinion['origin'][1] - wheel['origin'][1], -10)
                self.assertAlmostEqual(wheel['inside_mm'], 6)
                self.assertAlmostEqual(wheel['radius_mm'], 5)
                self.assertAlmostEqual(pinion['radius_mm'], 3)

    def test_both_worm_types_keep_handed_ratio_and_true_bores(self):
        for variant, hand, expected in [('za', 1, 50), ('zi', -1, -50)]:
            with self.subTest(variant=variant):
                design = chain.generate([stage('worm', variant=variant, worm_hand=hand,
                                               bore=5, wheel_bore=8)])
                row, = design.analysis['stage_chain']['stages']
                self.assertEqual(row['output_rpm'], expected)
                self.assertEqual([row[k]['radius_mm'] for k in ('input', 'output')], [2.5, 4])
                self.assertAlmostEqual(row['output']['origin'][1] - row['input']['origin'][1], -40)

    def test_reversed_parallel_flange_seats_in_an_inclined_train(self):
        base = [stage('bevel', 37, input_rpm=1200), stage('parallel', 31, io_scheme='reverse'),
                stage('planetary')]
        design = chain.generate(base)
        data = design.analysis['stage_chain']
        self.assertEqual([q['output_rpm'] for q in data['stages']], [-600, -1800, 450])
        self.assertEqual(data['stages'][1]['input_rpm'], 600)
        from solid_geometry import point
        for link, role, face_z in [(data['links'][0], 'input', 1), (data['links'][1], 'output', 0)]:
            seat = next(p for p in design.parts if p.name == f'S2_Chain_{role}_adapter')
            face = point(seat, (0, 0), face_z * seat.width, 0)
            self.assertLess(dist(face, data['stages'][1][role]['origin']), 1e-8)
            self.assertLess(dist(face, link['free_end' if role == 'input' else 'free_start']), 1e-8)
        stopped = chain.with_input_rpm(design, 0)
        self.assertEqual(stopped.analysis['signed_ratio'], design.analysis['signed_ratio'])
        self.assertEqual(stopped.analysis['output']['rpm'], 0)
        reordered = chain.generate(chain.move(base, 1, 0))
        self.assertEqual(reordered.analysis['output']['rpm'], 450)

    def test_internal_ring_has_a_moving_adapter_and_real_export_geometry(self):
        from bom import build, presentation
        from cad_export import write
        from geometry_quality import representation, with_quality
        from motion import build_plan
        from stl_export import write_stl
        for scheme, rpm in [('forward', 500), ('reverse', 4500)]:
            with self.subTest(scheme=scheme):
                design = chain.generate([stage('internal', io_scheme=scheme)])
                side = 'output' if scheme == 'forward' else 'input'
                adapter = f'S1_Chain_{side}_adapter'
                self.assertEqual(design.analysis['output']['rpm'], rpm)
                motion = build_plan(design)
                self.assertTrue(all(i in motion.poses for i, p in enumerate(design.parts)
                                    if p.name in ('S1_Ring_output', adapter)))
                self.assertTrue(any(adapter in row['positions'] for row in build(design)['rows']))
                with TemporaryDirectory() as directory:
                    part = next(p for p in representation(with_quality(design, {'export_mm': .01}), 'export').parts
                                if p.name == adapter)
                    step = Path(directory) / 'adapter.step'
                    write(step, [part])
                    self.assertEqual(step.read_text().count('=MANIFOLD_SOLID_BREP('), 1)
                    stl = write_stl(Path(directory) / 'adapter.stl', [part])
                    self.assertGreater(stl.stat().st_size, 84)
                self.assertTrue(any(row['kind'] == 'stage_adapter' and 'through' in row['dimensions']
                                    for row in presentation(design)['rows']))

    def test_alternate_planetary_retains_moving_ring_and_carrier(self):
        for scheme, expected in [('sun_ring_carrier', -3), ('ring_sun_carrier', -1/3),
                                 ('carrier_sun_ring', .25), ('carrier_ring_sun', .75),
                                 ('ring_carrier_sun', 4/3)]:
            with self.subTest(scheme=scheme):
                design = chain.generate([stage('planetary', io_scheme=scheme, input_rpm=1200)])
                self.assertAlmostEqual(design.analysis['signed_ratio'], expected)
                roles = {p.port['role']: p.port['member'] for p in design.parts if 'Chain_' in p.name}
                self.assertEqual((roles['input'], roles['output']), tuple(scheme.split('_')[:2]))
                for part in design.parts:
                    if part.name in ('S1_Ring', 'S1_PlanetCarrier_lower', 'S1_Sun'):
                        member = part.port['member']
                        self.assertEqual(part.port['role'] == 'fixed', member == scheme.split('_')[2])
                        self.assertEqual(part.port['rpm'] == 0, member == scheme.split('_')[2])

    def test_internal_ring_neck_clears_catalog_pinion_bearing_block(self):
        from collision_geometry import Surface
        from stl_export import triangles
        for scheme in ('forward', 'reverse'):
            with self.subTest(scheme=scheme):
                settings = dict(module=1.5, bearing_mode='shaft', bearing='6201', io_scheme=scheme)
                design = chain.generate([stage('internal', **settings)])
                parts = {p.name: p for p in design.parts}
                neck = parts['S1_Interface_B_Hub']
                self.assertGreater(neck.holes[0].radius, 52)
                witness = (51.7, 0, 14)
                self.assertTrue(Surface(triangles(parts['S1_BearingBlock_A_upper'])).contains(witness, 1e-5))
                self.assertFalse(Surface(triangles(neck)).contains(witness, 1e-5))
                with self.assertRaisesRegex(ValueError, 'bearing|BearingBlock'):
                    chain.generate([stage('internal', **dict(settings, module=1.2, rim=3))])
                with self.assertRaisesRegex(ValueError, 'mounting holes.*neck wall'):
                    chain.generate([stage('internal', **dict(settings, module=1.49, construction_preset='drilled'))])

    def test_drilled_internal_mount_keeps_the_ring_bolt_pattern_open(self):
        from collision_geometry import Surface
        from geometry import circle_info
        from solid_geometry import point
        from stl_export import triangles
        for scheme, role in [('forward', 'output'), ('reverse', 'input')]:
            with self.subTest(scheme=scheme):
                design = chain.generate([stage('internal', construction_preset='drilled', io_scheme=scheme)])
                parts = {p.name: p for p in design.parts}
                holes = parts['S1_Ring_output'].holes[1:]
                self.assertEqual(len(holes), 6)
                self.assertAlmostEqual(circle_info(holes[0])[0], 70.98032359)
                for name in ['Interface_B_Hub', 'Interface_B_Flange', f'Chain_{role}_adapter']:
                    p = parts[f'S1_{name}']
                    self.assertEqual(p.holes[1:], holes, p.name)
                    solid = Surface(triangles(p))
                    for hole in holes:
                        x, y, _ = circle_info(hole)
                        self.assertFalse(solid.contains(point(p, (x, y), p.width/2, 0), 1e-5))

    def test_catalog_bom_counts_each_stage_and_separates_skus(self):
        from bom import presentation
        from selected_export import subset
        design = chain.generate([
            stage('wolfrom', compound_bushing='GSM-0608-04'),
            stage('cycloidal', ring_roller_bearing='682'),
            stage('wolfrom', compound_bushing='GSM-0608-06'),
            stage('wolfrom', compound_bushing='GSM-0608-04'),
        ])
        rows = {r['code']: r for r in presentation(design)['rows'] if r['code']}
        for code, count, basis in [
            ('igus GSM-0608-04', 12, 'Stage 1: 6 + Stage 4: 6 = 12'),
            ('NSK 682', 16, 'Stage 2: 16'),
            ('igus GSM-0608-06', 6, 'Stage 3: 6'),
        ]:
            with self.subTest(code=code):
                self.assertEqual(rows[code]['quantity'], count)
                self.assertEqual(rows[code]['count_basis'], basis)
        index = rows['igus GSM-0608-06']['indices'][0]
        selected, = presentation(subset(design, [index]))['rows']
        self.assertEqual(selected['count_basis'], 'Stage 3: 1')

    def test_stage_summary_is_geometry_only_and_json_safe(self):
        design = chain.generate([stage('internal'), stage('worm')])
        first, second = [row['summary'] for row in design.analysis['stage_parameters']]
        json.dumps((first, second), allow_nan=False)
        self.assertAlmostEqual(first['meshes'][0]['center_distance_mm'], 44)
        self.assertNotIn('forces', first['meshes'][0])
        self.assertAlmostEqual(second['center_distance_mm'], 40)
        self.assertTrue(first['metrics'])
        self.assertFalse(any('Nominal output' in text for text in second['metrics']))

    def test_connections_without_a_determined_rotary_output_are_rejected(self):
        for candidate, reason in [
            (stage('differential'), 'moving'),
            (stage('differential', configuration='classic'), 'two side'),
            (stage('rack'), 'finite'),
            (stage('worm', io_scheme='reverse'), 'worm input'),
            (stage('face', output_bore=0), 'circular bore'),
            (stage('parallel', input_shaft_profile='d_shaft'), 'circular shaft'),
        ]:
            with self.subTest(candidate=candidate), self.assertRaisesRegex(ValueError, reason):
                chain.generate([candidate])
