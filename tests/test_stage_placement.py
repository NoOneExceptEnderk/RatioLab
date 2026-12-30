# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
from math import dist
import pickle
import unittest

from geometry import circle_info, generate
from motion import IDENTITY, build_plan, frame_matrix, transform, transform_points
from selected_export import subset
from solid_geometry import points
from stage_chain import generate as generate_chain, with_input_rpm
from test_stage_chain import stage


def _stretch(point, stretch):
    origin, direction = stretch['origin'], stretch['direction']
    axial = sum((p - o) * u for p, o, u in zip(point, origin, direction))
    fraction = min(1., max(0., axial / stretch['span']))
    return tuple(p + u * stretch['delta'] * fraction for p, u in zip(point, direction))


def _shaft_sections(part):
    if part.stations:
        return [(s['z'], circle_info(s['outer'])[2]) for s in part.stations]
    radius = circle_info(part.outer)[2]
    return [(0, radius), (part.width, radius)]


class StagePlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stages = [
            stage('planetary', module=3, input_rpm=-1200),
            stage('bevel', 27),
            stage('bevel', 85),
            stage('parallel', module=1),
        ]
        cls.before = generate_chain(cls.stages)

    def test_folded_roll_matches_regenerated_world_placement_after_motion(self):
        from stage_placement import preview

        # The exact angle is equivalent to 185.125°, but its float rounds
        # away that fractional roll. Edit S4; the planner must also move S3.
        angle = '360000000000000000185.125'
        after = generate_chain([*self.stages[:-1], dict(self.stages[-1], angle='185.125')])
        before = self.before
        old_chain, new_chain = (d.analysis['stage_chain'] for d in (before, after))
        snapshot = pickle.dumps(before)
        result = preview(before, 3, angle)
        self.assertEqual(pickle.dumps(before), snapshot)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(set(result), {'matrices', 'stretches'})
        self.assertEqual(len(result['matrices']), len(before.parts))
        self.assertTrue(all(len(m) == 16 for m in result['matrices']))
        self.assertGreater(dist(old_chain['stages'][2]['frame'][0],
                                new_chain['stages'][2]['frame'][0]), 40)
        self.assertAlmostEqual(old_chain['links'][2]['direction'][2], -0.9961946980917455)

        phase = 2.37
        old_motion, new_motion = map(build_plan, (before, after))
        stretches = {s['index']: s for s in result['stretches']}
        old_links = {link['part_index']: link for link in old_chain['links']}
        new_links = {link['part_index']: link for link in new_chain['links']}
        self.assertEqual(list(stretches), list(old_links)[1:])

        def display(part, samples, motion, index):
            return transform_points(motion.matrix(index, phase), points(part, samples))

        for i, (old, new, matrix) in enumerate(zip(before.parts, after.parts,
                                                   result['matrices'], strict=True)):
            with self.subTest(part=old.name):
                self.assertEqual(old.name, new.name)
                if i not in old_links:
                    old_samples = new_samples = [[0, 0, 0, 0], [1, 0, 0, 0],
                                                 [0, 1, 0, 0], [0, 0, 1, 0]]
                else:
                    old_link, new_link = old_links[i], new_links[i]
                    old_sections, new_sections = map(_shaft_sections, (old, new))
                    self.assertEqual([r for _, r in old_sections], [r for _, r in new_sections])
                    if i in stretches:
                        stretch = stretches[i]
                        self.assertEqual(stretch['origin'], old_link['free_start'])
                        self.assertEqual(stretch['direction'], old_link['direction'])
                        self.assertAlmostEqual(stretch['span'], dist(old_link['free_start'],
                                                                    old_link['free_end']))
                        self.assertAlmostEqual(stretch['delta'], new_link['length_mm'] - old_link['length_mm'])
                        self.assertLess(stretch['delta'], -40.)
                        self.assertNotEqual(old_sections[0][1], old_sections[-1][1])
                    # Check both ends, mating faces and the midpoint of each
                    # span at the center and opposite rim points.
                    def samples(sections):
                        midpoints = [((z0 + z1) / 2, (r0 + r1) / 2)
                                     for (z0, r0), (z1, r1) in zip(sections, sections[1:])]
                        return [[x, 0, z, 0] for z, r in [*sections, *midpoints]
                                for x in (0, r, -r)]

                    old_samples, new_samples = (
                        samples(sections) for sections in (old_sections, new_sections)
                    )

                presented = display(old, old_samples, old_motion, i)
                if i in stretches:
                    presented = [_stretch(p, stretches[i]) for p in presented]
                actual = transform_points(matrix, presented)
                expected = display(new, new_samples, new_motion, i)
                for p, q in zip(actual, expected, strict=True):
                    self.assertLess(dist(p, q), 1e-8, (p, q))

    def test_unchanged_roll_has_identity_matrices_and_no_stretches(self):
        from stage_placement import preview

        expected = dict(matrices=[list(IDENTITY)] * len(self.before.parts), stretches=[])
        self.assertEqual(preview(self.before, 2, 85), expected)
        self.assertEqual(preview(self.before, 2, '445'), expected)

    def test_global_rotation_does_not_report_packing_roundoff_as_a_stretch(self):
        from stage_placement import preview

        result = preview(self.before, 0, '-40.75')
        self.assertNotEqual(result['matrices'][0], list(IDENTITY))
        self.assertEqual(result['stretches'], [])

    def test_placement_matches_regenerated_flex_after_reversing_speed(self):
        from stage_placement import preview
        from wave_geometry import map_point

        rows = [stage('bevel', 11, input_rpm=900), stage('harmonic', 37)]
        original = generate_chain(rows)
        old = with_input_rpm(original, -900)
        new = with_input_rpm(generate_chain([rows[0], dict(rows[1], angle='-28.75')]), -900)
        before = build_plan(old, build_plan(original), phase=1.6)
        released = build_plan(new, before, phase=2.1)
        i, = before.flex
        self.assertNotEqual(before.coordinate_offsets[i, 'wave'], 0)

        def display(design, motion):
            flex, wave, a, b, rp, *_ = motion.deformation(i, 2.37)
            x, y = map_point(.61, .8, .91, a, b, rp, flex, wave)
            return transform(frame_matrix(design.parts[i].port['flex']['frame']), (x, y, 3.2))

        shown = transform(preview(old, 1, '-28.75')['matrices'][i], display(old, before))
        self.assertLess(dist(shown, display(new, released)), 1e-8)

    def test_invalid_layout_position_and_angle_raise_value_error(self):
        from stage_placement import preview

        for design in (None, generate('planetary', {}), subset(self.before, [0])):
            with self.assertRaisesRegex(ValueError, 'complete ordered transmission'):
                preview(design, 0, 0)
        for index in (-1, 4, True):
            with self.assertRaisesRegex(ValueError, 'stage position'):
                preview(self.before, index, 0)
        for angle in ('12 degrees', 'Infinity', True, float('nan'), {'exact': '12'}):
            with self.assertRaisesRegex(ValueError, 'Stage angle'):
                preview(self.before, 0, angle)
