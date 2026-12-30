# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Motion controls remain usable in a narrow sidebar without changing the model."""
from copy import deepcopy
import unittest
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,GLib
import test_workspace_theme_preferences as fixtures
from geometry import generate
from gui_workflow import _descendants, show_page
from ratiolab_checks import _wait_for_frame


class MotionLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp=fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps=fixtures.WorkspaceThemePreferencesTests.close_apps
    launch=fixtures.WorkspaceThemePreferencesTests.launch

    def load(self,app,family,**values):
        d=generate(family,values)
        app.load_config_data(dict(format='solidcraft-riduttori/1',family=family,parameters=d.values))
        self.assertTrue(fixtures.wait_until(lambda:app.design and not app.pending and not app._geometry_waiting))
        show_page(app,'motion');app.io_frame.set_expanded(True)

    def test_new_projects_and_fresh_models_start_at_half_speed_scale(self):
        from model_catalog_ui import apply_selection
        app = self.launch()

        def check_speed(value):
            self.assertTrue(fixtures.wait_until(lambda: app.design and not app.pending and not app._geometry_waiting))
            self.assertEqual(app.motion_rpm, value)
            self.assertEqual(app.design.values['input_rpm'], value)
            self.assertEqual(float(app.motion_speed_text.get_text()), value)
            self.assertEqual(app.motion_speed.get_value(), min(abs(value), 1000))
            self.assertEqual(app.motion_direction.get_active(), value < 0)

        check_speed(500)
        self.assertFalse(app.document.dirty)
        self.load(app, 'parallel', input_rpm=-2800)
        check_speed(-2800)
        original = app.document.identity
        app.new_tab()
        self.assertNotEqual(app.document.identity, original)
        check_speed(500)
        self.assertFalse(app.document.dirty)
        for family in ('wolfrom', 'rack', 'differential'):
            with self.subTest(family=family):
                apply_selection(app, family, None)
                check_speed(500)
        self.assertTrue(app.activate_tab(original))
        check_speed(-2800)
        self.assertFalse(app.document.dirty)
        app.reset_defaults()
        check_speed(500)
        app.undo_project()
        check_speed(-2800)

    def test_motion_columns_adapt_to_text_size_without_changing_roles(self):
        app = self.launch()
        app.language.change('it')
        app.workspace_paned.set_position(230)
        column = None
        for family in ('parallel', 'planetary', 'worm', 'rack', 'differential'):
            with self.subTest(family=family):
                self.load(app, family)
                before = deepcopy(app.project_snapshot())
                token = app.document.token
                rows = [row for row in _descendants(app.io_box) if row.has_css_class('io-role')]
                self.assertTrue(rows)
                for scale in (0, 1, 2, 0):
                    app.text_size.set_selected(scale)
                    _wait_for_frame(app.canvas, GLib.MainContext.default())
                    self.assertEqual(app.parameter_panel.get_width(), 230)
                    for row in rows:
                        caption, value = row.get_first_child(), row.get_last_child()
                        self.assertTrue(value.get_mapped())
                        ok, bounds = value.compute_bounds(app.io_box)
                        self.assertTrue(ok)
                        self.assertGreaterEqual(bounds.get_x(), 0)
                        self.assertLessEqual(bounds.get_x()+bounds.get_width(), app.io_box.get_width()+1)
                        if scale:
                            self.assertEqual(row.get_orientation(), Gtk.Orientation.VERTICAL)
                            self.assertGreaterEqual(bounds.get_width(), 180)
                        else:
                            self.assertEqual(row.get_orientation(), Gtk.Orientation.HORIZONTAL)
                            if column is None:
                                column = bounds.get_x()
                            self.assertAlmostEqual(bounds.get_x(), column, delta=1)
                            self.assertGreaterEqual(bounds.get_width(), 130)
                            self.assertLess(caption.get_width(), bounds.get_width())
                self.assertEqual(app.project_snapshot(), before)
                self.assertEqual(app.document.token, token)

    def test_two_stage_choices_use_full_width_at_all_text_scales(self):
        app=self.launch();self.load(app,'planetary',variant='two_stage')
        before=deepcopy(app.project_snapshot());token=app.document.token
        for scale in (0,1,2):
            app.text_size.set_selected(scale);app.workspace_paned.set_position(230)
            _wait_for_frame(app.canvas,GLib.MainContext.default())
            self.assertEqual(app.parameter_panel.get_width(),230)
            self.assertEqual(set(app.io_role_selectors),{'io_scheme','io_scheme2'})
            for roles in app.io_role_selectors.values():
                for role in ('fixed','input'):
                    control=roles[role];self.assertTrue(control.get_mapped())
                    ok,rect=control.compute_bounds(app.parameter_panel);self.assertTrue(ok)
                    self.assertGreaterEqual(rect.get_width(),140)
                    self.assertGreaterEqual(rect.get_x(),0)
                    self.assertLessEqual(rect.get_x()+rect.get_width(),230)
        self.assertEqual(app.project_snapshot(),before);self.assertEqual(app.document.token,token)

    def test_long_topology_headers_keep_sidebar_and_controls_bounded(self):
        app=self.launch()
        for family,values in [('differential',{'configuration':'classic'}),('wolfrom',{})]:
            self.load(app,family,**values);before=deepcopy(app.project_snapshot())
            for scale in (0,1,2):
                app.text_size.set_selected(scale);app.workspace_paned.set_position(230)
                _wait_for_frame(app.canvas,GLib.MainContext.default())
                self.assertEqual(app.parameter_panel.get_width(),230)
                self.assertTrue(app.io_frame.get_label_widget().get_wrap())
                self.assertTrue(app.motion_play.get_mapped())
                self.assertTrue(app.motion_speed_text.get_mapped())
                self.assertTrue(app.motion_direction.get_mapped())
                self.assertGreaterEqual(app.motion_speed.get_width(),80)
                ok,rect=app.motion_speed.compute_bounds(app.motion_bar)
                self.assertTrue(ok)
                self.assertLessEqual(rect.get_x()+rect.get_width(),app.motion_bar.get_width())
                self.assertIs(app.motion_rate_display.get_child_by_name('value'),app.motion_speed_text)
            self.assertEqual(app.project_snapshot(),before)

    def test_fixed_drive_details_retain_member_rates_without_duplicate_output(self):
        app=self.launch();self.load(app,'wolfrom');before=deepcopy(app.project_snapshot())
        detail=next(w for w in app.io_box if isinstance(w,Gtk.Expander))
        self.assertFalse(detail.get_expanded())
        full=app.io_results[0][1]
        for text in ('Sun input:','Common carrier:','Compound spin:','Output ring:','First ring: 0 rpm'):
            self.assertIn(text,full.get_text())
        self.assertEqual(len(app.io_results),1)
        self.assertFalse(full.get_mapped())
        detail.emit('activate');fixtures.pump();self.assertTrue(full.get_mapped())
        self.assertEqual(app.project_snapshot(),before)
