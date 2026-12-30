# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import unittest
from array import array
from dataclasses import replace

from geometry import Design, generate
from motion import build_plan, transform
from rust_geometry import call, pose_matrices


FRAME = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))


def port(origin, direction=(0, 0, 1), transverse=(1, 0, 0)):
    return dict(origin=origin, direction=direction, transverse=transverse,
                speed_sign=1, inside_mm=1, radius_mm=2)


def plan_for(motion, rpm):
    conical = dict(input=port((0, 0, -4)), output=port((4, 0, 0), (1, 0, 0), (0, 1, 0)),
                   bounds=((-4, -4, -4), (4, 4, 4)), signed_ratio=-3, angle=0, parts=[])
    harmonic = dict(input=port((0, 0, 0)), output=port((0, 0, 4)),
                    bounds=((-30, -30, 0), (30, 30, 4)), signed_ratio=-30, angle=90,
                    parts=[dict(frame=FRAME, motion=motion)])
    return call('stage_chain_plan', dict(stages=[conical, harmonic], input_rpm=rpm))


class StageFlexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.child = generate('harmonic', {'input_rpm': 1})
        cls.index = next(i for i, p in enumerate(cls.child.parts) if p.name.startswith('Flexspline'))

    def assertPoint(self, actual, expected):
        for value, reference in zip(actual, expected, strict=True):
            self.assertAlmostEqual(value, reference, places=7)

    def test_inclined_material_angles_are_continuous_through_stop_and_reverse(self):
        from copy import copy
        from motion import stage_flex_motion

        record = stage_flex_motion(self.child, self.index)
        self.assertIsNone(stage_flex_motion(self.child, 0 if self.index else 1))

        def display(rpm, previous=None, phase=0):
            result = plan_for(record, rpm)
            row = result['stages'][1]
            placed = row['parts'][0]['motion']
            self.assertEqual(result['signed_ratio'], 90)
            self.assertEqual((row['input_rpm'], row['output_rpm']), (-rpm/3, rpm/90))
            self.assertPoint(placed['flex']['frame'][3], (1, 0, 0))
            self.assertPoint(placed['flex']['frame'][1], (0, 0, 1))
            part = copy(self.child.parts[self.index])
            part.port = placed
            design = Design('stage_chain', {'input_rpm': rpm}, stages=[{}, {}])
            design.parts = [part]
            return build_plan(design, previous=previous, phase=phase)

        forward = display(900)
        phase = 1.125
        self.assertPoint(forward.deformation(0, phase)[:2], (phase/90, -phase/3))
        paused = display(0, forward, phase)
        self.assertEqual(paused.deformation(0, phase), forward.deformation(0, phase))
        self.assertEqual(paused.deformation(0, phase+1), paused.deformation(0, phase))
        reverse = display(-900, paused, phase)
        self.assertEqual(reverse.deformation(0, phase), paused.deformation(0, phase))
        self.assertPoint(reverse.deformation(0, phase+1)[:2], ((phase-1)/90, -(phase-1)/3))

    def test_coaxial_handle_tracks_roll_without_changing_original_handle(self):
        result = plan_for(None, 0)
        previous, row = result['stages']
        self.assertNotIn('roll_handle', previous)
        self.assertPoint(row['handle'], row['input']['origin'])
        self.assertPoint(row['roll_handle'], (row['input']['origin'][0], 0, 30))

    def test_flex_body_requires_positive_length_beyond_the_diaphragm(self):
        from motion import stage_flex_motion

        record = stage_flex_motion(self.child, self.index)
        a, b, rp, _, diaphragm = record['shape']
        record['shape'] = (a, b, rp, diaphragm, diaphragm)
        with self.assertRaisesRegex(ValueError, 'Invalid flex motion'):
            plan_for(record, 0)

    def test_scientific_notation_in_pose_rates_and_offsets(self):
        from math import cos, sin

        theta = .8 * 1e-6 + 5e-5
        axis = (-1., 0., 0.)
        pivot = (0., 0., 0.)
        poses = [dict(kind='rotation', rate=1e-6, offset=5e-5, axis=axis, pivot=pivot),
                 dict(kind='orbital3d', spin_rate=1e-6, spin_offset=5e-5,
                      orbit_rate=1e-6, orbit_offset=5e-5, axis=axis,
                      center=(0., 2., 0.), pivot=pivot)]
        rigid, orbital = pose_matrices(.8, poses)
        self.assertPoint(transform(rigid, (0, 1, 0)), (0, cos(theta), -sin(theta)))
        self.assertPoint(transform(orbital, (0, 2, 0)), (0, 2*cos(theta), -2*sin(theta)))

    def test_scientific_notation_in_tagged_stage_motion_rates(self):
        cases = [
            dict(kind='rigid', rate=1e-6, axis=(0, 0, 1), pivot=(0, 0, 0)),
            dict(kind='orbit', spin=1e-6, orbit=-5e-5, axis=(0, 0, 1),
                 center=(4, 0, 0), pivot=(0, 0, 0)),
            dict(kind='flex', material=1e-6, wave=5e-5, frame=FRAME, shape=(31, 29, 30, 25, 2)),
        ]
        for motion in cases:
            with self.subTest(kind=motion['kind']):
                placed = plan_for(motion, 900)['stages'][1]['parts'][0]['motion']
                self.assertAlmostEqual(placed['rpm'], -.0003, places=12)

    def test_inclined_orbit_uses_absolute_spin_and_transformed_center(self):
        motion = dict(kind='orbit', spin=-.5, orbit=.25, axis=(0, 0, 1),
                      center=(4, 0, 0), pivot=(0, 0, 0))
        row = plan_for(motion, 900)['stages'][1]
        from copy import copy
        part = copy(self.child.parts[self.index])
        part.port = row['parts'][0]['motion']
        design = Design('stage_chain', {'input_rpm': 900}, stages=[{}, {}])
        design.parts = [part]
        plan = build_plan(design)
        from math import pi
        pivot = row['input']['origin']
        self.assertPoint(transform(plan.matrix(0, 6*pi), (pivot[0], 0, 4)), (pivot[0], 4, 0))

    def test_exact_input_speed_reversal_preserves_wolfrom_pose_and_project_rpm(self):
        from geometry import defaults
        import stage_chain

        rpm = '1234.125000000000000001'
        stages = [dict(family=family, angle=roll, parameters=defaults(family))
                  for family, roll in [('worm', '-23.500000000000000001'), ('wolfrom', '401.125')]]
        stages[0]['parameters'].update(input_rpm=float(rpm), _decimal_inputs={'input_rpm': rpm})
        design = stage_chain.generate(stages)
        phase = .713
        forward = build_plan(design)
        reversed_design = stage_chain.with_input_rpm(design, '-' + rpm)
        reverse = build_plan(reversed_design, previous=forward, phase=phase)
        index = next(i for i, part in enumerate(design.parts) if part.name == 'S2_Ring_output')
        self.assertPoint(reverse.matrix(index, phase), forward.matrix(index, phase))
        self.assertPoint(reverse.matrix(index, phase + .427), forward.matrix(index, phase - .427))
        params = stage_chain.project(reversed_design)['stages'][0]['parameters']
        self.assertEqual(params['_decimal_inputs']['input_rpm'], '-' + rpm)

    def test_inclined_web_mesh_keeps_local_material_coordinates_and_world_vertices(self):
        from rust_surfaces import surface

        part = self.child.parts[self.index]
        wave = part.profile_metadata['wave_mapping']
        a, b = wave['ellipse_axes_mm']
        options = dict(triangle_limit=250000, compensated_sum=True,
                       wave=dict(a=a, b=b, rp=wave['pitch_radius_mm'], length=wave['body_length_mm'],
                                 diaphragm=wave['diaphragm_mm'], metadata=wave))
        frame = ((7, 11, 13), (0, 0, 1), (0, -1, 0), (1, 0, 0))
        _, local_pos, _, local_material = surface(part).web_mesh(**options)
        _, world_pos, _, world_material = surface(replace(part, frame=frame)).web_mesh(**options)
        local_pos, world_pos, local_material, world_material = (
            array('f', data) for data in (local_pos, world_pos, local_material, world_material))
        self.assertEqual(len(world_material), len(local_material))
        self.assertEqual(len(local_pos), len(world_pos))
        # A rigid turn may change the triangulator's cap traversal order. Check
        # each material record against its own vertex, independent of order.
        mapped = call('wave_map_batch', dict(a=a, b=b, rp=wave['pitch_radius_mm'],
                     points=[tuple(world_material[i:i+3]) for i in range(0, len(world_material), 3)]))
        for i, (x, y) in enumerate(mapped):
            self.assertAlmostEqual(world_pos[3*i+1], 11-y, delta=2e-5)
            self.assertAlmostEqual(world_pos[3*i+2], 13+x, delta=2e-5)
        self.assertAlmostEqual(min(world_pos[::3]), 7+min(local_pos[2::3]), delta=1e-5)
        self.assertAlmostEqual(max(world_pos[::3]), 7+max(local_pos[2::3]), delta=1e-5)

    def test_reverse_bevel_and_harmonic_generate_placed_bridge_packets(self):
        from pathlib import Path
        import sys
        from geometry import defaults

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'webapp'))
        try:
            from engine_bridge import Engine
        finally:
            sys.path.pop(0)
        stages = [
            dict(family='bevel', angle=0, parameters={**defaults('bevel'), 'io_scheme': 'reverse'}),
            dict(family='harmonic', angle=37, parameters=defaults('harmonic')),
        ]
        engine = Engine()
        packed = engine.stage_generate(dict(stages=stages))
        [index] = packed['motion']['deforming_indices']
        part = packed['parts'][index]
        self.assertIn('material', part['mesh'])
        # This construction's input travel is local −Z. Its positive angular
        # axis therefore maps to world −X even though shaft travel is +X.
        self.assertPoint(part['port']['flex']['frame'][3], (-1, 0, 0))
        self.assertEqual(part['port']['flex']['wave_rpm'], 3000)
        self.assertEqual(packed['analysis']['output']['rpm'], -100)

        phase = .825
        pose = engine.pose(dict(design_id=engine.design_id, phases=[phase]))
        initial = pose['frames'][0]['parts'][index]['deformation']
        engine.rates(dict(design_id=engine.design_id, phase=phase, rpm_patch={'input_rpm': 0}))
        stopped = engine.pose(dict(design_id=engine.design_id, phases=[phase, phase + 1]))
        self.assertEqual([frame['parts'][index]['deformation'] for frame in stopped['frames']],
                         [initial, initial])
        report = engine.interference(dict(design_id=engine.design_id,
                                          settings={'max_poses': 1, 'max_seconds': 1}))
        self.assertFalse(report['data']['coverage_complete'])
        self.assertIn('placed strain-wave', report['data']['issues'][0])
        self.assertEqual(report['data']['completed_poses'], 0)


if __name__ == '__main__':
    unittest.main()
