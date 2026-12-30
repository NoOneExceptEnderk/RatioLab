# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Direct drive cards retain physical controls, project history and catalog drafts."""
from copy import deepcopy
import unittest
import test_workspace_theme_preferences as fixtures
from test_workspace_theme_preferences import pump, wait_until
from geometry import generate
from kinematics import TRIPLES, options
from model_catalog_ui import Catalog
from gui_workflow import _descendants


class DirectSidebarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp=fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps=fixtures.WorkspaceThemePreferencesTests.close_apps
    launch=fixtures.WorkspaceThemePreferencesTests.launch

    def load(self,app,family,**parameters):
        design=generate(family,parameters)
        app.load_config_data(dict(format='solidcraft-riduttori/1',family=family,parameters=design.values))
        self.assertTrue(wait_until(lambda:app.design and app.design.family==family and not app.pending and not app._geometry_waiting))

    def test_launch_and_reactivation_open_workspace_without_catalog(self):
        app=self.launch()
        self.assertIsNone(getattr(app,'model_catalog',None))
        self.assertEqual(app.get_windows(),[app.win])
        before=deepcopy(app.project_snapshot())
        from model_catalog_ui import show
        show(app);pump(.05)
        picker=app.model_catalog
        self.assertTrue(picker.window.get_visible())
        picker.choose('planetary','double')
        app.activate();pump(.05)
        self.assertIsNone(app.model_catalog)
        self.assertFalse(picker.window.get_visible())
        self.assertEqual(app.project_snapshot(),before)

    def test_card_selection_uses_real_motion_and_undo_preserves_exact_fields(self):
        app=self.launch();self.load(app,'parallel')
        app.inputs['module'].set_text('2.000000000012345')
        app.inputs['module'].emit('activate')
        self.assertTrue(wait_until(lambda:not app.pending and not app._geometry_waiting))
        snapshot=deepcopy(app.project_snapshot())
        self.assertEqual(set(app.io_mode_buttons),{'forward','reverse'})
        self.assertTrue(all(b.has_css_class('drive-member-card') for b in app.io_mode_buttons.values()))
        reset = lambda: next((w for w in app.io_box if w.has_css_class('drive-reset')), None)
        self.assertIsNone(reset())
        self.assertEqual(app.io_box.get_last_child().get_last_child().get_text(),'Wheel')
        app.io_mode_buttons['reverse'].set_active(True)
        self.assertIsNotNone(reset())
        self.assertEqual(reset().get_prev_sibling().get_last_child().get_text(),'Pinion')
        self.assertTrue(wait_until(lambda:app.design.values['io_scheme']=='reverse' and not app.pending and not app._geometry_waiting))
        self.assertAlmostEqual(app.design.analysis['output']['rpm'],-4500)
        self.assertEqual(app.inputs['module'].get_text(),'2.000000000012345')
        app.undo_project();pump(.1)
        self.assertEqual(app.project_snapshot(),snapshot)
        self.assertTrue(app.io_mode_buttons['forward'].get_active())
        self.assertIsNone(reset())

    def test_three_member_selectors_retain_all_six_permutations_and_both_stages(self):
        app=self.launch()
        for family in TRIPLES:
            self.load(app,family)
            self.assertEqual(len(options(family)),6)
            members = list(TRIPLES[family])
            seen = set()
            for index, fixed in enumerate(members):
                roles = app.io_role_selectors['io_scheme']
                self.assertEqual(list(roles), ['fixed', 'input'])
                self.assertEqual(roles['fixed'].get_model().get_n_items(), 3)
                original = app.read_values()['io_scheme'].split('_')
                roles['fixed'].set_selected(index)
                self.assertEqual(app.read_values()['io_scheme'].split('_')[0],
                                 original[2] if fixed == original[0] else original[0])
                drivers = [m for m in members if m != fixed]
                for i, driver in enumerate(drivers):
                    selector = app.io_role_selectors['io_scheme']['input']
                    self.assertEqual(selector.get_model().get_n_items(), 2)
                    selector.set_selected(i)
                    expected = '_'.join([driver, drivers[1-i], fixed])
                    self.assertEqual(app.read_values()['io_scheme'], expected)
                    self.assertTrue(wait_until(lambda: app.design and app.design.values['io_scheme']==expected
                                               and not app.pending and not app._geometry_waiting))
                    seen.add(expected)
            self.assertEqual(seen, set(options(family)))
            self.assertFalse(any(w.has_css_class('drive-member-card') for w in _descendants(app.io_box)))
        self.load(app,'planetary',variant='two_stage')
        self.assertEqual(set(app.io_role_selectors),{'io_scheme','io_scheme2'})
        before=app.read_values()['io_scheme']
        app.io_role_selectors['io_scheme2']['input'].set_selected(1)
        pump(.1)
        self.assertEqual(app.read_values()['io_scheme'],before)
        self.assertNotEqual(app.read_values()['io_scheme2'],before)

    def test_illustrated_catalog_is_transactional_and_header_tracks_variants(self):
        app = self.launch()
        for family, old, selected in (('parallel', 'three_stage_helical', 'helical'),
                                      ('planetary', 'two_stage_double', 'double'),
                                      ('planetary', 'mixed', 'spur')):
            with self.subTest(family=family, variant=old):
                self.load(app, family, variant=old)
                before = deepcopy(app.project_snapshot())
                header = app.catalog_summary.get_text()
                self.assertFalse(app.find_combinations_button.get_sensitive())
                app.catalog_button.emit('clicked')
                picker = app.model_catalog
                self.assertEqual(picker.variant, selected)
                picker.window.close();pump(.05)
                self.assertEqual(app.project_snapshot(), before)
                self.assertEqual(app.catalog_summary.get_text(), header)
                app.catalog_button.emit('clicked')
                app.model_catalog.commit()
                self.assertTrue(wait_until(lambda: app.design and app.design.values.get('variant')==selected and not app._geometry_waiting))
                self.assertFalse(app.variant_box.get_visible())
                self.assertTrue(app.find_combinations_button.get_sensitive())
                self.assertIsNotNone(app.catalog_picture.get_paintable())
                if family == 'parallel':
                    self.assertIn('3 stages', header)
                    self.assertIn('1 stage', app.catalog_summary.get_text())
                    self.assertIn('Helical', app.catalog_summary.get_text())
                app.undo_project();pump(.1)
                self.assertEqual(app.project_snapshot(), before)
                self.assertEqual(app.catalog_summary.get_text(), header)
                self.assertFalse(app.find_combinations_button.get_sensitive())

    def test_fixed_and_differential_topologies_are_not_binary_cards(self):
        app=self.launch()
        for family in ('wolfrom','differential'):
            self.load(app,family)
            self.assertFalse(any(w.has_css_class('drive-member-card') for w in _descendants(app.io_box)))
        self.assertEqual(set(app.io_mode_buttons),{'tilt','spin','combined'})
        self.assertTrue(app.inputs['input_b_rpm'].is_ancestor(app.io_box.get_first_child()))
        self.load(app,'differential',configuration='classic')
        self.assertTrue(app.inputs['output_difference_rpm'].is_ancestor(app.io_box.get_first_child()))

    def test_printed_cycloid_and_rack_have_only_physical_choices(self):
        from printed_shaft import PRESET
        app = self.launch()
        self.load(app,'cycloidal',**dict(PRESET,eccentric_design='fdm_bolted'))
        roles = app.io_role_selectors['io_scheme']
        self.assertEqual(list(roles), ['fixed'])
        fixed = roles['fixed']
        self.assertEqual(fixed.get_model().get_n_items(), 2)
        fixed.set_selected(1-fixed.get_selected())
        self.assertEqual(app.read_values()['io_scheme'], 'eccentric_ring_output')
        reset = next(w for w in app.io_box if w.has_css_class('drive-reset'))
        reset.emit('clicked')
        self.assertEqual(app.read_values()['io_scheme'], 'eccentric_output_ring')
        self.load(app,'rack')
        self.assertTrue(app.io_frame.get_visible())
        self.assertFalse(app.io_role_selectors or app.io_mode_buttons)
        travel = app.design.analysis['rack']['travel_limits_mm'][1]
        remaining = app.io_box.get_last_child().get_last_child()
        self.assertEqual(remaining.get_text().count(f'{travel:.3f} mm'), 2)
        app.canvas.seek_motion_phase(app.canvas.motion_plan.phase_limits[1])
        self.assertEqual(remaining.get_text().splitlines(), [f'−X   {2*travel:.3f} mm', '+X   0.000 mm'])
        app.canvas.reset_motion()
        self.assertEqual(remaining.get_text().count(f'{travel:.3f} mm'), 2)
