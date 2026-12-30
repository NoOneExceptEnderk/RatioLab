# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Numerical references for the two desktop mesh tools."""
from copy import deepcopy
from decimal import Decimal
import unittest

from geometry import generate
from interference import Settings, analyze
from motion import build_plan
from precise_numbers import from_text


class MeshChecks(unittest.TestCase):
    def test_inclusive_iso_limits_and_decimal_sides(self):
        from mesh_checks import iso_fit
        # H7 minus g6, h6, k6, p6, in µm. MISUMI US2010, p. 3540.
        bands = [
            (3, [[2, 18], [0, 16], [-6, 10], [-12, 4]]),
            (6, [[4, 24], [0, 20], [-9, 11], [-20, 0]]),
            (10, [[5, 29], [0, 24], [-10, 14], [-24, 0]]),
            (18, [[6, 35], [0, 29], [-12, 17], [-29, 0]]),
            (30, [[7, 41], [0, 34], [-15, 19], [-35, -1]]),
            (50, [[9, 50], [0, 41], [-18, 23], [-42, -1]]),
            (80, [[10, 59], [0, 49], [-21, 28], [-51, -2]]),
            (100, [[12, 69], [0, 57], [-25, 32], [-59, -2]]),
        ]
        lower = Decimal(1)
        for upper, ranges in bands:
            for value in (lower, Decimal(f'{upper-1}.9999999999999999'), Decimal(upper)):
                for fit, limits in zip(('H7/g6', 'H7/h6', 'H7/k6', 'H7/p6'), ranges):
                    with self.subTest(value=value, fit=fit):
                        result = iso_fit(value, fit)
                        self.assertEqual(result['clearance_um'], limits)
                        low, high = map(lambda x: Decimal(str(x)), result['bore_mm'])
                        small, large = map(lambda x: Decimal(str(x)), result['shaft_mm'])
                        self.assertEqual(low, value)
                        self.assertEqual([(low-large)*1000, (high-small)*1000], limits)
            lower = Decimal(f'{upper}.0000000000000001')
        for value in (lower, Decimal('0.99999999999999999'), Decimal('NaN'), None):
            self.assertIsNone(iso_fit(value, 'H7/h6'))
        self.assertIsNone(iso_fit(Decimal(6), 'H7/t6'))
        self.assertEqual(iso_fit(Decimal('7.999999999999999'), 'H7/k6')['shaft_mm'],
                         ['8.000999999999999', '8.009999999999999'])
        self.assertEqual(iso_fit(Decimal(8), 'H7/p6')['meaning'], 'Interference · zero possible')
        self.assertEqual(iso_fit(Decimal(3), 'H7/p6')['meaning'], 'Transition · zero possible')

    def test_authoritative_bore_source_and_intact_concentric_members_only(self):
        from mesh_checks import nominal_contact, iso_fit
        d = generate('parallel', dict(bore=from_text('6.0000000000000001'),
                                      output_bore=from_text('5.9999999999999999')))
        r = analyze(d, Settings(max_poses=1))
        pinion, wheel = r.rows[:2]
        self.assertEqual(iso_fit(nominal_contact(d, pinion), 'H7/h6')['bore_mm'],
                         ['6.0000000000000001', '6.0150000000000001'])
        self.assertEqual(iso_fit(nominal_contact(d, wheel), 'H7/h6')['clearance_um'], [0, 20])
        for kind in ('Separated', 'Intersection', 'Containment'):
            self.assertIsNone(nominal_contact(d, dict(pinion, kind=kind)))
        for change in (
            lambda x: x.parts[0].holes[0].pop(),
            lambda x: x.parts[2].outer.pop(),
            lambda x: setattr(x.parts[2], 'z', 10),
            lambda x: setattr(x.parts[0], 'center', (1e-10, 0)),
            lambda x: setattr(x.parts[2], 'axis_x', True),
            lambda x: x.parts[0].port.update(rpm=500.),
            lambda x: x.parts[0].port.update(member='B'),
            lambda x: setattr(x, 'stages', []),
            lambda x: x.values['_decimal_inputs'].update(bore='5'),
            lambda x: x.values['_decimal_inputs'].update(bore={'expression': ['add', 1, 5]}),
        ):
            other = deepcopy(d)
            change(other)
            self.assertIsNone(nominal_contact(other, pinion))

    def test_forecast_matches_both_endpoints_before_any_cap(self):
        from mesh_checks import required_poses
        plan = build_plan(generate('parallel'))
        for step, count in ((30, 37), (10, 109), (2, 541), (.1, 10801), (1.5, 721), (180, 7)):
            self.assertEqual(required_poses(plan, step), count)
        self.assertEqual(required_poses(build_plan(generate('parallel', {'wheel': 61})), 2), 10981)
        rack = generate('rack')
        self.assertEqual(required_poses(build_plan(rack), 30), analyze(rack).planned_poses)
        self.assertIsNone(required_poses(plan, 0))

    def test_priority_does_not_promote_expected_interfaces_over_actual_collisions(self):
        from mesh_checks import priority
        member = 'Same kinematic member · interface candidate'
        rows = [dict(kind=kind, expected=member) for kind in
                ('Separated', 'Boundary contact / unresolved', 'Containment', 'Intersection')]
        rows.insert(2, dict(kind='Boundary contact / unresolved', expected='Constructed gear mesh'))
        self.assertEqual(sorted(rows, key=priority), rows[::-1])
