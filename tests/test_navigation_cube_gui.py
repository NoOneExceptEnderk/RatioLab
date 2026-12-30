# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Display-backed native navigation without editing the document or mechanism."""
from copy import deepcopy
from math import radians
import unittest
from unittest.mock import patch
import cairo
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, Gtk, PangoCairo
import app_paths
import test_workspace_theme_preferences as fixtures
from test_interference_gui import pump,wait_until
from component_geometry import project
from view_navigation import cube_patches, hit_cube


class NavigationCubeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.WorkspaceThemePreferencesTests.setUpClass()

    def setUp(self):
        self.fixture=fixtures.WorkspaceThemePreferencesTests('test_theme_switch_changes_theme_directly_without_editing_project')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)

    def launch(self):return self.fixture.launch()

    def test_cube_help_follows_active_shortcuts_and_language(self):
        app = self.launch()
        cube = app.navigation_cube
        token, data = app.document.token, deepcopy(app.project_snapshot())
        home = Gtk.accelerator_get_label(Gdk.KEY_Home, Gdk.ModifierType(0))
        default = cube.get_tooltip_text()
        self.assertIn(f'Isometric view: {home}', default)
        self.assertIn('Fit model: F', default)
        self.assertIn('Back: 2', default)

        def check_help(*entries):
            tip = cube.get_tooltip_text()
            self.assertTrue(Gtk.test_accessible_has_property(cube, Gtk.AccessibleProperty.LABEL))
            properties, values = updated.call_args.args
            accessible = values[properties.index(Gtk.AccessibleProperty.LABEL)]
            for entry in entries:
                self.assertIn(entry, tip)
                self.assertIn(entry, accessible)
            return tip

        with patch.object(cube, 'update_property', wraps=cube.update_property) as updated:
            app.keyboard.select_preset('freecad')
            self.assertNotIn(home, check_help('Top: 2', 'Back: 4', 'Isometric view: 0', 'Fit model: V, F'))
            app.keyboard.assign('view-top', ['F8', 'g t'])
            app.keyboard.assign('view-iso', [])
            self.assertNotIn('Isometric view', check_help('Top: F8 / G, T'))
            app.language.choices['zh-CN'].set_active(True)
            tip = check_help('上: F8 / G, T', '后: 4')
            pump(.2)
            self.assertEqual(cube.get_tooltip_text(), tip)
            self.assertEqual(self.launch().navigation_cube.get_tooltip_text(), tip)
            app.language.choices['en'].set_active(True)
            app.keyboard.select_preset('ratiolab')
            self.assertEqual(check_help(f'Isometric view: {home}', 'Top: 5'), default)
        self.assertEqual((app.document.token, app.project_snapshot()), (token, data))

    def test_oblique_face_ink_selects_the_face_even_with_roll(self):
        app = self.launch()
        cube = app.navigation_cube
        app.language.choices['it'].set_active(True)
        self.assertTrue(wait_until(lambda: cube.get_width() == 116))
        app.canvas.view('iso')
        app.canvas.finish_camera_transition()
        for roll in (0, .52):
            app.canvas.roll = roll
            patches = cube.patches()
            for name, polygon, direction, central, _ in patches:
                if not central:
                    continue
                with self.subTest(roll=roll, face=name):
                    mask = cairo.ImageSurface(cairo.FORMAT_A8, 116, 116)
                    cube._draw_label(cairo.Context(mask), name, polygon)
                    mask.flush()
                    pixels = [(i % mask.get_stride(), i // mask.get_stride())
                              for i, alpha in enumerate(mask.get_data()) if alpha > 8]
                    self.assertTrue(pixels)
                    for x, y in pixels:
                        self.assertEqual(hit_cube(patches, x+.5, y+.5), direction, (x, y))

    def test_right_label_fits_along_the_long_edge_of_a_narrow_rolled_face(self):
        cube = self.launch().navigation_cube
        patches = cube_patches(radians(-14), radians(-90), 116, radians(70))
        polygon, = [p for name, p, _, central, _ in patches if central and name == 'Right']
        mask = cairo.ImageSurface(cairo.FORMAT_A8, 116, 116)
        cube._draw_label(cairo.Context(mask), 'Right', polygon)
        mask.flush()
        pixels = [divmod(i, mask.get_stride()) for i, alpha in enumerate(mask.get_data()) if alpha > 8]
        self.assertTrue(pixels, 'RIGHT should be visible on the narrow face')
        for y, x in pixels:
            self.assertEqual(hit_cube(patches, x+.5, y+.5), (1, 0, 0), (x, y))

    def test_face_labels_follow_language_without_changing_clicks_or_keys(self):
        app_paths.save_preferences(language='zh-CN')
        app = self.launch()
        cube, canvas = app.navigation_cube, app.canvas
        token, data = app.document.token, deepcopy(app.project_snapshot())
        keys = next(c for c in cube.observe_controllers() if isinstance(c, Gtk.EventControllerKey))
        drag = next(c for c in cube.observe_controllers() if isinstance(c, Gtk.GestureDrag))

        def painted():
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 116, 116)
            with patch.object(PangoCairo, 'show_layout', wraps=PangoCairo.show_layout) as show:
                cube.draw(cube, cairo.Context(surface), 116, 116)
            layouts = [call.args[1] for call in show.call_args_list]
            for layout in layouts:
                self.assertEqual(layout.get_unknown_glyphs_count(), 0, layout.get_text())
            return [layout.get_text() for layout in layouts]

        self.assertTrue(wait_until(lambda: cube.get_width() > 0))
        self.assertEqual((cube.get_width(), cube.get_height()), (116, 116))
        for key, name, direction, label in (
                ('1', 'Front', (0, -1, 0), '前'), ('2', 'Back', (0, 1, 0), '后'),
                ('3', 'Right', (1, 0, 0), '右'), ('4', 'Left', (-1, 0, 0), '左'),
                ('5', 'Top', (0, 0, 1), '上'), ('6', 'Bottom', (0, 0, -1), '下')):
            self.assertTrue(keys.emit('key-pressed', Gdk.keyval_from_name(key), 0, Gdk.ModifierType(0)))
            canvas.finish_camera_transition()
            self.assertEqual([(n, d) for n, _, d, center, _ in cube.patches() if center], [(name, direction)])
            self.assertEqual(painted(), [label])

        self.assertTrue(keys.emit('key-pressed', Gdk.KEY_Home, 0, Gdk.ModifierType(0)))
        canvas.finish_camera_transition()
        drag.emit('drag-begin', 75, 65)
        drag.emit('drag-end', 0, 0)
        self.assertTrue(wait_until(lambda: canvas.camera_transition is None))
        self.assertEqual(painted(), ['右'])
        self.assertTrue(keys.emit('key-pressed', Gdk.KEY_Home, 0, Gdk.ModifierType(0)))
        canvas.finish_camera_transition()
        camera = canvas.camera_state()
        for language, labels in (('ta', ['முன்', 'வலது', 'மேல்']), ('en', ['FRONT', 'RIGHT', 'TOP'])):
            app.language.choices[language].set_active(True)
            self.assertCountEqual(painted(), labels)
            with patch.object(PangoCairo, 'show_layout', wraps=PangoCairo.show_layout) as show:
                self.assertTrue(wait_until(lambda: show.call_count >= 3))
                self.assertCountEqual([c.args[1].get_text() for c in show.call_args_list[-3:]], labels)
            self.assertEqual(canvas.camera_state(), camera)
        self.assertEqual((app.document.token, app.project_snapshot()), (token, data))

    def test_display_filters_and_explosion_fit_together_on_a_short_viewport(self):
        from gi.repository import GLib
        from ratiolab_checks import _wait_for_frame
        app = self.launch()
        _wait_for_frame(app.canvas, GLib.MainContext.default())
        app.win.set_default_size(1280,790)
        self.assertTrue(wait_until(lambda: 0 < app.win.get_height() <= 790), app.win.get_height())
        app.language.change('it')
        app.view_menu.set_active(True)
        _wait_for_frame(app.canvas, GLib.MainContext.default())
        ok, panel = app.view_panel.compute_bounds(app.preview_overlay)
        self.assertTrue(ok)
        self.assertGreater(panel.get_x(), app.preview_overlay.get_width() / 2)
        self.assertGreater(app.explode_slider.get_width(), 0)
        for control in (app.view_options['phase_dimples'], app.view_options['phase_lines'], app.explode_slider):
            self.assertTrue(control.get_mapped())
            ok, bounds = control.compute_bounds(app.view_panel)
            self.assertTrue(ok)
            self.assertGreaterEqual(bounds.get_y(), 0)
            self.assertLessEqual(bounds.get_y()+bounds.get_height(), app.view_panel.get_height()+1)

    def test_right_drag_pan_picking_and_display_preserve_document(self):
        app=self.launch();c=app.canvas;before=deepcopy(app.project_snapshot())
        app.components.open();c.view('top');self.assertTrue(wait_until(lambda:c.camera_transition is None))
        class Gesture:
            def get_current_button(self):return 3
            def get_current_event_state(self):return Gdk.ModifierType(0)
        c.drag_begin(Gesture(),0,0);c.drag_update(Gesture(),45,25);pump()
        self.assertEqual((c.yaw,c.tilt),(0.,0.))
        self.assertNotEqual(c.pan_offset,(0.,0.,0.))
        xy=project((10,0,10),c.camera_center,c.scene.radius,c.zoom,c.yaw,c.tilt,c.get_width(),c.get_height())
        c.emit('component-click',*xy,False);self.assertEqual(app.components.selected,(0,))
        for direction in ((1,0,0),(0,0,-1),(1,-1,1)):
            c.orient(direction);pump();self.assertIsNone(c.failure)
        c.view('iso');self.assertTrue(wait_until(lambda:c.camera_transition is None));self.assertEqual(c.pan_offset,(0.,0.,0.))
        app.view_menu.set_active(True);pump();self.assertTrue(app.view_panel.get_visible())
        self.assertEqual((app.navigation_cube.get_width(),app.navigation_cube.get_height()),(116,116))
        app.view_options['section'].set_active(True);app.explode_slider.set_value(.5);pump()
        self.assertTrue(c.section);self.assertEqual(c.exploded,.5)
        app.view_menu.set_active(False);app.pan_button.set_active(True);self.assertTrue(c.pan_mode)
        self.assertEqual(app.project_snapshot(),before)
