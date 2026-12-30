# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from geometry import FAMILIES, VARIANTS, defaults, generate, validate
from precise_numbers import SOURCE_KEY
import solidcraft_link
import solidcraft_za
from solidcraft_link import _bindings, _measure_source, _selected_values, _transfer_parts
from solid_geometry import signature


class SolidCraftLinkedParametersTests(unittest.TestCase):
    def test_za_recipe_uses_native_coil_and_joins_patterned_loft_sectors(self):
        design = generate('worm', {'variant': 'za'})
        bindings = _bindings(design, ())
        self.assertTrue(solidcraft_za.supported(design))
        self.assertEqual(bindings['length']['name'], 'WormLength1')
        plan = solidcraft_za.compile(design, bindings, '0123456789')
        by_type = {step['command']: step['params'] for step in plan['commands']}
        self.assertNotIn('file.insert_step', by_type)
        self.assertEqual(by_type['solid.coil']['axis'], 'X')
        self.assertEqual(by_type['solid.loft']['body_name'], plan['bodies'][1])
        self.assertEqual(by_type['solid.pattern.circular']['bodies'], plan['bodies'][1:])
        self.assertTrue(by_type['solid.pattern.circular']['join'])
        self.assertEqual(len(by_type['solid.loft']['sections']), solidcraft_za.SECTIONS)

    def test_nonstandard_za_never_uses_the_native_recipe(self):
        for preset in ('hub', 'web', 'separate_rim'):
            with self.subTest(preset=preset):
                design = generate('worm', {'variant': 'za', 'construction_preset': preset})
                self.assertFalse(solidcraft_za.supported(design))

    def test_za_hub_links_the_generated_step_and_regenerates_with_the_saved_preset(self):
        parameters = {'variant': 'za', 'construction_preset': 'hub',
                      'teeth': 18, 'length': 8, 'journal_length': 0, 'width': 5}
        design = generate('worm', parameters)
        client = Mock()
        state = {'rows': {}, 'timeline': []}
        client.call.side_effect = lambda _: {'marker': len(state['timeline']), 'timeline': state['timeline']}

        def commands(steps):
            for step in steps:
                row = step['params']
                expression = row['expression']
                state['rows'][row['name']] = {
                    'name': row['name'], 'expression': expression, 'value': float(expression.split()[0])}
            return {}

        def execute(command, **params):
            if command == 'document.revision':
                return {'document_id': 'test'}
            if command == 'parameters.list':
                return {'parameters': list(state['rows'].values())}
            if command == 'edit.checkpoint':
                return {'checkpoint': 'test'}
            if command == 'file.insert_step':
                self.assertTrue(params['link'])
                state['file'] = Path(params['path'])
                state['timeline'].append({'id': 1, 'rolled_back': False})
                self.assertEqual(state['file'].read_text().count('CLOSED_SHELL('), 2)
                return {'component': 'link', 'feature': 1}
            if command == 'inspect.measure':
                values = dict(parameters, width=state.get('width', parameters['width']))
                expected, _ = _transfer_parts(generate('worm', values))
                return {'bodies': [dict(name=name, closed=True, volume_mm3=signature(part)['volume_mm3'])
                                   for name, part in zip(params['bodies'], expected, strict=True)]}
            if command == 'component.metadata.set':
                state['metadata'] = json.dumps(params['values'])
            if command == 'component.metadata':
                return {'metadata': json.loads(state['metadata'])}
            if command == 'component.links':
                return {'links': [{'component': 'link', 'file': str(state['file'])}]}
            if command == 'component.list':
                return {'components': []}
            if command == 'selection.get':
                return {'items': []}
            return {}

        client.execute_commands.side_effect = commands
        client.execute.side_effect = execute
        with TemporaryDirectory() as tmp, patch.object(solidcraft_link, 'data_dir', return_value=Path(tmp)), \
                patch.object(solidcraft_link, '_insert_za', side_effect=AssertionError('Native ZA loses the hub.')):
            result = solidcraft_link.insert(client, design)
            self.assertEqual(result['mode'], 'linked')
            record = json.loads(state['metadata'])[solidcraft_link.METADATA_KEY]
            self.assertEqual(record['parameters']['construction_preset'], 'hub')
            state['width'] = 6
            state['rows'][record['bindings']['width']['name']].update(expression='6 mm', value=6)
            self.assertIsNotNone(solidcraft_link.regenerate(client))
            updated = json.loads(state['metadata'])[solidcraft_link.METADATA_KEY]
            self.assertEqual(updated['parameters']['construction_preset'], 'hub')
            self.assertEqual(updated['parameters']['width'], 6)
            self.assertNotEqual(updated['asset_sha256'], record['asset_sha256'])

    def test_mixed_link_keeps_stage_count_fixed_and_stage_dimensions_editable(self):
        design = generate('planetary', {'variant': 'mixed'})
        bindings = _bindings(design, ())
        record = solidcraft_link._parameter_record(design, bindings)
        self.assertEqual(record['parameters']['stage_count'], 3)
        self.assertNotIn('stage_count', bindings)
        self.assertNotIn('kind3', bindings)
        self.assertEqual(bindings['module3']['unit'], 'mm')
        self.assertIn('wheel3', bindings)
        rows = {b['name']: {'expression': str(design.values[key]), 'value': design.values[key]}
                for key, b in bindings.items()}
        record['baseline'] = solidcraft_link._baseline(bindings, rows)
        rows[bindings['module3']['name']].update(expression='1.6 mm', value=1.6)
        values, changes = _selected_values(record, rows)
        rebuilt = solidcraft_link._generate_update(record, values, changes)
        self.assertEqual(changes, {'module3': '1.6'})
        self.assertEqual(rebuilt.values['stage_count'], 3)
        self.assertEqual(rebuilt.values['module3'], 1.6)
        self.assertEqual(_bindings(rebuilt, ()), bindings)

    def test_existing_mixed_link_rejects_an_edit_to_its_old_stage_count_parameter(self):
        design = generate('planetary', {'variant': 'mixed'})
        bindings = dict(_bindings(design, ()), stage_count={'name': 'PlanetaryStageCount1', 'unit': ''})
        record = solidcraft_link._parameter_record(design, bindings)
        rows = {b['name']: {'name': b['name'], 'expression': str(design.values[key]), 'value': design.values[key]}
                for key, b in bindings.items()}
        record.update(schema=solidcraft_link.SCHEMA, source_feature=1,
                      baseline=solidcraft_link._baseline(bindings, rows))
        client = Mock()
        client.call.return_value = {'timeline': [{'id': 1, 'rolled_back': False}]}

        def execute(command, **params):
            return {
                'component.links': {'links': [{'component': 'link'}]},
                'component.metadata': {'metadata': {solidcraft_link.METADATA_KEY: record}},
                'component.list': {'components': []},
                'selection.get': {'items': []},
                'parameters.list': {'parameters': list(rows.values())},
            }.get(command, {})

        client.execute.side_effect = execute
        self.assertIsNone(solidcraft_link.regenerate(client))
        rows['PlanetaryStageCount1'].update(expression='4', value=4)
        with self.assertRaisesRegex(ValueError, 'stage count'):
            solidcraft_link.regenerate(client)

    def test_za_regeneration_moves_loft_sections_and_keeps_their_parameters(self):
        standard = generate('worm', {'variant': 'za'})
        wider = generate('worm', {'variant': 'za', 'width': 11.4})
        token = '0123456789'
        prefix = f'Za{token}'
        bindings = _bindings(standard, ())
        plan = solidcraft_za.compile(standard, bindings, token)
        rows = {step['params']['name']: step['params'] for step in plan['commands']
                if step['command'] == 'parameters.add'}
        fractions = [float(rows[f'{prefix}S{i}Fraction']['expression'])
                     for i in range(1, solidcraft_za.SECTIONS + 1)]
        self.assertEqual(fractions, sorted(set(fractions)))
        self.assertEqual(fractions[0], -.5)
        self.assertEqual(fractions[-1], .5)
        self.assertLess(fractions[-1] - fractions[-2], fractions[len(fractions)//2 + 1])
        changes = solidcraft_za.updates(wider, bindings, token, rows, solidcraft_za.LOFT_LAYOUT)
        changed = {step['params']['name'] for step in changes}
        self.assertIn(f'{prefix}S2Fraction', changed)
        self.assertLessEqual(changed, rows.keys())

        legacy = {step['params']['name'] for step in solidcraft_za.updates(wider, bindings, token, {}, 1)}
        self.assertIn(f'{prefix}S5P49Y', legacy)
        self.assertNotIn(f'{prefix}S6P1X', legacy)
        self.assertFalse(any(name.endswith('Fraction') for name in legacy))

    def test_every_variant_has_unique_named_parameters(self):
        for family in FAMILIES:
            for variant in VARIANTS.get(family, {None: ''}):
                with self.subTest(family=family, variant=variant):
                    design = SimpleNamespace(family=family, values=defaults(family, variant))
                    first = _bindings(design, ())
                    self.assertTrue(first)
                    existing = {binding['name'].lower() for binding in first.values()}
                    second = _bindings(design, existing)
                    names = {binding['name'].lower() for binding in second.values()}
                    self.assertEqual(len(names), len(second))
                    self.assertTrue(names.isdisjoint(existing))

    def test_only_changed_parameters_replace_exact_decimal_sources(self):
        values = validate('double', {'width': '10.00000000000000001', 'module': '2.00000000000000001'})
        bindings = {
            'width': {'name': 'DoubleHelicalFaceWidth1', 'unit': 'mm'},
            'module': {'name': 'DoubleHelicalModule1', 'unit': 'mm'},
        }
        baseline = {'width': ['10.00000000000000001 mm', 10], 'module': ['2.00000000000000001 mm', 2]}
        record = {'parameters': values, 'bindings': bindings, 'baseline': baseline}
        rows = {
            'DoubleHelicalFaceWidth1': {'expression': '12.00000000000000001 mm', 'value': 12},
            'DoubleHelicalModule1': {'expression': baseline['module'][0], 'value': 2},
        }
        updated, changes = _selected_values(record, rows)
        self.assertEqual(changes, {'width': '12.00000000000000001'})
        self.assertEqual(updated[SOURCE_KEY], {'module': '2.00000000000000001'})
        self.assertIn('width', values[SOURCE_KEY])

    def test_references_are_recomputed_and_missing_parameters_are_rejected(self):
        record = {
            'parameters': {'width': 10},
            'bindings': {'width': {'name': 'FrameWidth1', 'unit': 'mm'}},
            'baseline': {'width': ['2 * depth', 10]},
        }
        rows = {'FrameWidth1': {'expression': '2 * depth', 'value': 12}}
        self.assertEqual(_selected_values(record, rows), ({'width': 12}, {'width': 12}))
        with self.assertRaisesRegex(ValueError, 'FrameWidth1'):
            _selected_values(record, {})

    def test_worm_transfer_keeps_source_sections_and_closed_body(self):
        for variant in ('za', 'zi'):
            with self.subTest(variant=variant):
                design = generate('worm', {'variant': variant})
                screw, wheel = design.parts
                parts, sampling = _transfer_parts(design)
                self.assertIs(parts[0], screw)
                exported = parts[1]
                self.assertLess(signature(exported)['faces'], signature(wheel)['faces'])
                self.assertLessEqual(signature(exported)['faces'], 87000)
                self.assertLessEqual(sampling['axial_station_deviation_mm'], .015)
                self.assertTrue(all(station in wheel.stations for station in exported.stations))
                self.assertEqual(exported.stations[0], wheel.stations[0])
                self.assertEqual(exported.stations[-1], wheel.stations[-1])

    def test_worm_transfer_keeps_the_explicit_hub_mesh_and_its_sampling_report(self):
        design = generate('worm', {'variant': 'za', 'construction_preset': 'hub',
                                   'teeth': 18, 'length': 8, 'journal_length': 0, 'width': 5})
        with patch.object(solidcraft_link, 'TRANSFER_FACE_BUDGET', 40000):
            exported, sampling = _transfer_parts(design)
        self.assertEqual(sampling['axial_station_deviation_mm'], 0)
        self.assertIs(exported[1].stations, design.parts[1].stations)

    def test_dense_variants_fit_the_transfer_budget(self):
        for family, variant in (('bevel', 'herringbone'), ('internal', 'double'), ('wolfrom', 'double')):
            with self.subTest(family=family, variant=variant):
                design = generate(family, {'variant': variant})
                parts, sampling = _transfer_parts(design)
                self.assertEqual([part.name for part in parts], [part.name for part in design.parts])
                self.assertLessEqual(max(signature(part)['faces'] for part in parts), 88000)
                self.assertLessEqual(sampling['axial_station_deviation_mm'], .02)
                self.assertLessEqual(sampling['adjusted_sweep_tolerance_mm'], .08)

    def test_source_measurement_restores_the_timeline_after_downstream_machining(self):
        client = Mock()
        client.execute.side_effect = [{}, {'bodies': []}, {}]
        current = {'marker': 2, 'timeline': [{'id': 4}, {'id': 8}],
                   'bodies': [{'name': 'Shaft', 'feature': 4}]}
        with self.assertRaisesRegex(ValueError, 'expected volume'):
            _measure_source(client, {'Shaft': 8.}, 4, current)
        self.assertEqual(client.execute.call_args_list, [
            call('timeline.rollback', feature=4),
            call('inspect.measure', bodies=['Shaft']),
            call('timeline.rollback', position=2),
        ])
