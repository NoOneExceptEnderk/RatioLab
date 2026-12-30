# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Real desktop geometry, analysis workers, inspection and proposal transactions."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gio, Gtk
import app
from geometry import generate
from interference import Settings
from test_interference_gui import pump, wait_until


class DesktopMeshGui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('GTK display required')
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.enterClassContext(patch.dict(os.environ, XDG_CONFIG_HOME=str(cls.root/'config'),
                                         XDG_DATA_HOME=str(cls.root/'data')))
        cls.app = app.ReducerApp()
        cls.app.set_application_id(f'local.ratiolab.meshtest.p{os.getpid()}')
        cls.app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        cls.app.register(None)
        cls.app.activate()
        cls.app.win.set_default_size(1280, 780)
        pump(.15)

    @classmethod
    def tearDownClass(cls):
        for window in cls.app.get_windows():
            window.destroy()
        pump()

    def setUp(self):
        for c in (self.app.interference, self.app.backlash):
            if hasattr(c, 'draft'):
                del c.draft
        self.load('parallel')
        self.initial = self.app.project_snapshot()

    def load(self, family):
        self.app.load_config_data(dict(format='solidcraft-riduttori/1', family=family,
                                       parameters=generate(family).values))
        pump()

    def tearDown(self):
        for c in (self.app.interference, self.app.backlash):
            if c.window:
                c.window.close()
            if c.thread:
                self.assertTrue(wait_until(lambda: not c.thread.is_alive(), 5))
        pump()

    def run_tool(self, c, *args):
        c.start(*args)
        self.assertTrue(wait_until(lambda: c.cancel is None, 25))
        self.assertIsNotNone(c.result, c.summary.get_text())
        return c.result

    def assert_revealed(self, widget):
        viewport = widget.get_ancestor(Gtk.ScrolledWindow).get_child()
        pump(.25)
        def revealed():
            ok, rect = widget.compute_bounds(viewport)
            return (ok and widget.get_mapped() and rect.get_height() > 0
                    and rect.get_y() + rect.get_height() > 0 and rect.get_y() < viewport.get_height())
        self.assertTrue(wait_until(revealed, 1.5), 'Result is outside its viewport')

    def test_resolution_manual_threshold_partial_and_invalid_integer(self):
        c = self.app.interference
        c.open()
        self.assertIn('37 poses', c.forecast.get_text())
        self.assertIn('10 µm', c.forecast.get_text())
        c.resolution.set_selected(2)
        self.assertIn('541 poses', c.forecast.get_text())
        c.step.set_text('0,1')
        self.assertEqual(c.resolution.get_selected(), 3)
        self.assertIn('10801 poses', c.forecast.get_text())
        self.assertIn('721', c.forecast.get_text())
        c.step.set_text('2.5')
        c.poses.set_text('3.00000000000000001')
        c.start()
        self.assertIsNone(c.result)
        self.assertIsNone(c.cancel)
        c.poses.set_text('3')
        c.tolerance.set_text('0,072')
        self.assertIn('72 µm', c.forecast.get_text())
        result = self.run_tool(c)
        self.assertEqual(result.completed_poses, 3)
        self.assertFalse(result.coverage_complete)
        self.assertIn('433', c.status.get_text())
        self.assertNotIn('3/3', c.coverage.get_text())
        self.assertIn('Partial', c.detail.get_text())
        c.triangles.set_text('1')
        self.assertFalse(c.save_json_button.get_sensitive())
        self.assertIsNone(c.result)
        self.assertIsNone(c.plan.row)
        result = self.run_tool(c)
        self.assertFalse(result.rows)
        self.assertFalse(c.fit_box.get_visible())
        self.assertFalse(c.findings.get_visible())
        self.assertEqual(self.app.project_snapshot(), self.initial)

    def test_blank_settings_remain_invalid_after_spin_update(self):
        for controller in (self.app.interference, self.app.backlash):
            controller.open()
            controller.step.set_text('')
            controller.step.update()
            self.assertEqual(controller.step.get_text(), '')
            if controller is self.app.backlash:
                controller.target.set_text('.5')
            controller.start()
            self.assertIsNone(controller.cancel)
            self.assertIsNone(controller.result)
            self.assertIn('Invalid', controller.summary.get_text())
            controller.window.close()

    def test_minima_at_two_outcomes_and_pose_inspection(self):
        c = self.app.interference
        c.open()
        c.resolution.set_selected(1)
        c.tolerance.set_text('0,072')
        r = self.run_tool(c)
        self.assertEqual((r.completed_poses, r.completed_pairs), (109, 654))
        self.assertEqual(len(c.filtered_rows()), 3)
        self.assertIn('24/109', c.detail.get_text())
        self.assertIn('0.0715179', c.detail.get_text())
        self.assertIn('950°', c.detail.get_text())
        self.assertIsNone(self.app.canvas.inspection_phase)
        self.assertFalse(c.fit_box.get_visible())
        c.mesh_button.emit('clicked')
        self.assertEqual([x['samples'] for x in c.filtered_rows()], [24, 85])
        c.list.select_row(c.list.get_row_at_index(1))
        self.assertIn('85/109', c.detail.get_text())
        self.assertIn('other outcomes', c.detail.get_text())
        self.assertEqual(c.plan.row['kind'], 'Separated')
        self.assertAlmostEqual(c.plan.phase, self.app.canvas.inspection_phase)
        c.tolerance.set_text('-')
        self.assertIsNone(c.result)
        self.assertIsNone(self.app.canvas.inspection_phase)
        self.assertEqual(self.app.project_snapshot(), self.initial)

    def test_iso_hypotheses_export_and_stale_dialog(self):
        c = self.app.interference
        c.open()
        result = self.run_tool(c)
        self.assertEqual(c.report_content('txt'), result.text())
        self.assertEqual(c.report_content('json'), result.json())
        self.assertTrue(c.fit_box.get_visible())
        c.fit.set_selected(2)
        self.assertIn('+20 µm', c.fit_result.get_text())
        self.assert_revealed(c.fit_result)
        c.list.select_row(c.list.get_row_at_index(1))
        self.assertEqual(c.fit.get_selected(), 0)
        c.fit.set_selected(3)
        self.assertIn('−10 … +14 µm', c.fit_result.get_text())
        c.mesh_button.emit('clicked')
        self.assertFalse(c.fit_box.get_visible())
        self.assertIn('0.0736008', c.detail.get_text())
        self.assertIn('690°', c.detail.get_text())
        self.assertEqual(len(c.filtered_rows()), 2)
        self.assertIs(result, c.result)
        packet = json.loads(c.report_content('json'))
        fits = packet.pop('supplemento_iso_286')['coppie']
        self.assertEqual(packet, json.loads(result.json()))
        self.assertEqual([f['clearance_um'] for f in fits], [[0, 20], [-10, 14]])
        self.assertEqual(fits[1]['shaft_mm'], [8.001, 8.010])
        self.assertIn('H7/k6', c.report_content('txt')[len(result.text()):])
        c.list.select_row(c.list.get_row_at_index(0))
        self.assertEqual(c.fit.get_selected(), 2)
        with patch.object(Gtk, 'FileChooserNative') as chooser:
            dialog = chooser.return_value
            dialog.get_property.return_value = None
            path = self.root/'interference.json'
            dialog.get_file.return_value = Gio.File.new_for_path(str(path))
            c.save_json_button.emit('clicked')
            callback = dialog.connect.call_args.args[1]
            c.fit.set_selected(4)
            callback(dialog, Gtk.ResponseType.ACCEPT)
            self.assertFalse(path.exists())
            c.save_json_button.emit('clicked')
            dialog.connect.call_args.args[1](dialog, Gtk.ResponseType.ACCEPT)
            self.assertEqual(json.loads(path.read_text())['supplemento_iso_286']['coppie'][0]['fit'], 'H7/p6')
        c.tolerance.set_text('.1')
        self.run_tool(c)
        self.assertFalse(c.fit_box.get_visible())
        c.list.select_row(c.list.get_row_at_index(1))
        self.assertEqual(c.fit.get_selected(), 4)
        c.fit.set_selected(0)
        self.assertEqual(len(json.loads(c.report_content('json'))['supplemento_iso_286']['coppie']), 1)
        c.window.close()
        c.open()
        self.run_tool(c)
        self.assertNotIn('supplemento_iso_286', c.report_content('json'))
        self.assertEqual(self.app.project_snapshot(), self.initial)

    def test_planetary_partial_mesh_selection(self):
        self.load('planetary')
        c = self.app.interference
        c.open()
        self.run_tool(c, Settings(max_poses=1))
        c.mesh_button.emit('clicked')
        self.assertEqual(len(c.filtered_rows()), 6)
        c.list.select_row(c.list.get_row_at_index(5))
        self.assertIn('Partial', c.detail.get_text())
        self.assertTrue(wait_until(lambda: c.plan.viewer.gl is not None))
        self.assertEqual(c.plan.viewer.inspection_indices, self.app.canvas.inspection_indices)
        c.plan.focus_choice.set_selected(2)
        self.assertEqual(c.plan.viewer.selected_indices, self.app.canvas.inspection_indices[1:])
        self.assertIsNone(c.plan.viewer.failure)

    def test_backlash_real_comparison_explicit_apply_and_undo(self):
        c = self.app.backlash
        c.open()
        self.assertEqual(c.target.get_text(), '')
        c.target.set_text('0,50')
        r = self.run_tool(c)
        self.assertTrue(r.applicable, r.reason)
        self.assertEqual(c.plan.design, r.design)
        self.assertIs(c.plan.original, self.app.design)
        self.assertEqual(c.proposed_values[1].get_text(), '80.466750')
        self.assertEqual(c.current_values[2].get_text(), '1.67078')
        self.assertEqual(c.proposed_values[2].get_text(), '1.44449')
        self.assert_revealed(c.proposed_values[1])
        self.assertIn('37/37', c.check_summary.get_text())
        self.assertIn('Pinion ↔ Input shaft', c.check_summary.get_text())
        self.assertIn('Wheel ↔ Output shaft', c.check_summary.get_text())
        self.assertEqual(self.initial, self.app.project_snapshot())
        c.seconds.set_text('-')
        self.assertIsNone(c.result)
        self.assertFalse(c.apply())
        self.assertIsNone(c.plan.original)
        c.seconds.set_text('120')
        self.run_tool(c)
        self.assertTrue(c.apply())
        self.assertFalse(c.apply())
        self.assertAlmostEqual(self.app.design.values['center_extra'], .466750, places=6)
        i = self.app.interference
        i.open()
        self.run_tool(i)
        i.mesh_button.emit('clicked')
        self.assertIn('0.2400860', i.detail.get_text())
        self.assertIn('960°', i.detail.get_text())
        self.app.undo_project()
        self.assertIsNone(i.result)
        self.assertEqual(self.initial, self.app.project_snapshot())

    def test_exact_backlash_target_and_changed_query(self):
        from precise_numbers import source
        c = self.app.backlash
        c.open()
        c.target.set_text('0,50000000000000001')
        r = self.run_tool(c, Settings(step_degrees=180))
        self.assertEqual(source(r.desired_backlash_mm), '0.50000000000000001')
        c.target.set_text('0.50000000000000002')
        self.assertIsNone(c.result)
        self.assertFalse(c.apply())
        self.assertEqual(self.app.project_snapshot(), self.initial)

    def test_inconsistent_check_counts_cannot_apply(self):
        c = self.app.backlash
        c.open()
        c.target.set_text('.50')
        r = self.run_tool(c, Settings(step_degrees=180))
        self.assertTrue(r.applicable)
        r.interference['completed_poses'] -= 1
        self.assertFalse(c.apply())
        self.assertEqual(self.app.project_snapshot(), self.initial)

    def test_unchanged_rejected_and_partial_cannot_apply(self):
        c = self.app.backlash
        c.open()
        c.target.set_text('0.15')
        c.start()
        self.assertFalse(c.apply_button.get_sensitive())
        self.assertIn('already', c.outcome.get_text())
        c.target.set_text('1.50')
        self.assertFalse(self.run_tool(c).applicable)
        self.assertIn('below 1', c.outcome.get_text())
        self.assertIsNone(c.plan.original)
        c.target.set_text('.50')
        self.assertFalse(self.run_tool(c, Settings(max_poses=1)).applicable)
        self.assertNotIn('1/1', c.check_summary.get_text())
        self.assertNotIn('No collisions', c.check_summary.get_text())
        self.assertFalse(c.apply())
        self.assertEqual(self.initial, self.app.project_snapshot())

    def test_expanded_dock_restore_and_reopen_command_width(self):
        a = self.app
        a.interference.open()
        pump(.2)
        a.tools.expand()
        pump(.2)
        a.interference.window.close()
        a.backlash.open()
        pump(.35)
        self.assertGreaterEqual(a.backlash.window.form.get_width(), 380)
        self.assertGreater(a.backlash.window.scroll.get_height(), 80)
