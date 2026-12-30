# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import unittest
import re
from math import cos, dist, hypot, pi, sin, radians

from cad_export import document
from geometry import circle, circle_info, generate
from kinematics import options
from motion import build_plan
from solid_geometry import point

try:
    from stage_ports import eligible, ports
except ModuleNotFoundError as error:
    if error.name != 'stage_ports':
        raise
    available = False
else:
    available = True


def sampled_step_bore_radius(text, part, index=0):
    """Measure a bore's cap chords from its exported planar STEP wire."""
    origin = point(part, (0, 0), 0, 0)
    axis = part.frame[3] if part.frame else (0, 0, 1)
    count = len(part.stations[0]['holes'][index])
    vertices = {ref: tuple(map(float, coords.split(','))) for ref, coords in re.findall(
        r"(?m)^(#\d+)=CARTESIAN_POINT\('',\(([^)]+)\)\);$", text)}
    openings = set(re.findall(r"=FACE_BOUND\('',(#\d+),\.T\.\);", text))
    for ref, refs in re.findall(r"(?m)^(#\d+)=POLY_LOOP\('',\(([^)]+)\)\);$", text):
        ids = refs.split(',')
        if ref not in openings or len(ids) != count:
            continue
        loop = [vertices[ref] for ref in ids]
        if all(abs(sum((p-c)*a for p, c, a in zip(vertex, origin, axis))) < 1e-8
               for vertex in loop):
            return min(dist(origin, tuple((x+y)/2 for x, y in zip(a, b)))
                       for a, b in zip(loop, loop[1:]+loop[:1]))
    raise AssertionError(f'No faceted bore cap found for {part.name}')


class StagePortsTests(unittest.TestCase):
    def child(self, family, **parameters):
        self.assertTrue(available, 'stage_ports API is missing')
        eligible(family, parameters)
        return generate(family, dict(input_rpm=1, **parameters), _operating_notes=False)

    def check_ports(self, child, expected, ratio):
        originals = list(child.parts)
        result, shafts = ports(child)
        self.assertEqual(child.parts[:len(originals)], originals)
        self.assertEqual(set(result), {'input', 'output'})
        self.assertEqual(set(shafts), set(result))
        self.assertAlmostEqual(child.analysis['signed_ratio'], ratio)
        plan = build_plan(child)
        for role, (member, direction, radius) in zip(('input', 'output'), expected, strict=True):
            port = result[role]
            i = shafts[role]
            shaft = child.parts[i]
            self.assertEqual(set(port), {'origin', 'direction', 'transverse', 'inside_mm',
                                         'radius_mm', 'speed_sign'})
            self.assertEqual(shaft.port['member'], member)
            self.assertEqual(port['origin'][:2], [0, 0])
            self.assertEqual(port['direction'], [0, 0, direction])
            self.assertEqual(port['transverse'], [1, 0, 0])
            self.assertEqual(port['speed_sign'], direction)
            self.assertAlmostEqual(port['radius_mm'], radius)
            self.assertAlmostEqual(port['inside_mm'], shaft.width)
            self.assertAlmostEqual(circle_info(shaft.outer)[2], radius)
            self.assertFalse(shaft.holes or shaft.mesh or shaft.machining or shaft.twist)
            self.assertAlmostEqual(port['origin'][2], shaft.z + (
                shaft.width if (direction > 0) == (role == 'output') else 0))
            pose = plan.poses[i].parameters
            self.assertEqual(pose['axis'], (0, 0, 1))
            self.assertEqual(pose['pivot'], (0, 0, 0))
            self.assertAlmostEqual(pose['rate'], 1 if role == 'input' else 1/ratio)
        self.assertEqual(ports(child), (result, shafts))
        return result, shafts

    def test_cycloidal_integral_and_annular_ports_keep_eccentric_body(self):
        for variant in ('single', 'dual'):
            for scheme, ratio, expected in (
                ('eccentric_output_ring', -15, (('eccentric', 1, 2), ('output', 1, 4))),
                ('eccentric_ring_output', 16, (('eccentric', 1, 2), ('ring', 1, 4))),
                ('ring_eccentric_output', 1/16, (('ring', -1, 4), ('eccentric', -1, 2))),
                ('output_eccentric_ring', -1/15, (('output', -1, 4), ('eccentric', -1, 2))),
                ('output_ring_eccentric', 16/15, (('output', -1, 4), ('ring', -1, 4))),
                ('ring_output_eccentric', 15/16, (('ring', 1, 4), ('output', 1, 4))),
            ):
                with self.subTest(variant=variant, scheme=scheme):
                    child = self.child('cycloidal', variant=variant, io_scheme=scheme)
                    _, shafts = self.check_ports(child, expected, ratio)
                    integral = next(i for i, p in enumerate(child.parts)
                                    if p.name in ('Shaft_input', 'Shaft_eccentric'))
                    self.assertNotIn(integral, shafts.values())
                    self.assertGreater(len(child.parts[integral].stations), 2)

    def test_separate_round_eccentric_engages_both_cam_bores(self):
        child = self.child('cycloidal', variant='dual', eccentric_design='standard')
        _, shafts = self.check_ports(child, (('eccentric', 1, 2), ('output', 1, 4)), -15)
        shaft = child.parts[shafts['input']]
        cams = [p for p in child.parts if p.name.startswith('Eccentric_')]
        self.assertEqual(len(cams), 2)
        self.assertLess(shaft.z, cams[0].z)
        self.assertAlmostEqual(shaft.z + shaft.width, cams[-1].z + cams[-1].width)

    def test_harmonic_rigid_attachment_and_prescribed_flex_are_distinct(self):
        for variant in ('cup', 'flat_cup', 'hat'):
            with self.subTest(variant=variant):
                child = self.child('harmonic', variant=variant)
                wave = 3*cos(pi/96)-.001
                flex = 4 if variant == 'hat' else 4*cos(pi/380)-.001
                self.check_ports(child, (('wave', -1, wave), ('flex', -1, flex)), -30)
                flex = next(i for i, p in enumerate(child.parts) if p.name.startswith('Flexspline'))
                self.assertIn(flex, build_plan(child).flex)
                self.assertEqual(child.analysis['stage_ports']['output']['attachment'], child.parts[flex].name)

    def test_harmonic_alternative_roles_and_local_signs(self):
        cases = {
            'wave_circular_flex': (31, (('wave', -1, 3), ('circular', -1, 4))),
            'circular_wave_flex': (1/31, (('circular', 1, 4), ('wave', 1, 3))),
            'flex_wave_circular': (-1/30, (('flex', 1, 4), ('wave', 1, 3))),
            'flex_circular_wave': (62/60, (('flex', 1, 4), ('circular', 1, 4))),
            'circular_flex_wave': (60/62, (('circular', -1, 4), ('flex', -1, 4))),
        }
        self.assertEqual(set(cases) | {'wave_flex_circular'}, set(options('harmonic')))
        for scheme, (ratio, expected) in cases.items():
            with self.subTest(scheme=scheme):
                self.check_ports(self.child('harmonic', io_scheme=scheme), expected, ratio)

    def test_wolfrom_output_seat_clears_the_carrier_and_exports(self):
        for variant in ('spur', 'helical', 'double'):
            with self.subTest(variant=variant):
                child = self.child('wolfrom', variant=variant)
                result, shafts = self.check_ports(child, (('sun', 1, 1.5), ('output', 1, 1.5)), 600)
                carrier = next(p for p in child.parts if p.name == 'Carrier_upper')
                shaft = child.parts[shafts['output']]
                record = child.analysis['stage_ports']['output']
                self.assertEqual(record['attachment'], 'Ring_output')
                neck, plate = [next(p for p in child.parts if p.name == name)
                               for name in record['coupling_parts']]
                self.assertGreater(circle_info(neck.holes[0])[2],
                                   max(hypot(*pt) for pt in carrier.outer))
                self.assertGreater(plate.z, carrier.z + carrier.width)
                self.assertAlmostEqual(circle_info(plate.holes[0])[2], result['output']['radius_mm'])
                self.assertGreaterEqual(shaft.z, plate.z)
                text, metadata = document([plate])
                self.assertEqual(text.count('CYLINDRICAL_SURFACE'), 2)
                self.assertEqual(len(metadata[0]['circular_walls']), 2)
                self.assertTrue(any('Ring_output' in line for line in child.requirements))

    def test_route_blockage_fails_without_appending_partial_geometry(self):
        from geometry import Part

        child = self.child('wolfrom')
        child.parts.append(Part('Unexpected_outer_support', circle(100), width=5, z=14.1))
        original_count = len(child.parts)
        with self.assertRaisesRegex(ValueError, 'clear.*Unexpected_outer_support'):
            ports(child)
        self.assertEqual(len(child.parts), original_count)
        self.assertNotIn('stage_ports', child.analysis)

    def test_nonround_moving_seats_fail_before_geometry(self):
        self.assertTrue(available, 'stage_ports API is missing')
        with self.assertRaisesRegex(ValueError, 'round|circular'):
            eligible('harmonic', {'input_shaft_profile': 'd_shaft'})
        with self.assertRaisesRegex(ValueError, 'round|circular'):
            eligible('cycloidal', {'eccentric_design': 'keyed_shaft'})

    def test_wave_socket_keeps_the_ordinary_flange_bolt_pattern_clear(self):
        child = self.child('harmonic', io_scheme='wave_circular_flex')
        ports(child)
        parts = {p.name: p for p in child.parts}
        flange = parts['Attachment_wave_Flange']
        foot = parts['Stage_wave_Foot']
        first_bolt_inner = min(hypot(*pt) for pt in flange.holes[0])
        self.assertAlmostEqual(foot.z, flange.z + flange.width)
        self.assertLess(circle_info(foot.outer)[2], first_bolt_inner)

    def test_ring_presets_leave_a_usable_annular_route(self):
        for preset in ('drilled', 'hub', 'hollow'):
            with self.subTest(preset=preset):
                child = self.child('harmonic', construction_preset=preset,
                                   io_scheme='wave_circular_flex')
                self.check_ports(child, (('wave', -1, 3), ('circular', -1, 4)), 31)

    def test_inclined_hat_link_fills_the_retained_seat_and_reverses(self):
        from solid_geometry import point
        from stage_chain import generate as assemble, with_input_rpm

        design = assemble([
            dict(family='bevel', parameters={'input_rpm': 1200}, angle=31),
            dict(family='harmonic', parameters={'variant': 'hat'}, angle=31),
            dict(family='wolfrom', parameters={}, angle=31),
        ])
        stage = design.analysis['stage_chain']['stages'][1]
        link = design.analysis['stage_chain']['links'][1]
        seat = next(p for p in design.parts if p.name == 'S2_Stage_flex_Seat')
        self.assertNotIn('S2_Stage_flex_Shaft', {p.name for p in design.parts})
        self.assertAlmostEqual(stage['output']['direction'][1], sin(radians(31)))
        # The negative-Z local seat leaves the body at local z=0. The shaft
        # starts at its inward lip and occupies the true bore after placement.
        for expected, actual in zip(link['origin'], point(seat, (0, 0), seat.width, 0), strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(link['sections'][0][1], circle_info(seat.holes[0])[2])
        self.assertEqual((stage['input_rpm'], stage['output_rpm'], link['rpm']), (600, -20, 20))
        for speed, output in ((1200, 1/30), (0, 0), (-1200, -1/30)):
            snapshot = with_input_rpm(design, speed)
            self.assertAlmostEqual(snapshot.analysis['output']['rpm'], output)
            self.assertAlmostEqual(snapshot.analysis['signed_ratio'], 36000)
            pose = build_plan(snapshot).poses[design.parts.index(seat)].parameters
            self.assertAlmostEqual(pose['rate'], -speed/(60*(abs(speed) or 1)))

    def test_cycloidal_output_shaft_hardware_cannot_be_orphaned(self):
        for option in ('retaining', 'keys', 'shims'):
            with self.subTest(option=option):
                settings = dict(hardware_mode='standard', hardware_retaining=False,
                                hardware_keys=False, hardware_shims=False)
                settings['hardware_'+option] = True
                if option == 'keys':
                    settings['output_shaft'] = 8
                child = generate('cycloidal', dict(settings, input_rpm=1))
                before = list(child.parts)
                self.assertTrue(any(p.name.startswith(('Retainer_output', 'Shaft_output_Key',
                                                       'Shim_output')) for p in before))
                self.assertFalse(any(p.name == 'Shaft_output' for p in before))
                with self.assertRaisesRegex(ValueError, 'output.*hardware'):
                    ports(child)
                self.assertEqual(child.parts, before)
                self.assertNotIn('stage_ports', child.analysis)

    def test_cycloidal_unavailable_key_does_not_block_round_ports(self):
        from stage_chain import supports

        settings = dict(hardware_mode='standard', hardware_keys=True,
                        hardware_retaining=False, hardware_shims=False)
        child = generate('cycloidal', dict(settings, output_shaft=7, input_rpm=1))
        external = next(row for row in child.analysis['external_shafts'] if row['member'] == 'output')
        self.assertEqual(external['machining'], [])
        self.assertNotIn('Shaft_output_Key', {p.name for p in child.parts})
        self.check_ports(child, (('eccentric', 1, 2), ('output', 1, 3.5)), -15)
        self.assertTrue(supports('cycloidal', dict(settings, output_shaft=7)))
        self.assertFalse(supports('cycloidal', dict(settings, output_shaft=8)))

    def test_cycloidal_mounting_bolt_requirement_does_not_block_round_ports(self):
        child = self.child('cycloidal', hardware_mode='standard', hardware_bolts=True,
                           hardware_keys=False, hardware_retaining=False, hardware_shims=False)
        self.check_ports(child, (('eccentric', 1, 2), ('output', 1, 4)), -15)

    def test_direct_harmonic_step_pilots_fit_the_actual_faceted_openings(self):
        from geometry_quality import representation, with_quality

        child = self.child('harmonic')
        result, shafts = ports(child)
        for export_mm in (.1, .005):
            exported = representation(with_quality(child, {'export_mm': export_mm}), 'export')
            for role, name, opening in (
                ('input', 'Generator_wave_prescribed', 3*cos(pi/96)),
                ('output', 'Flexspline_cup', 4*cos(pi/380)),
            ):
                with self.subTest(role=role, export_mm=export_mm):
                    mating = next(p for p in exported.parts if p.name == name)
                    shaft = exported.parts[shafts[role]]
                    text, records = document([mating, shaft])
                    self.assertTrue(f"FACETED_BREP('001 {name}'" in text, name)
                    self.assertTrue(f"MANIFOLD_SOLID_BREP('002 {shaft.name}'" in text, shaft.name)
                    self.assertEqual(records[0]['cylinders'], 0)
                    actual = sampled_step_bore_radius(text, mating)
                    self.assertAlmostEqual(actual, opening)
                    step_radius = records[1]['circular_walls'][0]['radius_mm']
                    self.assertAlmostEqual(step_radius, actual-.001)
                    self.assertAlmostEqual(result[role]['radius_mm'], step_radius)

    def test_equal_radius_interstage_step_link_clears_the_sampled_diaphragm(self):
        from geometry_quality import representation
        from stage_chain import generate as assemble

        expected = 4*cos(pi/380)-.001
        chain = assemble([
            dict(family='harmonic', parameters={}, angle=29),
            dict(family='parallel', parameters={'bore': 2*expected}, angle='77.5'),
        ], quality={'export_mm': .005})
        link = chain.analysis['stage_chain']['links'][0]
        shapes = representation(chain, 'export').parts
        flex = next(p for p in shapes if p.name == 'S1_Flexspline_cup')
        text, records = document([flex, shapes[link['part_index']]])
        self.assertTrue("FACETED_BREP('001 S1_Flexspline_cup'" in text)
        self.assertTrue("MANIFOLD_SOLID_BREP('002 S1_to_S2_Shaft'" in text)
        self.assertEqual(records[0]['cylinders'], 0)
        self.assertAlmostEqual(records[1]['circular_walls'][0]['radius_mm'], expected)
        self.assertAlmostEqual(sampled_step_bore_radius(text, flex)-expected, .001)
        self.assertAlmostEqual(link['sections'][0][1], expected)
        self.assertNotIn('S1_Stage_flex_Shaft', {p.name for p in shapes})

    def test_small_hat_seat_is_sized_from_its_available_flange(self):
        child = self.child('harmonic', variant='hat', teeth=30, module=.5, diaphragm=10,
                           bore=2, wall=.55, bearing_thickness=.5)
        result, _ = ports(child)
        record = child.analysis['stage_ports']['output']
        self.assertEqual(record['attachment'], 'Flexspline_hat')
        neck, web = [next(p for p in child.parts if p.name == name)
                     for name in record['coupling_parts']]
        radius = result['output']['radius_mm']
        self.assertGreater(radius, 0)
        self.assertLessEqual(radius, 6.325)
        self.assertAlmostEqual(circle_info(web.holes[0])[2], radius)
        self.assertGreater(circle_info(neck.outer)[2]-circle_info(neck.holes[0])[2], .5)


if __name__ == '__main__':
    unittest.main()
