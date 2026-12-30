# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Screen space shared by tool illustrations and the real model."""
import unittest

import test_workspace_theme_preferences as fixture
from component_geometry import project
from gi.repository import Gtk
from test_interference_gui import pump, wait_until


class NativeToolsTests(unittest.TestCase):
    setUpClass = classmethod(fixture.WorkspaceThemePreferencesTests.setUpClass.__func__)
    setUp = fixture.WorkspaceThemePreferencesTests.setUp
    close_apps = fixture.WorkspaceThemePreferencesTests.close_apps
    launch = fixture.WorkspaceThemePreferencesTests.launch

    def test_component_names_and_multiselection_keep_their_italian_captions(self):
        from ui_language import translate
        source = 'Selected components: 2 · 001 Stage 1 · Pinion · 002 Stage 1 · Wheel · Ctrl/Shift adds'
        text = translate(source, 'it')
        self.assertIn('Pignone', text)
        self.assertIn('Ruota', text)
        self.assertNotIn('Selected components', text)
        self.assertIn('Maiusc', text)
        self.assertIn('Pignone', translate('001 · Stage 1 · Pinion', 'it'))
        self.assertEqual(translate(source, 'en'), source)

    def compact(self):
        app = self.launch()
        self.assertTrue(wait_until(lambda: app.design and not app.pending
                                   and not app.win.has_css_class('opening')))
        app.win.unmaximize()
        pump(.1)
        app.win.set_visible(False)
        app.win.set_default_size(1280, 800)
        app.win.present()
        self.assertTrue(wait_until(lambda: app.win.get_mapped() and 0 < app.win.get_width() <= 1280
                                   and 0 < app.win.get_height() <= 800))
        app.language.change('it')
        pump(.12)
        return app

    def test_unavailable_tools_and_open_title_follow_the_language(self):
        from geometry import editor_defaults
        app = self.compact()
        app.load_config_data(dict(format='solidcraft-riduttori/1', family='cycloidal',
                                  parameters=editor_defaults('cycloidal')))
        self.assertTrue(wait_until(lambda: app.design and app.design.family == 'cycloidal'
                                   and not app.pending and not app._geometry_waiting))
        app.tools.show_chooser()
        app.language.refresh()
        message = app.tools.context.get_text()
        self.assertIn('Non disponibili', message)
        self.assertIn('Metrologia', message)
        self.assertIn('Gioco operativo', message)
        app.language.change('en')
        message = app.tools.context.get_text()
        self.assertIn('Gear metrology', message)
        self.assertIn('Solve working backlash', message)
        app.language.change('it')
        app.components.open()
        self.assertEqual(app.tools.title.get_text(), 'Componenti e misura')
        app.language.change('en')
        self.assertEqual(app.tools.title.get_text(), 'Components / measure')

    def test_components_keeps_the_centre_in_the_free_area_without_moving_the_camera(self):
        app = self.compact()
        view = app.canvas
        token, state = app.document.token, view.camera_state()
        app.components.open()
        pump(.2)
        ok, panel = app.tools.box.compute_bounds(view)
        self.assertTrue(ok)

        def centre():
            return project(view.camera_target, view.camera_center, view.camera_radius, view.zoom,
                           view.yaw, view.tilt, view.get_width(), view.get_height(), view.roll)[0]

        self.assertAlmostEqual(centre(), panel.get_x() / 2, delta=3)
        self.assertEqual(view.camera_state(), state)
        app.tools.back_button.emit('clicked')
        pump(.08)
        self.assertAlmostEqual(centre(), view.get_width() / 2, delta=1)
        self.assertEqual(app.document.token, token)

    def test_clear_selection_action_in_italian_and_english_leaves_parts_visible(self):
        from gui_workflow import _descendants
        app = self.compact()
        parts = app.components
        parts.open()
        token, visible = app.document.token, parts.visible_indices()
        for language, caption in (('it', 'Cancella selezione'), ('en', 'Clear selection')):
            app.language.change(language)
            parts.select((0, 1))
            app.language.refresh()
            self.assertTrue(wait_until(lambda: parts.list.get_mapped()))
            self.assertEqual(app.canvas.selected_indices, (0, 1))
            actions = {w.get_label(): w for w in _descendants(parts.window)
                       if isinstance(w, Gtk.Button) and w.get_mapped() and w.is_sensitive()}
            self.assertIn(caption, actions, list(actions))
            actions[caption].emit('clicked')
            self.assertEqual(app.canvas.selected_indices, ())
            self.assertEqual(parts.list.get_selected_rows(), [])
            self.assertEqual(parts.visible_indices(), visible)
            self.assertEqual(app.document.token, token)

    def test_illustration_and_settings_are_side_by_side_and_the_chooser_stays_compact(self):
        app = self.compact()
        app.gear_measurement.open()
        panel = app.gear_measurement.window
        self.assertTrue(callable(getattr(panel, 'set_illustration', None)),
                        'The tool must have space for a drawing outside the settings scroll')
        if not getattr(panel, 'illustration', None):
            panel.set_illustration(Gtk.DrawingArea())
        pump(.15)
        self.assertTrue(panel.illustration.get_mapped())
        ok, drawing = panel.illustration.compute_bounds(panel)
        self.assertTrue(ok)
        ok, form = panel.scroll.compute_bounds(panel)
        self.assertTrue(ok)
        self.assertGreater(drawing.get_width(), 240)
        self.assertGreater(form.get_width(), 310)
        self.assertLessEqual(drawing.get_x() + drawing.get_width(), form.get_x() + 1)
        self.assertFalse(app.tools.back_button.is_ancestor(panel.scroll))
        app.tools.back_button.emit('clicked')
        pump(.1)
        self.assertLess(app.tools.box.get_width(), app.preview_overlay.get_width() * .65)
        self.assertEqual(len(app.tools.command_buttons), 7)
        self.assertFalse(panel.get_mapped())
