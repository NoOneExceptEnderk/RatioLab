# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the seven actual menu buttons against the same revision and nominal pair."""
import json
import unittest
import engineering
import test_workspace_theme_preferences as fixture
from test_interference_gui import pump, wait_until


class SharedProject(unittest.TestCase):
    setUpClass = classmethod(fixture.WorkspaceThemePreferencesTests.setUpClass.__func__)
    setUp = fixture.WorkspaceThemePreferencesTests.setUp
    close_apps = fixture.WorkspaceThemePreferencesTests.close_apps
    launch = fixture.WorkspaceThemePreferencesTests.launch

    def test_quality_change_keeps_metrology_usable_on_the_new_revision(self):
        from gi.repository import Gtk
        from quality_ui import open_quality
        a = self.launch()
        self.assertTrue(wait_until(lambda: a.design and not a.pending and not a._geometry_waiting))
        g = a.gear_measurement
        g.open()
        g.gauge.set_selected(2)
        old_query = g.result
        self.assertIsNotNone(old_query)
        dialog = open_quality(a)
        a.quality_entries['preview_mm'].set_text('0.1')
        dialog.response(Gtk.ResponseType.APPLY)
        self.assertTrue(wait_until(lambda: not dialog.get_visible(), 12))
        self.assertEqual(a.quality, {'preview_mm': .1})
        self.assertNotEqual(a.document.token, old_query['revision'])
        g.recommended.emit('clicked')
        self.assertTrue(g.current())
        self.assertIn('15.250402', g.result_summary.get_text())
        self.assertEqual(g.result['revision'], a.document.token)
        self.assertTrue(g.transfer_button.get_sensitive())

    def test_removing_a_stage_keeps_metrology_on_the_remaining_pair(self):
        from geometry import editor_defaults
        from stage_chain import PROJECT_FORMAT
        a = self.launch()
        a.load_config_data(dict(format=PROJECT_FORMAT, stages=[
            dict(family='parallel', parameters=dict(editor_defaults('parallel'), module=m), angle=0)
            for m in (2.5, 2)]))
        self.assertTrue(wait_until(lambda: a.design and not a.pending and not a._geometry_waiting))
        g = a.gear_measurement
        g.open()
        g.gauge.set_selected(2)
        old_query = g.result
        self.assertIsNotNone(old_query)
        a.stage_ui.apply('remove', 0, index=0)
        self.assertEqual(a.design.family, 'parallel')
        self.assertNotEqual(a.document.token, old_query['revision'])
        g.recommended.emit('clicked')
        self.assertTrue(g.current())
        self.assertIn('15.250402', g.result_summary.get_text())
        self.assertEqual(g.result['revision'], a.document.token)
        self.assertTrue(g.transfer_button.get_sensitive())

    def test_apply_read_measure_check_and_undo(self):
        a = self.launch()
        self.assertTrue(wait_until(lambda: a.design and not a.pending and not a._geometry_waiting))
        a.language.change('it')
        initial = a.project_snapshot()
        a.tools.show_chooser()
        a.language.refresh()
        # The controller registration order differs from the on-screen order.
        buttons = [row.get_child() for row in a.tools.commands]
        self.assertEqual([b.get_label() for b in buttons], [
            'Componenti e misura', 'Interferenze', 'Metrologia', 'Gioco operativo',
            'Distinta componenti', 'Rapporto di calcolo', 'Note del modello'])
        buttons[5].emit('clicked')
        r = a.reader_window.reader
        self.assertIn('0,15 mm', [v.value for v in r.pages[0]])
        r.links['backlash'].emit('clicked')
        c = a.backlash
        self.assertIsNotNone(c.window)
        c.target.set_text('0,50')
        c.start()
        self.assertTrue(wait_until(lambda: c.cancel is None and c.result, 25))
        self.assertTrue(c.result.applicable, c.summary.get_text())
        self.assertEqual(initial, a.project_snapshot())
        self.assertTrue(c.apply())
        if c.window:
            c.window.close()
        self.assertTrue(wait_until(lambda: a.design and not a.pending and not a._geometry_waiting))
        changed = a.document.token, a.project_snapshot()
        nominal = engineering.report_text(a.design)
        self.assertNotEqual(initial, changed[1])
        a.tools.show_chooser()
        buttons[5].emit('clicked')
        r = a.reader_window.reader
        self.assertIn('80,46675 mm', [v.value for v in r.pages[0]])
        self.assertIn('0,5 mm', [v.value for v in r.pages[0]])
        self.assertIn('1,44449', [v.value for v in r.pages[0]])
        self.assertIn('15,250402 mm', [v.value for v in r.pages[2]])
        r.index[2].emit('clicked')
        r.links['gear_measurement'].emit('clicked')
        g = a.gear_measurement
        g.gauge.set_selected(2)
        g.recommended.emit('clicked')
        self.assertIn('15.250402', g.result_summary.get_text())
        g.window.close()
        a.tools.show_chooser()
        buttons[6].emit('clicked')
        r = a.reader_window.reader
        self.assertEqual(r.chapter, 3)
        r.links['interference'].emit('clicked')
        c = a.interference
        c.start()
        self.assertTrue(wait_until(lambda: c.cancel is None and c.result, 25))
        self.assertEqual(c.result.completed_poses, 37)
        self.assertEqual(len(c.mesh_rows), 1)
        self.assertAlmostEqual(c.mesh_rows[0]['distance'], .240086, places=6)
        c.fit.set_selected(2)
        self.assertIn('supplemento_iso_286', json.loads(c.report_content('json')))
        c.window.close()
        self.assertEqual(nominal, engineering.report_text(a.design))
        a.tools.show_chooser()
        buttons[0].emit('clicked')
        a.components.select((1,))
        self.assertEqual(a.components.selected, (1,))
        a.components.window.close()
        a.tools.show_chooser()
        buttons[4].emit('clicked')
        b = a.bom_window.bom
        self.assertTrue(wait_until(lambda: len(b.rows)==2 and b.preview.render_serial, 25))
        b.list.select_row(b.rows[1])
        self.assertEqual(b.preview.selected_indices, (3,))
        b.window.close()
        pump(.16)
        self.assertEqual(changed, (a.document.token, a.project_snapshot()))
        a.undo_project()
        self.assertTrue(wait_until(lambda: a.design and not a.pending and not a._geometry_waiting))
        self.assertEqual(initial, a.project_snapshot())
        self.assertAlmostEqual(a.design.analysis['meshes'][0]['center_distance_mm'], 80.)
