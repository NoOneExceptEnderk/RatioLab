# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Live construction, schema and project round trips through both APIs."""
import json
import sys
import tempfile
import unittest
from math import cos, pi
from pathlib import Path

import cad_contract
import geometry
import mixed_train
from construction_presets import choices
from engineering import report_text
from geometry_quality import project
from motion import update_operating_rates
from parameter_errors import ParameterError
from ratiolab_agent import AgentError, AgentService, checked_parameters

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'webapp'))
from engine_bridge import BridgeError, Engine


class MixedSchemaTests(unittest.TestCase):
    def test_categorical_preset_availability_uses_the_current_assembly(self):
        for family, context, excluded in (
            ('differential', {'carrier_style': 'split'}, {'cage', 'windowed'}),
            ('cycloidal', {'bearing_mode': 'shaft'}, {'two_sided_pin_support'}),
        ):
            with self.subTest(family=family):
                choices_by_default = choices(family)
                self.assertTrue(excluded <= choices_by_default.keys())
                allowed = choices_by_default.keys() - excluded
                self.assertEqual(choices(family, values=context).keys(), allowed)
                self.assertEqual(choices(family).keys(), choices_by_default.keys())

    def test_web_and_agent_schemas_filter_presets_with_real_parameters(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = AgentService(tmp)
            for family, context, allowed in (
                ('differential', {'carrier_style': 'split'}, {'standard'}),
                ('cycloidal', {'bearing_mode': 'shaft'}, {'standard', 'lobed', 'skeleton'}),
            ):
                with self.subTest(family=family):
                    schema = Engine().call('schema', dict(family=family, parameters=context))
                    field = next(option for option in schema['options'] if option['key'] == 'construction_preset')
                    self.assertEqual({choice['value'] for choice in field['choices']}, allowed)
                    options = agent.discover(family, parameters=context)['options']
                    self.assertEqual(set(options['construction_preset']['enum']), allowed)

    def test_incompatible_preset_reports_both_fields_in_validation(self):
        engine = Engine()
        for family, key, value, preset in (
            ('differential', 'carrier_style', 'split', 'cage'),
            ('differential', 'carrier_style', 'split', 'windowed'),
            ('cycloidal', 'bearing_mode', 'shaft', 'two_sided_pin_support'),
        ):
            with self.subTest(family=family, preset=preset):
                supplied = {key: value, 'construction_preset': preset}
                fields = ['construction_preset', key]
                for check in (geometry.validate, lambda f, v: engine.call('validate', dict(family=f, parameters=v))):
                    with self.assertRaises(ParameterError) as caught:
                        check(family, supplied)
                    self.assertEqual(caught.exception.record()['fields'], fields)
                    self.assertEqual(caught.exception.code, 'invalid_parameters')
                with self.assertRaises(AgentError) as caught:
                    checked_parameters(family, supplied)
                self.assertEqual(caught.exception.code, 'invalid_parameters')
                self.assertEqual(caught.exception.details['diagnostic']['fields'], fields)

    def test_live_schema_and_defaults(self):
        context = {'variant': 'mixed'}
        schema = Engine().call('schema', dict(family='planetary', parameters=context))
        numeric = {field['key']: field for field in schema['fields']}
        options = {field['key']: field for field in schema['options']}
        self.assertEqual(list(numeric), [spec[0] for spec in mixed_train.specs()])
        self.assertEqual(numeric['sun1']['type'], 'integer')
        self.assertEqual(set(options), {'variant', *mixed_train.options()})
        self.assertTrue(all(field['help'] for field in [*numeric.values(), *options.values()]))
        self.assertFalse(schema['bearing_supported'])
        self.assertFalse(schema['hardware_supported'])
        defaults = geometry.defaults('planetary', 'mixed')
        # A new editor draft starts at 500 rpm. Imported mixed trains without
        # an explicit input speed retain the original generator default.
        self.assertEqual(defaults['input_rpm'], 3000)
        self.assertEqual(schema['defaults'], dict(defaults, input_rpm=500))
        self.assertEqual(defaults['kind3'], 'parallel')
        self.assertEqual(defaults['link4'], 'plain')
        self.assertEqual(geometry.generate('planetary', defaults).quality, {})

    def test_rpc_scope_and_legacy_cross_style_fields(self):
        engine = Engine()
        for supplied in ({'body1': 'cage'}, {'module1': 2},
                         {'variant': 'mixed', 'bearing_mode': 'manual'},
                         {'variant': 'mixed', 'stage_gap': 2},
                         {'variant': 'mixed', 'construction_preset': 'standard'}):
            with self.subTest(supplied=supplied):
                with self.assertRaises((BridgeError, ParameterError)):
                    engine.call('validate', dict(family='planetary', parameters=supplied))
                with self.assertRaises(AgentError):
                    checked_parameters('planetary', supplied)
        for check in (checked_parameters, lambda family, parameters:
                      engine.call('validate', dict(family=family, parameters=parameters))['values']):
            self.assertEqual(check('double', {'variant': 'joined', 'gap': 0})['variant'], 'joined')

    def test_preset_registry_and_direct_cad(self):
        self.assertEqual(choices('planetary', 'mixed'), {})
        self.assertIn('double_hub', choices('parallel', 'spur'))
        for variant in geometry.PARALLEL_MULTISTAGE_VARIANTS:
            with self.subTest(variant=variant):
                self.assertNotIn('double_hub', choices('parallel', variant))
                schema = Engine().call('schema', dict(family='parallel', parameters={'variant': variant}))
                preset = next(field for field in schema['options'] if field['key'] == 'construction_preset')
                self.assertNotIn('double_hub', {choice['value'] for choice in preset['choices']})
                with self.assertRaises(ParameterError):
                    geometry.validate('parallel', dict(variant=variant, construction_preset='double_hub'))
        for invalid in ([], {}, 0, None):
            with self.subTest(invalid=invalid), self.assertRaises(ParameterError):
                geometry.validate('planetary', {'construction_preset': invalid})
        with self.assertRaises(ParameterError):
            geometry.generate('planetary', {'variant': 'mixed', 'construction_preset': 'standard'})
        for family, preset in (('spur', 'webbed'), ('rack', 'counterbore')):
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, 'construction preset'):
                cad_contract.create(family, {'construction_preset': preset})

    def test_agent_discovery_transition_and_exact_project_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            agent = AgentService(root)
            self.assertNotIn('body1', agent.discover('planetary')['options'])
            discovered = agent.discover('planetary', 'mixed')
            self.assertIn('body1', discovered['options'])
            self.assertFalse(discovered['bearing_catalog_supported'])
            self.assertFalse(discovered['hardware_catalog_supported'])
            self.assertEqual(discovered['bearings'], {})
            ordinary = agent.project_create('planetary')
            exact = '31.000000000000000000001'
            mixed = agent.project_update(ordinary['handle'], ordinary['revision'],
                                         dict(variant='mixed', stage_count=1, body1='single_disc',
                                              input_rpm=31, _decimal_inputs={'input_rpm': exact}))
            self.assertEqual(mixed['parameters']['_decimal_inputs'], {'input_rpm': exact})
            saved = agent.project_save(mixed['handle'], mixed['revision'], 'mixed.json')
            reopened = agent.project_open('mixed.json')
            self.assertEqual(reopened['parameters'], mixed['parameters'])
            updated = agent.project_update(reopened['handle'], reopened['revision'], {'input_rpm': 0})
            self.assertNotIn('_decimal_inputs', updated['parameters'])
            ordinary = agent.project_update(saved['handle'], saved['revision'], {'variant': 'spur'})
            self.assertNotIn('stage_count', ordinary['parameters'])
            self.assertNotIn('body1', ordinary['parameters'])
            restored = agent.project_history(ordinary['handle'], ordinary['revision'], 'undo')
            self.assertEqual(restored['parameters'], mixed['parameters'])

    def test_failed_import_preserves_mixed_document(self):
        engine = Engine()
        live = engine.call('generate', dict(family='planetary', parameters={'variant': 'mixed', 'stage_count': 1}))
        before = engine.design, engine.plan, engine.design_id
        engine.call('export', dict(design_id=live['design_id'], kind='project'))
        buffers = list(engine.buffers)
        for variant in ('mixed', 'spur'):
            with self.subTest(variant=variant), self.assertRaises((BridgeError, ParameterError)):
                engine.call('import_project', dict(project=dict(
                    format='solidcraft-riduttori/1', family='planetary',
                    parameters={'variant': variant, 'bore': -1})))
            self.assertEqual((engine.design, engine.plan, engine.design_id), before)
            self.assertEqual(engine.buffers, buffers)

    def test_rpm_patch_sources_validate_and_preserve_unrelated_values(self):
        engine = Engine()
        design = geometry.generate('planetary', dict(variant='mixed', kind1='parallel', stage_count=1,
                                                     input_rpm='-0.15000000000000000037',
                                                     angle1='137.500000000000000001'))
        imported = engine.call('import_project', dict(project=json.loads(json.dumps(project(design)))))
        args = dict(design_id=imported['design_id'], phase=1, rpm_patch={'input_rpm': 0})
        for sources in ({'input_rpm': '1'}, {'angle1': '0'}, {'rpm': '0'}, {'input_rpm': []},
                        {'input_rpm': 10**400}):
            with self.subTest(sources=sources), self.assertRaises((BridgeError, ParameterError)):
                engine.call('rates', dict(args, rpm_sources=sources))
            self.assertEqual(engine.design_id, imported['design_id'])
        stopped = engine.call('rates', args)
        self.assertEqual(stopped['values']['_decimal_inputs'], {'angle1': '137.500000000000000001'})
        self.assertEqual(stopped['analysis']['output']['rpm'], 0)
        self.assertEqual(imported['values']['_decimal_inputs']['input_rpm'], '-0.15000000000000000037')


class MixedCoreTests(unittest.TestCase):
    def test_child_diagnostics_preserve_shared_and_stage_fields(self):
        for bore, module, fields in ((1, 2, {'bore'}), (6, 1, {'bore', 'module1', 'planet1', 'sun1'})):
            with self.subTest(bore=bore), self.assertRaises(ParameterError) as failure:
                geometry.generate('planetary', dict(variant='mixed', stage_count=1, bore=bore, module1=module))
            self.assertEqual(set(failure.exception.fields), fields)
            if bore == 1:
                self.assertEqual(failure.exception.limits['bore']['lower'], 2)

    def test_report_and_rate_update_use_final_stage_speed(self):
        design = geometry.generate('planetary', dict(variant='mixed', input_rpm=31,
                                                     body1='single_disc', body2='cage'))
        self.assertEqual(design.analysis['output']['rpm'], -0.93)
        self.assertIn('Nominal output -0.93 rpm', report_text(design))
        self.assertEqual([mesh['stage'] for mesh in design.analysis['meshes']], [1, 1, 2, 2, 3])
        self.assertTrue(any(line.startswith('Stage 1: Single-disc') for line in design.requirements))
        self.assertTrue(any(line.startswith('Stage 2: Cage bridge') for line in design.requirements))
        self.assertFalse(any('catalog' in line for line in design.requirements))
        self.assertIn('Stage 1: Single-disc', report_text(design))
        self.assertTrue(any(line.startswith('Stage 3 · mesh 5:') for line in design.metrics))
        updated = update_operating_rates(design, dict(design.values, input_rpm=43))
        self.assertEqual(updated.analysis['output']['rpm'], -1.29)
        self.assertIn('Nominal output -1.29 rpm', report_text(updated))

    def test_large_bore_only_refines_mixed_bearing_envelope_holes(self):
        sizes = dict(bore=99, width=13.7)
        mixed = geometry.generate('planetary', dict(sizes, variant='mixed', stage_count=1,
                                  module1=5, sun1=40, planet1=36))
        ordinary = geometry.generate('planetary', dict(sizes, module=5, sun=40, planet=36, planets=4, pressure=25))
        for part in (p for p in mixed.parts if p.bom_kind in ('carrier_bearing', 'end_bearing')):
            (x, y, radius) = geometry.circle_info(part.holes[0])
            self.assertAlmostEqual(radius, 49.52)
            self.assertGreater(radius * cos(pi / len(part.holes[0])), 49.5)
            child = next(p for p in ordinary.parts if p.name == part.name or f'S1_{p.name}' == part.name)
            self.assertEqual(len(part.outer), len(child.outer))
            self.assertEqual(len(child.holes[0]), 96)
