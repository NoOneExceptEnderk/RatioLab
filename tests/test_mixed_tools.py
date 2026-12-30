# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Search, capability, BOM and packaging boundaries of the mixed multistage train."""
import importlib.util
import tomllib
import unittest
from pathlib import Path

import bom
import bom_view
import mixed_train
import search_assembly
import tool_capabilities
from combination_search import Settings, search
from quick_combination_search import quick_search

ROOT = Path(__file__).resolve().parents[1]


def mixed_base(**overrides):
    return mixed_train.normalize(dict({'stage_count': 1}, **overrides))


class EnumerationTests(unittest.TestCase):
    def test_ordinary_variants_exclude_mixed(self):
        variants = search_assembly.available_variants('planetary', 'spur')
        self.assertNotIn('mixed', variants)
        self.assertIn('spur', variants)
        # Even when the current design is mixed, ordinary enumeration stays clean.
        from_mixed = search_assembly.available_variants('planetary', 'mixed')
        self.assertNotIn('mixed', from_mixed)
        self.assertTrue(from_mixed)

    def test_direct_construction_request_rejects_mixed(self):
        from geometry import defaults
        base = defaults('planetary', 'spur')
        with self.assertRaises(ValueError):
            search_assembly.fixed_assembly('planetary', base, 'mixed', {})


class SearchApiTests(unittest.TestCase):
    def test_advanced_search_rejects_mixed_base(self):
        base = mixed_base(stage_count=2, kind1='planetary', kind2='parallel')
        with self.assertRaises(ValueError) as caught:
            search('planetary', base, {'module': (2, 2.5)})
        self.assertIn('mixed', str(caught.exception).lower())

    def test_quick_search_rejects_mixed_variant_and_base(self):
        from geometry import defaults
        with self.assertRaisesRegex(ValueError, 'Mixed'):
            quick_search('planetary', defaults('planetary', 'spur'), ['mixed'], {}, Settings())
        # A mixed document may never seed an ordinary quick search either.
        with self.assertRaisesRegex(ValueError, 'Mixed'):
            quick_search('planetary', mixed_base(), ['spur'], {}, Settings())


class CapabilityTests(unittest.TestCase):
    def test_mixed_capabilities_do_not_need_ordinary_planetary_fields(self):
        design = mixed_train.generate(mixed_base(stage_count=1, kind1='planetary'))
        caps = tool_capabilities.capabilities(design)
        self.assertFalse(caps['search']['available'])
        self.assertTrue(caps['components']['available'])
        self.assertFalse(caps['backlash']['available'])


class BomTextTests(unittest.TestCase):
    def test_mixed_stage_rows_report_type_speeds_and_ratio(self):
        design = mixed_train.generate(mixed_base(stage_count=2, kind1='planetary',
                                                 kind2='parallel', input_rpm=3000))
        text = bom.as_text(bom.build(design))
        self.assertIn('planetary', text)
        self.assertIn('parallel', text)
        # 3000 → 900 rpm through the 10/3 planetary stage, then −300 rpm
        # through the 18:54 pair; total input/output ratio −10.
        self.assertIn('Stage 1: planetary; input +3000 rpm; output +900 rpm; ratio +3.33333', text)
        self.assertIn('Stage 2: parallel; input +900 rpm; output -300 rpm; ratio -3', text)


class BomQuantityTests(unittest.TestCase):
    def test_pin_quantities_follow_actual_planetary_stages(self):
        design = mixed_train.generate(mixed_base(stage_count=2, kind1='planetary',
                                                 kind2='planetary', planets1=4, planets2=3))
        rows = bom_view.build(design)['rows']
        pins = [row for row in rows if row['kind'] == 'planet_pin']
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0]['quantity'], 7)
        # The basis must name both stage counts explicitly; no silent
        # 'planets per stage × stages' shortcut and no unnumbered planets.
        basis = pins[0]['count_basis']
        self.assertEqual(basis, 'Stage 1: 4 + Stage 2: 3 = 7')

    def test_different_pin_sizes_have_their_own_stage_quantities(self):
        from geometry import circle
        design = mixed_train.generate(mixed_base(stage_count=3, kind2='parallel',
                                                 kind3='planetary', planets3=3))
        # Current mixed stages share bore and width. Give stage 3 a different
        # actual journal diameter to exercise per-size reporting independently.
        for part in design.parts:
            if part.bom_kind == 'planet_pin' and part.port['stage'] == 3:
                part.outer = circle(2.5, 48)
        pins = [row for row in bom_view.build(design)['rows'] if row['kind'] == 'planet_pin']
        self.assertCountEqual([(row['quantity'], row['count_basis']) for row in pins],
                              [(4, 'Stage 1: 4'), (3, 'Stage 3: 3')])
        self.assertEqual(len({row['dimensions'] for row in pins}), 2)

    def test_ordinary_planetary_basis_is_unchanged(self):
        from geometry import generate
        design = generate('planetary', {})
        rows = bom_view.build(design)['rows']
        pins = [row for row in rows if row['kind'] == 'planet_pin']
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0]['count_basis'], '3 planets per stage × 1 stages = 3')


class PackagingTests(unittest.TestCase):
    def test_web_modules_include_shared_new_modules_without_gtk(self):
        spec = importlib.util.spec_from_file_location('build_webapp_lists',
                                                      ROOT/'scripts/build-webapp.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        for name in ('mixed_train', 'construction_presets', 'construction_core', 'construction_other'):
            self.assertIn(name, builder.MODULES, name)
        # The GTK stage editor never ships to the browser bundle.
        self.assertNotIn('mixed_ui', builder.MODULES)

    def test_desktop_packaging_lists_every_new_module(self):
        data = tomllib.loads((ROOT/'pyproject.toml').read_text(encoding='utf-8'))
        modules = set(data['tool']['setuptools']['py-modules'])
        for name in ('mixed_train', 'mixed_ui', 'construction_presets',
                     'construction_core', 'construction_other'):
            self.assertIn(name, modules, name)


if __name__ == '__main__':
    unittest.main()
