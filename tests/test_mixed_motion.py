# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed multistage motion and stage explosion (R3 + integration brief 4b).

Exercises the real mixed_train.generate design through build_plan and
update_operating_rates: satellites orbiting the displaced stage axes, zero
and reverse operating speeds, pose continuity across speed-only rebuilds and
grouped whole-stage explosion using the built kernel.
"""
import unittest
from math import cos, isclose, sin


def _example(**extra):
    """The approved P/P/pair/P example (4 stages, 90 degree pair axis).

    Default stage_count is 3, so the approved 3000 -> 900 -> 270 -> -90 -> -27
    cascade is requested explicitly.
    """
    from mixed_train import generate, normalize
    values = normalize({'stage_count': 4, 'angle3': 90, **extra})
    return generate(values)


def _retarget(design, rpm):
    """Speed-only operating update through the shared motion entry point."""
    from motion import update_operating_rates
    return update_operating_rates(design, dict(design.values, input_rpm=rpm))


def _rotate(point, pivot, angle):
    x, y = point[0] - pivot[0], point[1] - pivot[1]
    c, s = cos(angle), sin(angle)
    return (pivot[0] + x * c - y * s, pivot[1] + x * s + y * c)


def _planets(design):
    return [i for i, p in enumerate(design.parts)
            if p.port and 'orbital_rpm' in p.port]


def _require_adapter_ports(test, design):
    """The acceptance contract: every part is stage-tagged and every driven
    port carries its absolute pivot; satellites carry orbital_rpm."""
    planets = _planets(design)
    test.assertTrue(
        planets,
        'adapter regression: no part carries an orbital_rpm port; '
        'mixed_train._place is not assigning planet ports')
    missing_pivot = [p.name for p in design.parts
                     if p.port and 'rpm' in p.port and 'pivot_xy' not in p.port]
    test.assertEqual(missing_pivot, [],
                     'adapter regression: driven ports without pivot_xy')
    missing_stage = [p.name for p in design.parts
                     if not (p.port or {}).get('stage')]
    test.assertEqual(missing_stage, [],
                     'adapter regression: parts without a stage port')
    return planets


class MixedDispatchTests(unittest.TestCase):
    """Mixed is handled before the TRIPLES and legacy planetary dispatch."""

    @classmethod
    def setUpClass(cls):
        cls.design = _example()

    def test_orbital_poses_carry_pivot_xy_and_both_rates(self):
        from motion import _KernelPose, build_plan
        planets = _require_adapter_ports(self, self.design)
        plan = build_plan(self.design)
        stages = self.design.analysis['kinematics']['stage_results']
        ref = plan.reference_rpm
        self.assertTrue(isclose(ref, 3000., abs_tol=1e-9))
        for i in planets:
            part = self.design.parts[i]
            pose = plan.poses[i]
            self.assertIsInstance(pose, _KernelPose)
            parameters = pose.parameters
            self.assertEqual(parameters['kind'], 'orbital')
            stage = part.port['stage']
            origin = tuple(stages[stage - 1]['origin_xy'])
            self.assertEqual(tuple(parameters['pivot_xy']), origin)
            self.assertEqual(tuple(parameters['center']), tuple(part.center))
            self.assertTrue(isclose(parameters['spin_rate'],
                                    part.port['rpm'] / ref, rel_tol=1e-12))
            self.assertTrue(isclose(parameters['orbit_rate'],
                                    part.port['orbital_rpm'] / ref, rel_tol=1e-12))
            self.assertIn('spin_offset', parameters)
            self.assertIn('orbit_offset', parameters)
            # Both rates are recorded for the interference period.
            self.assertEqual(len(plan.rates[i]), 2)
        # Rigid members spin about their own absolute world pivot.
        sun = next(p for p in self.design.parts if p.port.get('member') == 'sun')
        index = self.design.parts.index(sun)
        self.assertEqual(plan.poses[index].parameters['kind'], 'rotation')
        self.assertEqual(tuple(plan.poses[index].parameters['pivot']),
                         (*sun.port['pivot_xy'], 0.))

    def test_satellites_orbit_the_shifted_stage_axis(self):
        from motion import build_plan, transform
        planets = _require_adapter_ports(self, self.design)
        plan = build_plan(self.design)
        stages = self.design.analysis['kinematics']['stage_results']
        phase = 1.3
        displaced = 0
        for i in planets:
            part = self.design.parts[i]
            origin = tuple(stages[part.port['stage'] - 1]['origin_xy'])
            rate = part.port['orbital_rpm'] / plan.reference_rpm
            expected = _rotate(part.center, origin, rate * phase)
            point = transform(plan.matrix(i, phase), (*part.center, part.z))
            self.assertTrue(isclose(point[0], expected[0], abs_tol=1e-9), part.name)
            self.assertTrue(isclose(point[1], expected[1], abs_tol=1e-9), part.name)
            self.assertTrue(isclose(point[2], part.z, abs_tol=1e-9), part.name)
            # Centers away from the stage axis really travel around it.
            moved = sum((point[k] - part.center[k]) ** 2 for k in (0, 1))
            self.assertGreater(moved, 1e-6, part.name)
            if any(abs(q) > 1e-9 for q in origin):
                displaced += 1
        # The 90 degree pair axis displaces the later stage origins.
        self.assertGreater(displaced, 0)
        self.assertTrue(any(abs(q) > 1e-9 for row in stages for q in row['origin_xy']))

    def test_pose_continuity_across_zero_and_reverse(self):
        from motion import build_plan
        design = self.design
        phase = 7.8
        plan = build_plan(design)
        for speed in (0, -3000, 0):
            design = _retarget(design, speed)
            rebuilt = build_plan(design, previous=plan, phase=phase)
            for i in range(len(design.parts)):
                for a, b in zip(plan.matrix(i, phase),
                                rebuilt.matrix(i, phase), strict=True):
                    self.assertTrue(isclose(a, b, abs_tol=1e-9), (i, a, b))
            if speed == 0:
                for part in design.parts:
                    if part.port and 'rpm' in part.port:
                        self.assertEqual(part.port['rpm'], 0., part.name)
                        if 'orbital_rpm' in part.port:
                            self.assertEqual(part.port['orbital_rpm'], 0.,
                                             part.name)
            plan = rebuilt
        for row in design.analysis['kinematics']['stage_results']:
            self.assertEqual(row['output_rpm'], 0.)
        # Reverse propagation of the approved example: every stage rate
        # flips sign with the input; the planet spin stays distinct from
        # its orbital (carrier) rate.
        design = _retarget(design, -3000)
        rows = design.analysis['kinematics']['stage_results']
        for row, want in zip(rows, (-900., -270., 90., 27.), strict=True):
            self.assertTrue(isclose(row['output_rpm'], want, abs_tol=1e-9), row)
        for part in design.parts:
            if part.port and part.port.get('member') == 'planet':
                self.assertFalse(isclose(part.port['rpm'],
                                         part.port['orbital_rpm'], abs_tol=1e-9))

    def test_power_summary_follows_the_shared_update(self):
        design = _retarget(self.design, 1500)
        analysis = design.analysis
        self.assertTrue(isclose(analysis['input']['rpm'], 1500, rel_tol=1e-12))
        self.assertTrue(isclose(analysis['output']['rpm'],
                                1500 / analysis['signed_ratio'], rel_tol=1e-9))

    def test_rate_change_updates_plan_inputs_only_in_the_result(self):
        from copy import deepcopy
        original_inputs = deepcopy(self.design.analysis['mixed_plan_inputs'])
        original_values = deepcopy(self.design.values)
        updated = _retarget(self.design, -250)
        stopped = _retarget(updated, 0)
        for design, rpm in ((updated, -250), (stopped, 0)):
            with self.subTest(rpm=rpm):
                analysis = design.analysis
                self.assertEqual(analysis['mixed_plan_inputs'],
                                 dict(original_inputs, input_rpm=rpm))
                self.assertEqual(analysis['kinematics']['stage_results'][0]['input_rpm'],
                                 rpm)
        self.assertEqual(self.design.analysis['mixed_plan_inputs'], original_inputs)
        self.assertEqual(self.design.values, original_values)

    def test_geometry_change_is_rejected_for_speed_only_update(self):
        from motion import update_operating_rates
        with self.assertRaises(ValueError):
            update_operating_rates(self.design, dict(self.design.values, sun1=24))

    def test_same_geometry_accepts_speed_edits(self):
        from motion import same_geometry
        self.assertTrue(same_geometry(self.design, 'planetary',
                                      dict(self.design.values, input_rpm=-750)))
        self.assertFalse(same_geometry(self.design, 'planetary',
                                       dict(self.design.values, bore=8)))


class MixedExplosionTests(unittest.TestCase):
    def test_stages_translate_as_strictly_increasing_groups(self):
        from component_geometry import preview_explosion_layout
        from rust_surfaces import surface
        design = _example()
        _require_adapter_ports(self, design)
        boxes = [surface(p).call('solid_bounds') for p in design.parts]
        offsets, minimum, views = preview_explosion_layout(design, boxes)
        self.assertEqual(minimum, 0.)
        self.assertEqual(views, (0, 1, 2, 3))
        self.assertEqual(len(offsets), len(design.parts))
        groups = {}
        for part, offset in zip(design.parts, offsets, strict=True):
            x, y, z = offset
            self.assertTrue(isclose(x, 0., abs_tol=1e-12))
            self.assertTrue(isclose(y, 0., abs_tol=1e-12))
            stage = part.port['stage']
            self.assertEqual(groups.setdefault(stage, z), z)
        stages = sorted(groups)
        self.assertEqual(stages, list(range(1, design.values['stage_count'] + 1)))
        for low, high in zip(stages[:-1], stages[1:], strict=True):
            self.assertLess(groups[low], groups[high])

    def test_single_stage_mixed_has_no_artificial_gap(self):
        from component_geometry import preview_explosion_layout
        from rust_surfaces import surface
        design = _example(stage_count=1)
        boxes = [surface(p).call('solid_bounds') for p in design.parts]
        offsets, minimum, _ = preview_explosion_layout(design, boxes)
        self.assertEqual(minimum, 0.)
        for offset in offsets:
            self.assertEqual(offset, (0., 0., 0.))


class LegacyPathsTests(unittest.TestCase):
    """The legacy explosion path stays untouched for other variants."""

    def test_ordinary_planetary_is_not_grouped_as_mixed(self):
        from component_geometry import preview_explosion_layout
        from geometry import Design
        # Disjoint boxes take the legacy minimum=0 route without surfaces.
        design = Design('planetary', {'variant': 'two_stage'})
        design.parts = []
        boxes = [((0., 0., 0.), (10., 10., 10.)),
                 ((0., 0., 30.), (10., 10., 40.)),
                 ((0., 0., 60.), (10., 10., 70.))]
        offsets, minimum, views = preview_explosion_layout(design, boxes)
        self.assertEqual(minimum, 0.)
        self.assertEqual(offsets, ((0., 0., 0.),) * 3)
        self.assertEqual(views, (0, 1, 2, 3))


if __name__ == '__main__':
    unittest.main()
