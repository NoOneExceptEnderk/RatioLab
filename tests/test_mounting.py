# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Regressioni per adattatori fisici, ruoli e collegamenti fra stadi."""
import unittest, json
from math import hypot
from geometry import generate, VARIANTS
from kinematics import TRIPLES, PAIRS, options, default
from solid_geometry import signature
from bom import part_info, build

class MountingTests(unittest.TestCase):

    def test_three_member_alternatives_have_connected_closed_interfaces(self):
        for f in TRIPLES:
            for scheme in options(f):
                if scheme == default(f):
                    continue
                with self.subTest(family=f, scheme=scheme):
                    d = generate(f, {'io_scheme': scheme})
                    if f == 'cycloidal' and scheme in ('eccentric_ring_output', 'output_ring_eccentric'):
                        # The solid ring itself is the output. Support and frame
                        # attachment belong to CAD, not to generated adapters.
                        self.assertNotIn('mount_interfaces', d.analysis)
                        self.assertFalse(any(p.name.startswith('Attachment_') for p in d.parts))
                        parts = {p.name: p for p in d.parts}
                        roles = dict(zip(scheme.split('_'), ('input', 'output', 'fixed')))
                        rates = d.analysis['kinematics']['stage_results'][0]['rates_rpm']
                        for member, name in (('ring', 'Ring_pin_carrier'), ('output', 'Flange_pincarrier'),
                                             ('eccentric', 'Shaft_eccentric')):
                            part = parts[name]
                            self.assertGreater(signature(part)['volume_mm3'], 0)
                            self.assertEqual(part.port['member'], member)
                            self.assertEqual(part.port['role'], roles[member])
                            self.assertEqual(part.port['rpm'], rates[member])
                        self.assertEqual(rates[scheme.split('_')[2]], 0)
                        continue
                    records = d.analysis['mount_interfaces']
                    self.assertEqual(len(records), 3)
                    self.assertEqual({r['role'] for r in records}, {'input', 'output', 'fixed'})
                    byname = {p.name: p for p in d.parts}
                    for r in records:
                        self.assertIn(r['anchor'], set(byname))
                        if not r['parts']:
                            self.assertEqual(f,'cycloidal')
                            self.assertFalse(r['generated_geometry'])
                            self.assertEqual(byname[r['anchor']].port['role'],r['role'])
                        for n in r['parts']:
                            p = byname[n]
                            self.assertGreater(signature(p)['volume_mm3'], 0)
                            self.assertEqual(p.port['role'], r['role'])
                            self.assertEqual(p.port['rpm'], d.analysis['kinematics']['stage_results'][0]['rates_rpm'][r['member']])
                        if r['role'] == 'fixed' and r['parts']:
                            self.assertEqual(byname[r['parts'][-1]].port['rpm'], 0)

    def test_swap_changes_real_mounting_patterns_and_bom(self):
        a = generate('planetary', {'io_scheme': 'ring_carrier_sun'})
        b = generate('planetary', {'io_scheme': 'carrier_ring_sun'})
        for member in ('ring', 'carrier'):
            pa = next((p for p in a.parts if p.name == f'S1_Attachment_{member}_Flange'))
            pb = next((p for p in b.parts if p.name == pa.name))
            self.assertNotEqual(len(pa.holes), len(pb.holes))
            self.assertNotEqual(part_info(pa)['code'], part_info(pb)['code'])
        self.assertFalse(any(('Retainer_ring' in p.name or 'TieRod_ring' in p.name for p in a.parts)))

    def test_all_planetary_interstage_connections(self):
        for s1 in options('planetary'):
            for s2 in options('planetary'):
                if s1 == s2 == default('planetary'):
                    continue
                d = generate('planetary', {'variant': 'two_stage_double', 'io_scheme': s1, 'io_scheme2': s2})
                link = d.analysis['interstage_mounting']
                self.assertEqual(link['from_member'], s1.split('_')[1])
                self.assertEqual(link['to_member'], s2.split('_')[0])
                bridge = next((p for p in d.parts if p.name == link['bridge']))
                self.assertGreater(signature(bridge)['volume_mm3'], 0)
                q1, q2 = d.analysis['kinematics']['stage_results']
                self.assertAlmostEqual(bridge.port['rpm'], q2['rates_rpm'][q2['input']])
                gears1 = [p for p in d.parts if p.role == 'gear' and p.name.startswith('S1_')]
                gears2 = [p for p in d.parts if p.role == 'gear' and p.name.startswith('S2_')]
                self.assertGreater(bridge.z, max((p.z + p.width for p in gears1)))
                self.assertLess(bridge.z + bridge.width, min((p.z for p in gears2)))

    def test_reverse_axes_and_differential_ports(self):
        # These families generate adapters; bevel/face/hypoid expose CAD ports.
        for f in ('parallel', 'internal'):
            scheme = next((s for s in options(f) if s != default(f)))
            d = generate(f, {'io_scheme': scheme})
            records = d.analysis['mount_interfaces']
            self.assertTrue(records)
            self.assertEqual({r['role'] for r in records}, {'input', 'output'})
            names = {p.name for p in d.parts}
            for r in records:
                self.assertIn(r['anchor'], names)
                for name in r['parts']:
                    self.assertGreater(signature(next((p for p in d.parts if p.name == name)))['volume_mm3'], 0)
            cfg = json.loads(json.dumps(d.values))
            self.assertEqual(generate(f, cfg).analysis['mount_interfaces'], records)

    def test_reverse_cad_ports_do_not_invent_mounting_flanges(self):
        for family in sorted(set(PAIRS) - {'parallel', 'internal', 'worm'}):
            with self.subTest(family=family):
                forward = generate(family, {'io_scheme': 'forward'})
                reverse = generate(family, {'io_scheme': 'reverse'})
                self.assertNotIn('mount_interfaces', reverse.analysis)
                self.assertEqual(reverse.analysis['kinematics']['scheme'], 'reverse')
                self.assertAlmostEqual(reverse.analysis['signed_ratio'],
                                       1 / forward.analysis['signed_ratio'])
                ports = [p.port for p in reverse.parts if p.port.get('member') in ('A', 'B')]
                self.assertEqual({p['member'] for p in ports}, {'A', 'B'})
                for port in ports:
                    self.assertEqual(port['role'], 'input' if port['member'] == 'B' else 'output')
                    expected = reverse.values['input_rpm']
                    if port['member'] == 'A':
                        expected /= reverse.analysis['signed_ratio']
                    self.assertAlmostEqual(port['rpm'], expected)
                self.assertEqual(generate(family, json.loads(json.dumps(reverse.values))).parts,
                                 reverse.parts)

    def test_harmonic_flex_attachment_is_at_base(self):
        for variant in VARIANTS['harmonic']:
            d = generate('harmonic', {'variant': variant, 'io_scheme': 'flex_circular_wave'})
            flex = d.parts[0]
            a = next((r for r in d.analysis['mount_interfaces'] if r['member'] == 'flex'))
            self.assertEqual(a['contact_z_mm'], flex.z)
            self.assertLess(a['terminal_z_mm'], flex.z)

    def test_cycloidal_catalog_not_reused_for_moving_housing(self):
        with self.assertRaises(ValueError):
            generate('cycloidal', {'io_scheme': 'ring_output_eccentric', 'bearing_mode': 'shaft'})
if __name__ == '__main__':
    unittest.main()
