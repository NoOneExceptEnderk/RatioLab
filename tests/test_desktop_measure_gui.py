# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK/OpenGL inspection, gauge readings and transactional sheet transfer."""
import json
from math import dist
import threading
import unittest
from unittest.mock import patch

import cairo
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, Gtk, PangoCairo

import component_sheets as sheets
from component_geometry import explosion_offset, project
from gui_workflow import numeric_value
from test_interference_gui import pump, wait_until
import test_workspace_theme_preferences as fixtures


class DesktopMeasureTests(unittest.TestCase):
    setUpClass = fixtures.WorkspaceThemePreferencesTests.__dict__['setUpClass']
    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def ready(self, family='parallel'):
        app = self.launch()
        app.load_config_data(dict(format='solidcraft-riduttori/1', family=family, parameters={}))
        self.assertTrue(wait_until(lambda: not app.pending and not app._geometry_waiting and not app.busy))
        app.output_dir = self.root / 'exports'
        return app

    def test_surface_miss_keeps_a_and_xyz_in_displayed_pose(self):
        app = self.ready()
        c, canvas = app.components, app.canvas
        c.open()
        c.measure.set_active(True)
        canvas.view('top')
        self.assertTrue(wait_until(lambda: canvas.camera_transition is None))
        for point in [(10, 0, 10), (1000, 1000, 10), (0, 10, 10)]:
            self.pick(canvas, point)
        self.assertEqual(len(c.points), 2)
        self.assertIn('14.142136', c.distance_label.get_text())
        c.xyz_button.set_active(True)
        self.assertTrue(c.xyz_grid.get_visible())
        self.assertEqual(c.xyz_grid.get_child_at(3, 1).get_text(), '-10.000000')
        self.assertEqual(c.xyz_grid.get_child_at(3, 2).get_text(), '10.000000')
        canvas.seek_motion_phase(.5)
        self.assertFalse(c.points)
        self.assertFalse(c.xyz_grid.get_visible())

    @staticmethod
    def pick(canvas, point, multiple=False):
        x, y = project(point, canvas.camera_center, canvas.camera_radius, canvas.zoom,
                       canvas.yaw, canvas.tilt, canvas.get_width(), canvas.get_height(), canvas.roll)
        canvas.emit('component-click', x, y, multiple)

    def test_picking_uses_the_rendered_camera_with_an_open_inspector(self):
        app = self.ready()
        c, canvas = app.components, app.canvas
        c.open()
        canvas.view('top')
        self.assertTrue(wait_until(lambda: canvas.inspector_inset > 0 and canvas.camera_transition is None))
        token = app.document.token
        self.pick(canvas, (10, 0, 10))
        self.assertEqual(c.selected, (0,))
        self.pick(canvas, (90, 0, 10), multiple=True)
        self.assertEqual(c.selected, (0, 1))
        c.measure.set_active(True)
        for amount in (0., .25, .5, .75):
            app.explode_slider.set_value(amount)
            self.assertFalse(c.points)
            offset = explosion_offset(app.design, 0, amount)
            point = tuple(v+d for v, d in zip((10, 0, 10), offset))
            self.pick(canvas, point)
            self.assertEqual(c.points[0][0], 0)
            self.assertAlmostEqual(dist(point, c.points[0][1]), 0, places=7)
            self.assertEqual({key[1] for key in c.cache}, {amount})
        self.assertEqual(token, app.document.token)

    def test_bore_centres_shafts_pose_guards_and_restore(self):
        app = self.ready()
        token = app.document.token
        c, canvas = app.components, app.canvas
        app.view_options['support'].set_active(False)
        c.open()
        c.measure.set_active(True)
        canvas.view('top')
        self.assertTrue(wait_until(lambda: canvas.camera_transition is None))
        self.assertTrue(hasattr(c, 'axes_button'), 'Missing axes and bore reference selector')
        c.axes_button.set_active(True)
        for point in [(0, 0, 10), (80, 0, 10)]:
            self.pick(canvas, point)
        self.assertEqual(c.points, [(0, (0, 0, 0)), (1, (80, 0, 0))])
        self.assertIn('80.000000', c.distance_label.get_text())
        for i in [2, 3]:
            c.axis_buttons[i].emit('clicked')
        self.assertEqual([i for i, _ in c.points], [2, 3])
        self.assertTrue(canvas.show_support)
        canvas.seek_motion_phase(.65)
        self.assertFalse(c.points)
        self.pick(canvas, (0, 0, 18))
        self.pick(canvas, (80, 0, 18))
        self.assertEqual([i for i, _ in c.points], [2, 3])
        self.assertIn('80.000000', c.distance_label.get_text())
        for key in ['exploded', 'section']:
            app.view_options[key].set_active(True)
            c.axis_buttons[1].emit('clicked')
            self.assertFalse(c.points)
            self.assertTrue(c.pick_warning.get_visible())
            app.view_options[key].set_active(False)
        c.surface_button.set_active(True)
        self.assertFalse(canvas.show_support)
        self.assertEqual(app.document.token, token)

    def test_nominals_are_distinct_from_sampled_bounds_and_scoped_to_geometry(self):
        app = self.ready()
        c = app.components
        c.open()
        c.select((0,))
        self.assertTrue(hasattr(c, 'nominal_values'), 'Missing nominal dimensions')
        self.assertEqual({key: label.get_text() for key, label in c.nominal_values.items() if label.get_visible()},
                         dict(tip='44', pitch='40', bore='6', width='10', spacing='80'))
        self.assertIn('43.98 × 43.98 × 10', c.preview_size.get_text())
        c.select((2,))
        self.assertEqual(c.nominal_values['shaft'].get_text(), '6')
        self.assertFalse(c.nominal_values['tip'].get_visible())
        app.load_config_data(dict(format='solidcraft-riduttori/1', family='planetary', parameters={}))
        self.assertFalse(c.axis_buttons)
        self.assertFalse(c.nominals.get_visible())

    def test_explicit_visibility_and_isolation_restore_without_editing(self):
        app = self.ready()
        token = app.document.token
        c = app.components
        c.open()
        app.view_options['support'].set_active(False)
        c.list.get_row_at_index(0).get_child().get_last_child().emit('clicked')
        self.assertEqual(c.visible_indices(), (1,))
        c.list.get_row_at_index(2).get_child().get_last_child().emit('clicked')
        self.assertEqual(c.visible_indices(), (1, 2))
        c.list.get_row_at_index(2).get_child().add.emit('clicked')
        self.assertEqual(c.selected, (2,))
        c.isolate()
        self.assertEqual(c.visible_indices(), (2,))
        c.select(())
        self.assertEqual(c.visible_indices(), (0, 1))
        self.assertEqual(token, app.document.token)

    def test_metrology_returns_previous_selection_without_reusing_a_stale_query(self):
        app = self.ready()
        c = app.components
        c.open()
        c.select((1,))
        c.metrology_button.emit('clicked')
        g = app.gear_measurement
        self.assertEqual(g.selected_index(), 1)
        g.parts.set_selected(0)
        self.assertEqual(c.selected, (0,))
        g.window.close()
        self.assertEqual(c.selected, (1,))
        g.open()
        self.assertEqual(g.selected_index(), 1)
        c.select((0,))
        self.assertIsNone(g.to_sheet())
        self.assertFalse(g.transfer_button.get_sensitive())
        g.window.close()
        self.assertEqual(c.selected, (0,))

    def test_return_to_open_metrology_uses_latest_component_selection(self):
        app = self.ready()
        g, c = app.gear_measurement, app.components
        g.open()
        c.open()
        c.select((1,))
        c.metrology_button.emit('clicked')
        self.assertEqual(g.selected_index(), 1)
        g.parts.set_selected(0)
        g.window.close()
        self.assertEqual(c.selected, (1,))

    def test_new_calculation_after_geometry_edit_can_be_transferred(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        app.inputs['center_extra'].set_text('0.2')
        self.assertTrue(wait_until(lambda: g.current() and app.design.values['center_extra'] == .2))
        self.assertFalse(g.transfer_button.get_sensitive())
        g.gauge.set_selected(2)
        g.spans.set_selected(3)
        self.assertTrue(g.transfer_button.get_sensitive())
        editor = g.to_sheet()
        self.assertEqual(self.transferred(editor)['nominal'].get_text(), '21.154665')
        editor.dialog.response(Gtk.ResponseType.CANCEL)

    def test_busy_span_change_retires_w3_and_can_resume_on_w4(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        g.gauge.set_selected(2)
        self.assertEqual(g.reading['k'], 3)
        release = threading.Event()
        app.background(lambda: release.wait(10))
        try:
            self.assertTrue(app.busy)
            g.span_buttons[3].emit('clicked')
            self.assertEqual(g.span_rows[g.spans.get_selected()]['k'], 4)
            with self.subTest(phase='busy'):
                self.assertIsNone(g.reading)
                self.assertIsNone(g.result)
                self.assertIsNone(g.sketch)
                self.assertFalse(g.save_button.get_sensitive())
                self.assertFalse(g.transfer_button.get_sensitive())
                self.assertFalse(g.report_details.get_visible())
        finally:
            release.set()
            self.assertTrue(wait_until(lambda: not app.busy))
        g.export()
        with self.subTest(phase='export before recalculation'):
            self.assertFalse(list(app.output_dir.glob('gear-measurement-*')))
        editor = g.to_sheet()
        if editor:
            editor.close()
        self.assertIsNone(editor)
        self.assertTrue(g.run_button.get_visible() and g.run_button.is_sensitive())
        g.run_button.emit('clicked')
        self.assertEqual(g.reading['k'], 4)
        g.export()
        report, = app.output_dir.glob('gear-measurement-*/measurement.txt')
        self.assertIn('W4 = 21.154665 mm', report.read_text())
        editor = g.to_sheet()
        self.assertEqual(self.transferred(editor)['nominal'].get_text(), '21.154665')
        editor.close()

    def test_open_metrology_during_export_resumes_on_selected_wheel(self):
        app = self.ready()
        g = app.gear_measurement
        app.components.select((1,))
        release = threading.Event()
        app.background(lambda: release.wait(10))
        try:
            g.open()
            self.assertFalse(g.transfer_button.is_sensitive())
        finally:
            release.set()
        self.assertTrue(wait_until(lambda: not app.busy))
        self.assertTrue(g.parts.is_sensitive() and g.run_button.is_sensitive())
        self.assertEqual(g.selected_index(), 1)
        self.assertEqual(g.result['part'], 'S1_Wheel')
        self.assertTrue(g.transfer_button.is_sensitive())

    def test_component_change_during_export_retires_pinion_and_resumes_on_wheel(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        self.assertEqual(g.result['part'], 'S1_Pinion')
        release = threading.Event()
        app.background(lambda: release.wait(10))
        try:
            g.parts.set_selected(1)
            self.assertIsNone(g.result)
            self.assertFalse(g.save_button.is_sensitive())
            self.assertIsNone(g.to_sheet())
        finally:
            release.set()
        self.assertTrue(wait_until(lambda: not app.busy))
        self.assertTrue(g.adjust.is_sensitive() and g.run_button.is_sensitive())
        self.assertEqual(app.components.selected, (1,))
        self.assertEqual(g.result['part'], 'S1_Wheel')
        self.assertTrue(g.transfer_button.is_sensitive())

    def test_destinations_recheck_the_choice_before_pending_notifications(self):
        app = self.ready()
        g = self.span4(app)
        editor = g.to_sheet()
        # GTK updates the selected item before delivering notify::selected.
        with g.spans.freeze_notify():
            g.spans.set_selected(2)
            with self.assertRaises(ValueError):
                editor.commit()
        editor.close()
        self.assertFalse(app.component_sheets)
        for control, index in [(g.spans, 3), (g.parts, 1), (g.gauge, 0)]:
            with control.freeze_notify():
                control.set_selected(index)
                g.export()
                self.assertFalse(list(app.output_dir.glob('gear-measurement-*')))
                self.assertIsNone(g.result)
            self.assertIsNotNone(g.reading)
        with g.gauge.freeze_notify():
            g.gauge.set_selected(1)
            self.assertIsNone(g.to_sheet())
            self.assertFalse(g.transfer_button.get_sensitive())
            self.assertIsNone(g.result)

    def test_module_change_refreshes_theoretical_diameter_only(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        self.assertEqual(g.selected_index(), 0)
        self.assertEqual(app.design.values['module'], 2)
        self.assertAlmostEqual(numeric_value(g.diameter), 3.534085186, places=8)
        app.inputs['module'].set_text('2.5')
        self.assertTrue(wait_until(lambda: g.current() and app.design.values['module'] == 2.5))
        self.assertIsNone(g.result)
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertFalse(g.save_button.get_sensitive())
        self.assertIsNone(g.to_sheet())
        g.gauge.set_selected(1)
        self.assertEqual(numeric_value(g.diameter), 4.396295142901046)
        self.assertEqual(g.reading['gauge_diameter_mm'], 4.396295142901046)
        self.assertEqual(g.reading['gauge_type'], 'roller')
        self.assertIn('56.065334', g.result_summary.get_text())
        self.assertTrue(g.transfer_button.get_sensitive())
        g.diameter.set_text('3.4123456789')
        g.calculate()
        app.inputs['module'].set_text('2')
        self.assertTrue(wait_until(lambda: g.current() and app.design.values['module'] == 2))
        g.gauge.set_selected(0)
        self.assertEqual(g.diameter.get_text(), '3.4123456789')
        self.assertIsNone(g.result)
        self.assertFalse(g.transfer_button.get_sensitive())
        g.calculate()
        self.assertEqual(g.reading['gauge_diameter_mm'], 3.4123456789)

    def test_diagnostic_report_exports_without_transfer_only_while_current(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        g.diameter.set_text('15')
        g.calculate()
        self.assertEqual(g.result['result']['status'], 'beyond_tip')
        self.assertIsNone(g.reading)
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertIsNone(g.to_sheet())
        self.assertTrue(g.save_button.get_sensitive())
        g.save_button.emit('clicked')
        folder, = app.output_dir.glob('gear-measurement-*')
        data = json.loads((folder/'measurement.json').read_text())
        self.assertEqual(data['result']['status'], 'beyond_tip')
        self.assertEqual(data['result']['gauge_diameter_mm'], 15)
        self.assertIn('Unavailable (beyond_tip)', (folder/'measurement.txt').read_text())
        for text in ['1e-', '3,', 'nan', '0', '-1']:
            g.diameter.set_text(text)
            g.calculate()
            self.assertIsNone(g.result)
            self.assertFalse(g.save_button.get_sensitive())
            g.export()
        g.diameter.set_text('15')
        g.calculate()
        self.assertTrue(g.save_button.get_sensitive())
        app.inputs['module'].set_text('2.5')
        g.export()
        self.assertTrue(wait_until(lambda: g.current() and app.design.values['module'] == 2.5))
        self.assertFalse(g.save_button.get_sensitive())
        g.export()
        self.assertEqual(list(app.output_dir.glob('gear-measurement-*')), [folder])

    def test_crosshair_keyboard_pick_and_escape(self):
        app = self.ready()
        c, canvas = app.components, app.canvas
        c.open()
        c.measure.set_active(True)
        canvas.view('top')
        self.assertTrue(wait_until(lambda: c.window.get_mapped() and canvas.camera_transition is None))
        self.assertTrue(canvas.grab_focus())
        self.assertTrue(c.cursor_key(None, Gdk.KEY_Return, 0, 0))
        x, y = c.cursor
        c.cursor_key(None, Gdk.KEY_Right, 0, Gdk.ModifierType.SHIFT_MASK)
        self.assertEqual(c.cursor, (x + 1, y))
        c.cursor_key(None, Gdk.KEY_Return, 0, 0)
        self.assertEqual(len(c.points), 1)
        c.cursor_key(None, Gdk.KEY_Escape, 0, 0)
        self.assertIsNone(c.cursor)
        self.assertEqual(len(c.points), 1)

    def test_switching_methods_restores_wildhaber_shortcuts_and_invalid_diameter(self):
        app = self.ready()
        g = app.gear_measurement
        g.open()
        g.diameter.set_text('3,')
        g.diameter.emit('activate')
        self.assertIsNone(g.reading)
        g.gauge.set_selected(2)
        self.assertTrue(hasattr(g, 'span_buttons'))
        g.span_buttons[3].emit('clicked')
        self.assertIn('21.154665', g.result_summary.get_text())
        g.recommended.emit('clicked')
        self.assertIn('15.250402', g.result_summary.get_text())
        g.gauge.set_selected(1)
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertIsNone(g.reading)

    def span4(self, app):
        g = app.gear_measurement
        g.open()
        self.assertTrue(hasattr(g, 'transfer_button'), 'Missing inspection sheet transfer')
        g.parts.set_selected(0)
        g.gauge.set_selected(2)
        g.spans.set_selected(next(i for i, row in enumerate(g.span_rows) if row['k'] == 4))
        self.assertTrue(g.transfer_button.get_sensitive())
        return g

    def test_w4_diagram_margins_and_readonly_report(self):
        app = self.ready()
        snapshot = app.project_snapshot()
        g = self.span4(app)
        # A continuous radial stroke between tip and bore is not a contour.
        previous = None
        for op, xy in g.sketch.path:
            if op == cairo.PATH_LINE_TO:
                self.assertLess(dist(previous, xy), 50)
            previous = xy
        self.assertEqual(sum(op == cairo.PATH_CLOSE_PATH for op, _ in g.sketch.path), 2)
        self.assertIn('21.154665', g.result_summary.get_text())
        self.assertEqual(g.root_margin.get_text(), '2.759581 mm')
        self.assertEqual(g.tip_margin.get_text(), '0.434081 mm')
        self.assertTrue(wait_until(g.diagram.get_mapped))
        pump(.05)
        shot = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(g.diagram).snapshot(shot, g.diagram.get_width(), g.diagram.get_height())
        self.assertIsNotNone(shot.to_node())
        g.export()
        text = next(app.output_dir.glob('gear-measurement-*/measurement.txt')).read_text()
        self.assertIn('W4 = 21.154665 mm', text)
        self.assertIn('2.759581', text)
        self.assertEqual(app.project_snapshot(), snapshot)

    def test_open_contact_diagram_repaints_captions_without_recalculating(self):
        app = self.ready()
        g = self.span4(app)
        self.assertTrue(wait_until(g.diagram.get_mapped))
        token, data = app.document.token, app.project_snapshot()
        sketch, original = g.sketch, g.report_text
        for language, captions in (
                ('zh-CN', ('接触细节', '跨齿数')),
                ('ta', ('தொடுகை விவரம்', 'விரிப்பில் உள்ள பற்கள்')),
                ('en', ('Contact detail', 'Teeth spanned'))):
            app.language.choices[language].set_active(True)
            with patch.object(PangoCairo, 'show_layout', wraps=PangoCairo.show_layout) as show:
                # Exercise the same drawing callback before GTK gets its next frame.
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 685, 452)
                g.draw(g.diagram, cairo.Context(surface), 685, 452)
                self.assertEqual([call.args[1].get_text() for call in show.call_args_list], list(captions))
                for call in show.call_args_list:
                    layout = call.args[1]
                    self.assertEqual(layout.get_unknown_glyphs_count(), 0, layout.get_text())
                    self.assertFalse(layout.is_ellipsized())
                show.reset_mock()
                self.assertTrue(wait_until(lambda: show.call_count >= 2))
                self.assertEqual([call.args[1].get_text() for call in show.call_args_list[-2:]], list(captions))
            self.assertIs(g.sketch, sketch)
            self.assertEqual((g.symbol, g.report_text), ('W4', original))
            self.assertTrue(g.report_current())
            self.assertEqual((app.document.token, app.project_snapshot()), (token, data))

    def transferred(self, editor):
        self.assertIsNotNone(editor)
        self.assertEqual(editor.stack.get_visible_child_name(), 'inspection')
        rows = [fields for key, fields, section in editor.checks
                if key.startswith('custom:rd-gauge:') and section.get_expanded()]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_cancel_reopen_preserve_manual_edits_and_export_both_methods(self):
        app = self.ready()
        original = app.project_snapshot()
        g = self.span4(app)
        editor = g.to_sheet()
        self.transferred(editor)['label'].set_text('Discard')
        editor.dialog.response(Gtk.ResponseType.CANCEL)
        self.assertEqual(app.project_snapshot(), original)
        editor = g.to_sheet()
        row = self.transferred(editor)
        self.assertIn('W4', row['label'].get_text())
        self.assertEqual(row['nominal'].get_text(), '21.154665')
        row['label'].set_text('W4 · bench 5')
        row['instrument'].set_text('M-34')
        editor.dialog.response(Gtk.ResponseType.APPLY)
        self.assertTrue(app.document.dirty)
        editor = g.to_sheet()
        row = self.transferred(editor)
        self.assertEqual(row['instrument'].get_text(), 'M-34')
        self.assertEqual(row['label'].get_text(), 'W4 · bench 5')
        editor.dialog.response(Gtk.ResponseType.CANCEL)
        g.parts.set_selected(1)
        editor = g.to_sheet()
        self.assertEqual(editor.index, 1)
        self.assertEqual(self.transferred(editor)['instrument'].get_text(), '')
        editor.dialog.response(Gtk.ResponseType.CANCEL)
        g.parts.set_selected(0)
        g.gauge.set_selected(1)
        g.diameter.set_text('3,4')
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertIsNone(g.to_sheet())
        g.diameter.emit('activate')
        self.assertIn('44.413967', g.result_summary.get_text())
        editor = g.to_sheet()
        self.assertIn('3.4', self.transferred(editor)['method'].get_text())
        editor.dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertTrue(wait_until(lambda: not app.busy, 15))
        report = json.loads(next(app.output_dir.glob('*/sheet-data.json')).read_text())
        self.assertEqual(report['source_name'], 'S1_Pinion')
        checks = {r['id']: r for r in report['checks']}
        self.assertIn('k = 3', checks['auto:span']['method'])
        custom = [row for key, row in checks.items() if key.startswith('custom:')]
        self.assertEqual([row['nominal'] for row in custom], ['21.154665', '44.413967'])
        self.assertTrue(all(not r['lower'] and not r['upper'] for r in custom))
        self.assertEqual(custom[0]['instrument'], 'M-34')
        self.assertIn('roller', custom[1]['method'].lower())
        app.undo_project()
        app.undo_project()
        self.assertEqual(app.component_sheets, {})

    def test_changed_geometry_retires_transfer_only_at_confirmation(self):
        app = self.ready()
        g = self.span4(app)
        editor = g.to_sheet()
        row = self.transferred(editor)
        row['instrument'].set_text('Previous')
        row['lower'].set_text('21')
        editor.dialog.response(Gtk.ResponseType.APPLY)
        app.document.path = self.root / 'saved.json'
        self.assertTrue(app.save_project())
        old = json.loads(app.document.path.read_text())['component_sheets']
        app.inputs['center_extra'].set_text('0.2')
        self.assertIsNone(g.to_sheet())
        self.assertTrue(wait_until(lambda: not app.pending and not app._geometry_waiting
                                  and app.design.values['center_extra'] == .2))
        app.components.open()
        app.components.select((0,))
        editor = app.components.open_sheets()
        self.assertTrue(editor.draft['stale'])
        self.assertFalse(any(key.startswith('custom:rd-gauge:') for key, *_ in editor.checks))
        editor.dialog.response(Gtk.ResponseType.CANCEL)
        self.assertEqual(app.component_sheets, old)
        g = self.span4(app)
        editor = g.to_sheet()
        row = self.transferred(editor)
        self.assertEqual(row['lower'].get_text(), '')
        self.assertEqual(row['instrument'].get_text(), '')
        editor.dialog.response(Gtk.ResponseType.APPLY)
        records = app.component_sheets['components']
        archived = [v for k, v in records.items() if k.startswith(sheets.ARCHIVE_PREFIX)]
        self.assertEqual(archived, list(old['components'].values()))
        self.assertNotIn('Previous', str(records[sheets.component_key(app.design, 0)]))

    def test_invalid_or_internal_span_rejects_transfer_and_stale_dialog(self):
        app = self.ready('internal')
        g = app.gear_measurement
        g.open()
        self.assertTrue(hasattr(g, 'transfer_button'))
        g.parts.set_selected(1)
        g.gauge.set_selected(2)
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertIsNone(g.to_sheet())
        g.gauge.set_selected(1)
        g.diameter.set_text('0.05')
        g.calculate()
        self.assertFalse(g.transfer_button.get_sensitive())
        self.assertFalse(g.margins.get_visible())
        g.default_diameter()
        editor = g.to_sheet()
        self.assertIn('between', self.transferred(editor)['method'].get_text())
        g.diameter.set_text('1e-')
        with self.assertRaises(ValueError):
            editor.commit()
        self.assertEqual(app.component_sheets, {})
        editor.close()
