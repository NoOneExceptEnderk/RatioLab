# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
from math import dist
import unittest

from rust_geometry import call
from stage_chain import generate
from test_stage_chain import stage


def anchored_shaft_stages(roll):
    frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))

    def row(bounds, ends, angle):
        def port(z):
            return dict(origin=(0, 0, z), direction=(0, 0, 1), transverse=(1, 0, 0),
                        speed_sign=1, radius_mm=5, inside_mm=.5)

        return dict(input=port(ends[0]), output=port(ends[1]), angle=angle,
                    signed_ratio=-2, bounds=bounds, parts=[dict(frame=frame, motion=None)])

    # The free shaft starts at Z=0 and reaches past Z=2. This upstream block
    # sits within the actual circular cross-section: hypot(3.1, 3.1) < 5.
    # Rolling the suffix or moving its face farther away cannot clear it.
    return [row(((3, 3, 1), (3.1, 3.1, 2)), (-2, 0), 0),
            row(((-2, -2, 0), (2, 2, 2)), (0, 2), roll)]


def scaled_shaft_stages():
    rows = anchored_shaft_stages(0)
    for row in rows:
        for role in ('input', 'output'):
            row[role]['radius_mm'] = 100
    rows[0]['output']['transverse'] = (1.000000004, 0, 0)
    rows[0]['bounds'] = ((100.0000001, -.01, 1), (100.0000002, .01, 2))
    return rows


def scaled_returning_seat_stages():
    anchor, turn = anchored_shaft_stages(0)
    _, last = anchored_shaft_stages(0)
    # Moving the returning seat down past the block would exceed the joint
    # extension budget; raising the first joint can clear it.
    anchor['bounds'] = ((350.0000001, -.01, -20_000), (350.0000002, .01, 1.8))
    turn.update(bounds=((-1, -1, 0), (251, 1, 2)), parts=[])
    turn['output'].update(origin=(250, 0, 0), direction=(0, 0, -1),
                          transverse=(1.000000004, 0, 0), radius_mm=100)
    last['parts'] = []
    last['input'].update(transverse=(.999999996, 0, 0), radius_mm=100)
    return [anchor, turn, last]


class StageShaftProjectionTests(unittest.TestCase):
    def test_face_to_worm_clears_the_wheel_through_a_full_roll(self):
        face = stage('face', '-23.500000000000000001', input_rpm=1234.125,
                     _decimal_inputs={'input_rpm': '1234.125000000000000001'})
        rolls = [*range(0, 361, 15), '401.125', '-318.875']
        for roll in rolls:
            with self.subTest(roll=roll):
                # In the worm frame the shaft lies at y=0, has radius <=5,
                # and the wheel's upper bound is at y=-6.276178309405161.
                chain = generate([face, stage('worm', roll)]).analysis['stage_chain']
                link, = chain['links']
                self.assertAlmostEqual(max(r for _, r in link['sections']), 5)
                self.assertAlmostEqual(dist(link['free_start'], link['free_end']), 14.25454084)

    def test_actual_anchored_obstruction_remains_rejected(self):
        for roll in (0, 45, '401.125', 180, 270, 360):
            with self.subTest(roll=roll), self.assertRaisesRegex(ValueError, 'stage 1 and shaft 1–2'):
                call('stage_chain_plan', dict(input_rpm=100, stages=anchored_shaft_stages(roll)))

    def test_allowed_transverse_scaling_does_not_hide_an_anchored_obstruction(self):
        # The emitted free span reaches X=100.0000004 on the +X side.
        with self.assertRaisesRegex(ValueError, 'stage 1 and shaft 1–2'):
            call('stage_chain_plan', dict(input_rpm=100, stages=scaled_shaft_stages()))

    def test_downstream_seat_uses_the_link_basis_at_the_returning_end(self):
        # Initially the free span ends at Z=1.8, while the seat reaches
        # Z=1.3 with the wider emitted basis and intersects the upstream
        # block. Moving the first joint up must clear the seat.
        result = call('stage_chain_plan', dict(input_rpm=100, stages=scaled_returning_seat_stages()))
        origin, _, _, axis = result['links'][1]['frame']
        tip_z = origin[2] + axis[2] * result['links'][1]['length_mm']
        self.assertGreaterEqual(tip_z, 1.8)
