# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
from math import copysign, pi
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from geometry import defaults
from rust_geometry import call


def stage(family, angle=0, **parameters):
    return dict(family=family, angle=angle, parameters={**defaults(family), **parameters})


class StageChainTests(unittest.TestCase):
    def setUp(self):
        import stage_chain
        self.chain = stage_chain

    def assertPoint(self, actual, expected):
        for value, reference in zip(actual, expected, strict=True):
            self.assertAlmostEqual(value, reference, places=7)

    def test_returning_stage_clears_the_first_planetary_cover(self):
        from math import hypot
        from solid_geometry import point
        from rust_surfaces import surface
        stages = [stage('planetary'), stage('bevel'), stage('bevel', 90), stage('planetary')]
        prefix = self.chain.generate(stages[:-1])
        placed = self.chain.generate(stages)
        covers = [p for p in placed.parts if p.name in ('S1_Cover_output', 'S4_Cover_output')]
        self.assertEqual(len(covers), 2)
        first, last = covers
        lo1, hi1 = surface(first).call('solid_bounds')
        lo4, hi4 = surface(last).call('solid_bounds')
        # Both covers lie on vertical shafts. If the measured Z ranges
        # intersect and the XY disks overlap, these two covers interpenetrate.
        center = point(last, (0, 0), 0, 0)
        self.assertTrue(hi1[2] <= lo4[2] or hi4[2] <= lo1[2] or hypot(*center[:2]) >= 129.4,
                        (lo1, hi1, lo4, hi4, center))
        self.assertPoint(placed.analysis['stage_chain']['stages'][0]['output']['origin'],
                         prefix.analysis['stage_chain']['stages'][0]['output']['origin'])
        first_two = placed.analysis['stage_chain']['stages'][:2]
        for i, row in enumerate(first_two):
            self.assertPoint(row['output']['origin'], prefix.analysis['stage_chain']['stages'][i]['output']['origin'])
        last_link = placed.analysis['stage_chain']['links'][-1]
        # Extending the returning run past the cover without moving it
        # laterally would turn the body collision into a shaft collision.
        self.assertLess(last_link['free_end'][2], 15)
        self.assertGreater(last_link['free_start'][2], 15)
        self.assertGreater(hypot(*last_link['free_start'][:2]),
                           64.7 + max(radius for _, radius in last_link['sections']))
        self.assertEqual([x['output_rpm'] for x in placed.analysis['stage_chain']['stages']],
                         [375, 187.5, 93.75, 23.4375])

    def test_kernel_names_an_anchored_shaft_obstruction(self):
        fixed = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))
        def port(z):
            return dict(origin=(0, 0, z), direction=(0, 0, 1), transverse=(1, 0, 0),
                        speed_sign=1, radius_mm=1, inside_mm=.5)
        def row(bounds, ends):
            return dict(input=port(ends[0]), output=port(ends[1]), angle=0, signed_ratio=-2,
                        bounds=bounds, parts=[dict(frame=fixed, motion=None)])
        # The shaft starts at world Z=0 and must run through Z=1..2.
        # Only the downstream end can move, so no extension clears the block.
        stages = [row(((.4, .4, 1), (.6, .6, 2)), (-2, 0)),
                  row(((-2, -2, 0), (2, 2, 2)), (0, 2))]
        with self.assertRaisesRegex(ValueError, 'stage 1 and shaft 1–2'):
            call('stage_chain_plan', dict(input_rpm=100, stages=stages))

    def test_large_exact_decimal_angle_is_reduced_before_binary64(self):
        raw = '360000000000000000090'
        design = self.chain.generate([stage('parallel', raw)])
        self.assertPoint(design.analysis['stage_chain']['stages'][0]['output']['origin'], (0, 80, 18))
        self.assertEqual(self.chain.project(design)['stages'][0]['angle'], raw)

    def test_decimal_comma_angle_keeps_turns_and_digits(self):
        row = stage('parallel', '-720,12500000000000000001')
        placed = self.chain.generate([row])
        self.assertEqual(self.chain.project(placed)['stages'][0]['angle'], '-720.12500000000000000001')
        self.assertEqual(row['angle'], '-720,12500000000000000001')
        with self.assertRaises(ValueError):
            self.chain.generate([stage('parallel', '12,5,0')])

    def test_reorder_does_not_copy_another_pinions_tolerance(self):
        import component_sheets as sheets
        stages = [stage('parallel'), stage('parallel', module=3)]
        before = self.chain.generate(stages)
        draft = sheets.draft(before, 0)
        draft['checks'][0]['lower'] = '9.5'
        saved = sheets.apply(before, 0, {}, {}, {'drawing': 'A'}, draft['checks'])
        after = self.chain.generate(self.chain.move(stages, 0, 1))
        self.assertEqual(sheets.draft(after, 0, saved)['checks'][0]['lower'], '')
        moved = sheets.remap_chain(before, after, [1, 0], saved)
        selected = next(i for i, p in enumerate(after.parts) if p.name == 'S2_Pinion')
        self.assertEqual(sheets.draft(after, selected, moved)['checks'][0]['lower'], '9.5')
        self.assertEqual(sheets.draft(after, selected, moved)['fields'], {'drawing': 'A'})
        removed = self.chain.generate(self.chain.remove(stages, 0))
        archived = sheets.remap_chain(before, removed, [None, 0], saved)
        self.assertIn(next(iter(saved['components'].values())), archived['components'].values())
        self.assertFalse(sheets.draft(removed, 0, archived)['fields'])
        self.assertEqual(sheets.normalize(archived), archived)

    def test_roundtrip_remaps_only_the_surviving_identical_pinion(self):
        import component_sheets as sheets
        from geometry import generate
        ordinary = generate('parallel')
        inactive = generate('spur')
        saved = sheets.apply(ordinary, 0, {}, {'company':'Shop'}, {'drawing':'Original'},
                             [dict(row, lower='9.5') for row in sheets.draft(ordinary, 0)['checks']])
        saved = sheets.apply(inactive, 0, saved, {'company':'Shop'}, {'drawing':'Inactive'},
                             sheets.draft(inactive, 0)['checks'])
        chain = self.chain.generate([stage('parallel'), stage('parallel')])
        index = next(i for i, p in enumerate(chain.parts) if p.name == 'S2_Pinion')
        data = sheets.remap_chain(ordinary, chain, [1], saved)
        self.assertFalse(sheets.draft(chain, 0, data)['fields'])
        self.assertEqual(sheets.draft(chain, index, data)['fields'], {'drawing':'Original'})
        data = sheets.apply(chain, 0, data, {'company':'Shop'}, {'drawing':'Removed'},
                            sheets.draft(chain, 0)['checks'])
        # A previous ordinary record at the destination must not replace the survivor.
        key = sheets.component_key(ordinary, 0)
        data['components'][key] = dict(saved['components'][key], fields={'drawing':'Previous ordinary'})
        restored = sheets.remap_chain(chain, ordinary, [None, 0], data)
        draft = sheets.draft(ordinary, 0, restored)
        self.assertEqual(draft['fields'], {'drawing':'Original'})
        self.assertEqual(draft['checks'][0]['lower'], '9.5')
        self.assertEqual(draft['company'], {'company':'Shop'})
        self.assertEqual(sheets.draft(inactive, 0, restored)['fields'], {'drawing':'Inactive'})
        self.assertCountEqual([row['fields']['drawing'] for row in restored['components'].values()],
                              ['Original', 'Inactive', 'Removed', 'Previous ordinary'])

    def test_zero_chain_torque_does_not_inherit_standalone_force_notes(self):
        from engineering import report_text
        design = self.chain.generate([stage('planetary', input_torque=0), stage('parallel')])
        self.assertEqual(design.analysis['output']['torque_magnitude_Nm'], 0)
        self.assertNotIn('nominal forces: Ft', report_text(design))

    def test_nominal_inputs_follow_the_transmission(self):
        sources = {'input_torque': '8.00000000000000001', 'efficiency': '90.00000000000000001'}
        first = stage('parallel', input_rpm=1200, input_torque=8, efficiency=90, _decimal_inputs=sources)
        other = stage('parallel', input_torque=12, efficiency=70, _decimal_inputs={
            'input_torque': '12.00000000000000001', 'module': '2.00000000000000001'})
        rows = [first, other]
        for operation, args in [('move', dict(source=1, target=0)), ('insert', dict(index=0, stage=other)),
                                ('remove', dict(index=0)), ('replace', dict(index=0, stage=other))]:
            with self.subTest(operation=operation):
                result = self.chain.edit(rows, operation, **args)['stages']
                params = result[0]['parameters']
                self.assertEqual((params['input_rpm'], params['input_torque'], params['efficiency']), (1200, 8, 90))
                self.assertEqual(params['_decimal_inputs'], dict(sources, module='2.00000000000000001'))
        self.assertEqual(other['parameters']['input_torque'], 12)
        moved = self.chain.generate(self.chain.move(rows, 1, 0))
        self.assertAlmostEqual(moved.analysis['output']['torque_magnitude_Nm'], 64.8)
        self.assertAlmostEqual(moved.analysis['output']['rpm'], 1200/9)
        sparse = dict(family='parallel', parameters={}, angle=0)
        defaulted = self.chain.generate(self.chain.remove([sparse, other], 0))
        self.assertEqual(defaulted.values, {k: defaults('parallel')[k] for k in moved.values})

    def test_order_and_exact_drafts(self):
        first = stage('planetary', input_rpm=1200, _decimal_inputs={'input_rpm': '1200.00000000000001'})
        second = stage('parallel', module=2)
        third = stage('parallel', '90.000000000000001', module=3, _decimal_inputs={'module': '3.00000000000001'})
        base = [first, second, third]
        moved = self.chain.move(base, 2, 0)
        self.assertEqual([(s['family'], s['parameters']['module']) for s in moved],
                         [('parallel', 3), ('planetary', 2), ('parallel', 2)])
        self.assertEqual(moved[0]['parameters']['_decimal_inputs'], {
            'module': '3.00000000000001', 'input_rpm': '1200.00000000000001'})
        self.assertEqual(self.chain.remove(base, 1), [first, third])
        self.assertEqual(self.chain.remove(base, 0)[0]['parameters']['input_rpm'], 1200)
        self.assertEqual(self.chain.insert(base, 3, stage('bevel'))[:3], base)
        self.assertEqual(self.chain.insert(base, 0, stage('bevel'))[0]['parameters']['input_rpm'], 1200)
        self.assertEqual(self.chain.move(base, 2, 2), base)
        moved[1]['parameters']['module'] = 7
        self.assertEqual(first['parameters']['module'], 2)

    def test_default_chain_ports_motion_and_project(self):
        from geometry_quality import project, with_quality
        from motion import build_plan, transform
        from solid_geometry import point
        base = [stage('planetary', input_rpm=1200), stage('parallel', 90),
                stage('bevel'), stage('hypoid', offset=-2)]
        design = self.chain.generate(base)
        data = design.analysis['stage_chain']
        rows = data['stages']
        self.assertEqual([x['output_rpm'] for x in rows], [300, -100, -50, -25])
        self.assertPoint(rows[1]['output']['direction'], (0, 0, 1))
        p, w = (rows[1][k]['origin'] for k in ('input', 'output'))
        self.assertPoint((w[0]-p[0], w[1]-p[1]), (0, 80))
        self.assertPoint(rows[2]['output']['direction'], (1, 0, 0))
        for upstream, link, downstream in zip(rows[:-1], data['links'], rows[1:], strict=True):
            self.assertPoint(link['direction'], upstream['output']['direction'])
            self.assertPoint(link['direction'], downstream['input']['direction'])
            self.assertAlmostEqual(upstream['output_rpm'] * upstream['output']['speed_sign'],
                                   downstream['input_rpm'] * downstream['input']['speed_sign'])
            self.assertGreater(link['length_mm'], 0)
        # A planetary planet center advanced a quarter carrier revolution.
        index = next(i for i, p in enumerate(design.parts) if p.name.endswith('Planet_1'))
        center = point(design.parts[index], (0, 0), 0, 0)
        self.assertPoint(transform(build_plan(design).matrix(index, 2*pi), center), (0, 36, 0))
        self.assertPoint(rows[3]['output']['direction'], (0, -1, 0))
        self.assertAlmostEqual(rows[3]['input']['origin'][2] - rows[3]['output']['origin'][2], 2.)
        config = json.loads(json.dumps(project(with_quality(design, {'export_mm': .01}))))
        self.assertEqual(config['format'], self.chain.PROJECT_FORMAT)
        rebuilt = self.chain.from_project(config)
        self.assertEqual(project(rebuilt), config)
        self.assertEqual(rebuilt.analysis['stage_chain'], data)

    def test_rejects_malformed_and_unsupported_stages(self):
        self.assertTrue(self.chain.supports('bevel', defaults('bevel')))
        self.assertFalse(self.chain.supports('planetary', {'variant': 'mixed'}))
        self.assertFalse(self.chain.supports('rack', defaults('rack')))
        for invalid in ([], [stage('parallel')]*5, [stage('parallel', True)],
                        [stage('parallel', parameters={})], [stage('bevel', bore=0)]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.chain.generate(invalid)

    def test_kernel_turn_and_link_polarity(self):
        def port(origin, direction=(0, 0, 1), transverse=(1, 0, 0), sign=1):
            return dict(origin=origin, direction=direction, transverse=transverse,
                        speed_sign=sign, inside_mm=2, radius_mm=3)
        def row(input_port, output, ratio, angle=0):
            return dict(input=input_port, output=output, signed_ratio=ratio, angle=angle,
                        bounds=[[-10, -10, -10], [10, 10, 10]], parts=[])
        stages = [row(port((0, 0, -10)), port((0, 0, 10)), 4),
                  row(port((0, 0, -10)), port((80, 0, 10)), -3, 90),
                  row(port((10, 0, 0), (-1, 0, 0), (0, 1, 0), -1),
                      port((0, 0, 10)), -2)]
        result = call('stage_chain_plan', dict(input_rpm=-1200, stages=stages))
        self.assertEqual(result['signed_ratio'], -24)
        self.assertEqual([r['output_rpm'] for r in result['stages']], [-300, 100, 50])
        self.assertPoint(result['stages'][1]['output']['origin'], (0, 80, 30.5))
        self.assertPoint(result['stages'][2]['output']['direction'], (1, 0, 0))
        stages[0]['parts'] = [dict(frame=((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)),
                                   motion=dict(kind='rigid', rate=1, axis=(0, 0, 0), pivot=(0, 0, 0)))]
        with self.assertRaises(ValueError):
            call('stage_chain_plan', dict(input_rpm=0, stages=stages))

    def test_out_of_plane_orbit_and_speed_edit(self):
        from motion import build_plan, transform
        from precise_numbers import PreciseFloat
        from solid_geometry import point
        design = self.chain.generate([stage('bevel', 90, input_rpm=1200), stage('planetary')])
        rows = design.analysis['stage_chain']['stages']
        self.assertPoint(rows[1]['input']['direction'], (0, 1, 0))
        i = next(i for i, p in enumerate(design.parts) if p.name.endswith('Planet_1'))
        planet = design.parts[i]
        center = point(planet, (0, 0), 0, 0)
        plan = build_plan(design)
        self.assertPoint(transform(plan.matrix(i, -4*pi), center), (center[0]-36, center[1], center[2]-36))
        phase = .72
        stopped = self.chain.with_input_rpm(design, 0)
        paused = build_plan(stopped, previous=plan, phase=phase)
        self.assertPoint(paused.matrix(i, phase+1), plan.matrix(i, phase))
        self.assertEqual(stopped.analysis['output']['rpm'], 0)
        rates = [row['output_rpm'] for row in stopped.analysis['stage_chain']['stages']]
        rates += [part.port['rpm'] for part in stopped.parts if 'rpm' in part.port]
        self.assertTrue(all(copysign(1, rpm) == 1 for rpm in rates))
        reversed_design = self.chain.with_input_rpm(design, PreciseFloat(-1200, '-1200.00000000000001'))
        self.assertEqual(reversed_design.analysis['output']['rpm'], 150)
        self.assertEqual(reversed_design.stages[0]['parameters']['_decimal_inputs']['input_rpm'],
                         '-1200.00000000000001')
        self.assertIs(reversed_design.parts[i].outer, planet.outer)
        self.assertEqual(design.analysis['output']['rpm'], -150)

    def test_nominal_step_link_and_bom(self):
        import bom
        import cad_export
        from solid_geometry import signature
        design = self.chain.generate([stage('parallel', 90), stage('bevel')])
        chain = design.analysis['stage_chain']
        link = chain['links'][0]
        self.assertEqual(link['sections'][0][1], 4)
        self.assertEqual(link['sections'][-1][1], 3)
        self.assertEqual(len([p for p in design.parts if p.name.endswith('Shaft_input')]), 1)
        self.assertGreater(signature(design.parts[link['part_index']])['volume_mm3'], 0)
        self.assertIn('input +1500 rpm', bom.as_text(bom.build(design)))
        self.assertTrue(any(row['kind'] == 'interstage_shaft' for row in bom.presentation(design)['rows']))
        with TemporaryDirectory() as temporary:
            path = Path(temporary)/'link.step'
            [result] = cad_export.write(path, [design.parts[link['part_index']]])
            self.assertEqual(path.read_text().count('=FACETED_BREP('), 1)
            bounds = signature(design.parts[link['part_index']])
            minimum, maximum = bounds['min'], bounds['max']
            self.assertAlmostEqual(minimum[1], 76)
            self.assertAlmostEqual(maximum[1], 84)
            self.assertEqual(result['index'], 1)

    def test_browser_import_is_atomic_and_roundtrips(self):
        import sys
        from geometry_quality import project
        webapp = str(Path(__file__).resolve().parents[1]/'webapp')
        sys.path.insert(0, webapp)
        try:
            from engine_bridge import Engine
        finally:
            sys.path.remove(webapp)
        base = [stage('bevel', '90.000000000000001'), stage('parallel')]
        config = project(self.chain.generate(base))
        engine = Engine()
        packed = engine.call('import_project', {'project': config})
        lease = {'design_id': packed['design_id']}
        self.assertEqual(packed['stages'], base)
        self.assertEqual(engine.call('project', lease)['project'], config)
        pose = engine.call('pose', dict(lease, phases=[0, .8]))
        self.assertNotEqual(pose['frames'][0]['parts'], pose['frames'][1]['parts'])
        with self.assertRaises(ValueError):
            engine.call('stage_generate', dict(lease, stages=[stage('rack')]))
        self.assertEqual(engine.call('project', lease)['project'], config)
        with self.assertRaisesRegex(ValueError, 'stage chains'):
            engine.call('search', dict(lease, grids={}))
        edit = engine.call('stage_edit', dict(stages=base, operation='move', source=1, target=0))
        self.assertEqual(edit['stages'][0]['family'], 'parallel')
        self.assertEqual(edit['old_to_new'], [1, 0])
        self.assertEqual(engine.call('project', lease)['project'], config)
        changed = engine.call('rates', dict(lease, phase=.8, rpm_patch={'input_rpm': 0}))
        stopped = engine.call('pose', {'design_id': changed['design_id'], 'phases': [1.8]})
        self.assertEqual(stopped['frames'][0]['parts'], pose['frames'][1]['parts'])

        import component_sheets as sheets
        pair = [stage('parallel'), stage('parallel', module=3)]
        design = self.chain.generate(pair)
        record = sheets.draft(design, 0)
        record['checks'][0]['lower'] = '9.5'
        design.component_sheets = sheets.apply(design, 0, {}, {}, {}, record['checks'])
        packed = engine.call('import_project', {'project': project(design)})
        edit = engine.call('stage_edit', dict(stages=pair, operation='move', source=0, target=1))
        moved = engine.call('stage_generate', dict(
            design_id=packed['design_id'], stages=edit['stages'], stage_remap=edit['old_to_new']))
        saved = engine.call('project', {'design_id': moved['design_id']})['project']
        reopened = self.chain.from_project(json.loads(json.dumps(saved)))
        selected = next(i for i, p in enumerate(reopened.parts) if p.name == 'S2_Pinion')
        self.assertEqual(sheets.draft(reopened, selected, reopened.component_sheets)['checks'][0]['lower'], '9.5')
        self.assertEqual(sheets.draft(reopened, 0, reopened.component_sheets)['checks'][0]['lower'], '')

    def test_browser_remaps_current_sheet_in_both_directions_by_lease(self):
        from test_webapp_engine import web
        import component_sheets as sheets
        engine = web.Engine()
        source = engine.call('generate', {'family':'parallel'})
        source_id = source['design_id']
        draft = sheets.draft(engine.design, 0)
        latest = sheets.apply(engine.design, 0, {}, {}, {'drawing':'P'}, draft['checks'])
        edit = engine.call('stage_edit', dict(stages=[stage('parallel')], operation='insert',
                                               index=0, stage=stage('bevel')))
        chain = engine.call('stage_generate', dict(design_id=source_id, stages=edit['stages'],
                                stage_remap=edit['old_to_new'], component_sheets=latest))
        index = next(i for i, p in enumerate(engine.design.parts) if p.name == 'S2_Pinion')
        self.assertEqual(sheets.draft(engine.design, index, chain['component_sheets'])['fields'],
                         {'drawing':'P'})
        chain_id = chain['design_id']
        edit = engine.call('stage_edit', dict(stages=chain['stages'], operation='remove', index=0))
        row, = edit['stages']
        args = dict(family=row['family'], parameters=row['parameters'], stage_remap=edit['old_to_new'])
        with self.assertRaisesRegex(web.BridgeError, 'active design_id'):
            engine.call('generate', dict(args, design_id=source_id))
        with self.assertRaisesRegex(ValueError, 'unique stage indices'):
            engine.call('generate', dict(args, design_id=chain_id, stage_remap=[0, 0]))
        self.assertEqual(engine.call('project', {'design_id':chain_id})['project']['stages'], chain['stages'])
        result = engine.call('generate', dict(args, design_id=chain_id))
        self.assertEqual(engine.design.family, 'parallel')
        self.assertEqual(sheets.draft(engine.design, 0, result['component_sheets'])['fields'],
                         {'drawing':'P'})

    def test_removal_rebuilds_frames_and_undo_restores_exact_project(self):
        from geometry import FAMILIES
        from project_document import Document, validate_snapshot
        base = [stage('planetary', input_rpm=-1200),
                stage('parallel', 90), stage('hypoid', '-20.000000000000001')]
        snapshot = dict(family='planetary', raw={}, values={'planetary': base[0]['parameters']},
                        stages=base)
        document = Document(validate_snapshot(snapshot, FAMILIES))
        cancelled = self.chain.move(document.current['stages'], 2, 0)
        self.assertNotEqual(cancelled, base)
        self.assertFalse(document.dirty)
        self.assertFalse(document.record(dict(snapshot, stages=self.chain.move(base, 1, 1))))
        middle = self.chain.remove(base, 1)
        removed = self.chain.generate(middle)
        self.assertEqual(removed.analysis['output']['rpm'], -150.)
        self.assertPoint(removed.analysis['stage_chain']['links'][0]['direction'], (0, 0, 1))
        self.assertEqual(document.record(dict(snapshot, stages=middle)), True)
        first = self.chain.generate(self.chain.remove(middle, 0))
        self.assertEqual(first.values['input_rpm'], -1200)
        self.assertEqual(first.analysis['output']['rpm'], 600)
        self.assertEqual(first.analysis['stage_chain']['links'], [])
        self.assertEqual(document.undo()['stages'], base)
        self.assertFalse(document.dirty)
        self.assertEqual(document.redo()['stages'], middle)

    def test_chain_sheet_survives_browser_numbers_and_legacy_import(self):
        import component_sheets as sheets
        import geometry
        from test_webapp_engine import web
        ordinary = geometry.generate('parallel', defaults('parallel'))
        self.assertEqual(sheets.fingerprint(ordinary, 0),
                         '4cf73a16ca9290e4a163e54f72dc427bcfb20193827a8bf0badb1947e1a8f21f')
        original = self.chain.generate([stage('parallel', 90.0, module=2.0), stage('bevel')])
        key = sheets.component_key(original, 0)
        metadata = sheets.apply(original, 0, {}, {}, {'drawing':'P'}, sheets.draft(original, 0)['checks'])
        # Captured with the original float-sensitive chain serializer.
        metadata['components'][key]['fingerprint'] = '8697d6ee88377e276bb2a0f5324cfe7445620373f4d3695adc0aaf6c691e2f34'
        self.assertEqual(sheets.draft(original, 0, metadata)['fields'], {'drawing':'P'})
        project = dict(self.chain.project(original), component_sheets=metadata)
        packed = web.Engine().call('import_project', dict(project=project))
        rows = json.loads(json.dumps(packed['stages']), parse_float=lambda x: int(float(x)) if float(x).is_integer() else float(x))
        converted = self.chain.generate(rows)
        self.assertEqual(sheets.fingerprint(original, 0), sheets.fingerprint(converted, 0))
        moved = self.chain.generate(self.chain.move(rows, 0, 1))
        records = sheets.remap_chain(converted, moved, [1, 0], packed['component_sheets'])
        index = next(i for i,p in enumerate(moved.parts) if p.name == 'S2_Pinion')
        self.assertEqual(sheets.draft(moved, index, records)['fields'], {'drawing':'P'})
        self.assertEqual(len(records['components']), 1)
        rows[0]['parameters']['_decimal_inputs'] = {'module':'2.00000000000000001'}
        exact = self.chain.generate(rows)
        self.assertTrue(sheets.draft(exact, 0, metadata)['stale'])
        self.assertNotEqual(sheets.fingerprint(converted, 0), sheets.fingerprint(exact, 0))

    def test_raw_browser_import_keeps_large_numeric_roll(self):
        from test_webapp_engine import web
        for angle in (9007199254740993, -9007199254740993):
            project = dict(format=self.chain.PROJECT_FORMAT, stages=[stage('bevel', angle)])
            reply = json.loads(web.dispatch('import_project_json', json.dumps(project)))
            self.assertTrue(reply['ok'], reply.get('error'))
            result = reply['result']
            self.assertEqual(result['stages'][0]['angle'], str(angle))
            self.assertEqual(result['analysis']['stage_chain'], self.chain.from_project(project).analysis['stage_chain'])

    def test_interstage_shaft_requires_review_when_saved_width_changed_or_missing(self):
        import component_sheets as sheets
        from test_webapp_engine import web

        stages = [stage('planetary', module=3, input_rpm=-1200), stage('bevel', 27),
                  stage('bevel', 85), stage('parallel', '0', module=1)]
        design = self.chain.generate(stages)
        index = 31  # V1's shaft between the two bevel stages.
        self.assertEqual(design.parts[index].name, 'S2_to_S3_Shaft')
        key = sheets.component_key(design, index)
        current = sheets.draft(design, index)['checks']
        self.assertEqual(current[0]['nominal'], '57.3511814787')
        for legacy, saved_width in ((False, '58.9042237741'), (True, '58.9042237741'),
                                    (True, None), (False, '')):
            with self.subTest(legacy_fingerprint=legacy, saved_width=saved_width):
                old_checks = ([] if saved_width is None else
                              [dict(current[0], nominal=saved_width, lower='40', upper='90')])
                old = dict(fingerprint=sheets.fingerprint(design, index, legacy=legacy),
                           fields={'drawing': 'v1'}, checks=old_checks)
                metadata = dict(format=sheets.FORMAT, company={}, components={key: old})
                project = dict(self.chain.project(design), component_sheets=metadata)
                packed = web.Engine().call('import_project', {'project': project})
                self.assertEqual(packed['component_sheets'], metadata)
                self.assertEqual(sheets.remap_chain(design, design, [0, 1, 2, 3], metadata), metadata)
                draft = sheets.draft(design, index, metadata)
                self.assertTrue(draft['stale'])
                self.assertEqual(draft['checks'], current)
                with self.assertRaisesRegex(ValueError, 'Review and apply'):
                    sheets.report(design, index, metadata)
                applied = sheets.apply(design, index, metadata, {}, draft['fields'], draft['checks'])
                archives = [record for archived_key, record in applied['components'].items()
                            if archived_key.startswith(sheets.ARCHIVE_PREFIX)]
                self.assertEqual(archives, [old])
                self.assertEqual(sheets.report(design, index, applied)['checks'], current)

    def test_matching_legacy_interstage_shaft_survives_browser_import_and_exact_speed_edit(self):
        import component_sheets as sheets
        from test_webapp_engine import web

        stages = [stage('planetary', module=3, input_rpm=-1200), stage('bevel', 27),
                  stage('bevel', 85), stage('parallel', '-180', module=1)]
        design = self.chain.generate(stages)
        index = 31
        key = sheets.component_key(design, index)
        width, = sheets.draft(design, index)['checks']
        self.assertEqual(width['nominal'], '15.0752448305')
        metadata = dict(format=sheets.FORMAT, company={}, components={
            key: dict(fingerprint=sheets.fingerprint(design, index, legacy=True),
                      fields={'drawing': 'v1'},
                      checks=[dict(width, nominal='15.07524483050', lower='40', upper='90')])})
        engine = web.Engine()
        packed = engine.call('import_project', {'project': dict(self.chain.project(design),
                                                              component_sheets=metadata)})
        upgraded = packed['component_sheets']['components'][key]
        self.assertEqual(upgraded['fingerprint'], sheets.fingerprint(design, index))
        rpm = '-123.4567890123456789'
        changed = engine.call('rates', dict(design_id=packed['design_id'], phase=0,
                                          rpm_patch={'input_rpm': float(rpm)},
                                          rpm_sources={'input_rpm': rpm}))
        saved = engine.call('project', {'design_id': changed['design_id']})['project']
        self.assertEqual(saved['stages'][0]['parameters']['_decimal_inputs']['input_rpm'], rpm)
        reopened = self.chain.from_project(json.loads(json.dumps(saved)))
        report = sheets.report(reopened, index, reopened.component_sheets)
        self.assertEqual(report['fields'], {'drawing': 'v1'})
        self.assertEqual(report['checks'], [dict(width, lower='40', upper='90')])

    def test_component_sheet_identity_distinguishes_repeated_stages(self):
        from component_sheets import fingerprint
        first = stage('parallel')
        second = stage('parallel', module=3)
        design = self.chain.generate([first, second])
        moved = self.chain.generate(self.chain.move([first, second], 1, 0))
        self.assertNotEqual(fingerprint(design, 0), fingerprint(moved, 0))
        self.assertEqual(fingerprint(design, 0), fingerprint(self.chain.with_input_rpm(design, 0), 0))
