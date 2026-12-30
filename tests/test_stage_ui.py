# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Display-backed desktop stage composition, project and picking regressions."""
import json
import unittest
from copy import deepcopy

import test_workspace_theme_preferences as fixtures
from test_workspace_theme_preferences import pump, wait_until
from geometry import defaults, FAMILIES
from model_catalog_ui import show
from project_document import Document
from stage_chain import PROJECT_FORMAT, stage_bounds


def project(*families):
    return dict(format=PROJECT_FORMAT, stages=[dict(family=f, parameters=defaults(f), angle=0) for f in families])


class StageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def test_tab_keeps_third_stage_draft(self):
        a = self.launch()
        second = Document(a.project_snapshot())
        a.load_config_data(project(*(['parallel'] * 4)))
        other = a.tabs.add(second)
        original, canvas, ui = a.document, a.canvas, a.stage_ui
        ui.select(2)
        ui.neighbours['previous'].set_active(False)
        canvas.zoom, canvas.pan_offset = 1.7, (2., 3., 1.)
        self.assertTrue(canvas.seek_motion_phase(.75))
        a.motion_speed_text.set_text('-')
        camera, token = canvas.camera_state(), original.token
        self.assertTrue(a.activate_tab(second.identity))
        self.assertIs(a.project_store, other.store)
        self.assertFalse(a.document.dirty)
        self.assertNotEqual(a.motion_speed_text.get_text(), '-')
        a.inputs['width'].set_text('18.125')
        a.refresh()
        self.assertTrue(a.activate_tab(original.identity))
        self.assertIs(a.document, original)
        self.assertIs(a.canvas, canvas)
        self.assertEqual(ui.active, 2)
        self.assertEqual(a.motion_speed_text.get_text(), '-')
        self.assertFalse(ui.neighbours['previous'].get_active())
        self.assertEqual(canvas.camera_state(), camera)
        self.assertEqual(canvas.motion_phase, .75)
        self.assertFalse(canvas.motion_playing)
        self.assertEqual(original.token, token)
        self.assertFalse(a.export_menu.get_sensitive())
        a.undo_project()
        self.assertFalse(original.dirty)
        self.assertTrue(a.activate_tab(second.identity))
        self.assertEqual(a.design.values['width'], 18.125)
        self.assertTrue(second.dirty)

    def test_tab_releases_hidden_manager_and_restores_assembly(self):
        a = self.launch()
        second = Document(a.project_snapshot())
        a.load_config_data(project('parallel', 'planetary'))
        a.tabs.add(second)
        original, ui = a.document, a.stage_ui
        ui.select(1, overview=True)
        ui.present()
        self.assertTrue(wait_until(lambda: ui.workbench.canvas.render_serial))
        manager, auxiliary = ui.manager, ui.workbench.canvas
        self.assertFalse(a.activate_tab(second.identity))
        auxiliary.zoom = 2.
        camera = auxiliary.camera_state()
        ui.angle.set_text('-')
        manager.close()
        self.assertTrue(a.activate_tab(second.identity))
        self.assertNotIn(manager, a.get_windows())
        self.assertFalse(ui.navigation.bar.get_visible())
        self.assertIsNone(auxiliary.gl)
        self.assertTrue(a.activate_tab(original.identity))
        self.assertTrue(ui.overview)
        self.assertEqual(ui.active, 1)
        self.assertEqual(ui.navigation.ordinal.get_text(), 'Stage 2 of 2')
        self.assertTrue(ui.navigation.assembly.get_active())
        self.assertFalse(original.dirty)
        ui.present()
        self.assertIsNot(ui.manager, manager)
        self.assertTrue(ui.angle.is_ancestor(ui.manager))
        self.assertTrue(wait_until(lambda: ui.workbench.canvas.render_serial))
        self.assertEqual(ui.workbench.canvas.camera_state(), camera)
        self.assertEqual(ui.angle.get_text(), '-')
        ui.set_increment(5)
        ui.workbench.slider.set_value(19)
        self.assertEqual(float(ui.rows[1]['angle']), 20)
        ui.angle.set_text('32.125')
        ui.apply_angle.emit('clicked')
        self.assertEqual(float(ui.rows[1]['angle']), 32.125)
        ui.manager.close()
        ui.release_manager()
        ui.release_manager()
        self.assertIsNone(ui.manager)

    def test_tab_preview_never_borrows_identical_family(self):
        a = self.launch()
        first = a.document
        other = a.tabs.add(Document(a.project_snapshot()))
        width = a.design.values['width']
        def speed():
            return a.metric_cards.get_first_child().get_next_sibling().get_child().result_value.get_text()
        original_speed = speed()
        a.inputs['width'].set_text('-')
        a.refresh()
        invalid = a.tabs.add(Document(a.project_snapshot()))
        self.assertTrue(a.activate_tab(other.document.identity))
        a.motion_speed_text.set_text('812')
        a.commit_motion_rate()
        self.assertNotEqual(speed(), original_speed)
        a.inputs['width'].set_text(str(width + 4))
        a.refresh()
        self.assertTrue(a.activate_tab(first.identity))
        self.assertEqual(a.inputs['width'].get_text(), '-')
        self.assertEqual(a.canvas.design.values['width'], width)
        self.assertEqual(speed(), original_speed)
        self.assertFalse(a.canvas.motion_valid)
        self.assertFalse(a.export_menu.get_sensitive())
        self.assertTrue(a.activate_tab(invalid.document.identity))
        self.assertIsNone(a.canvas.design)
        self.assertIsNone(a.metric_cards.get_first_child())
        self.assertFalse(a.export_menu.get_sensitive())

    def test_tab_duplicate_load_leaves_current_editor_bound(self):
        a = self.launch()
        old = a.tabs.active
        path = self.root / 'other.json'
        a.tabs.add(Document(a.project_snapshot(), path))
        with self.assertRaises(ValueError):
            a.load_config_data(project('parallel', 'planetary'), path)
        self.assertIs(a.tabs.active, old)
        self.assertIs(a.document, old.document)
        self.assertIs(a.project_store, old.store)
        self.assertIsNone(a.stage_ui.rows)
        self.assertEqual(a.project_snapshot(), old.document.current)

    def test_tab_late_dialog_response_cannot_dismiss_new_prompt(self):
        from gi.repository import Gtk
        a = self.launch()
        first = a.document
        other = a.tabs.add(Document(a.project_snapshot()))
        a.inputs['width'].set_text('18')
        a.activate_action('close', None)
        old = a.project_dialog
        self.assertFalse(a.activate_tab(other.document.identity))
        old.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.activate_tab(other.document.identity))
        self.assertTrue(a.activate_tab(first.identity))
        a.activate_action('close', None)
        current = a.project_dialog
        self.assertIsNotNone(current)
        old.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.project_dialog, current)
        self.assertIs(a.document, first)
        current.response(Gtk.ResponseType.CANCEL)

    def test_tab_checkpoint_and_failed_activation(self):
        a = self.launch()
        old = a.tabs.active
        broken = a.tabs.add(Document(dict(family='missing', values={}, raw={})))
        a.busy = True
        self.assertFalse(a.activate_tab(broken.document.identity))
        a.busy = False
        a.motion_speed_text.set_text('789')
        a.commit_motion_rate()
        stamp = a.tabs.stamp()
        self.assertFalse(a.activate_tab(broken.document.identity))
        self.assertIs(a.tabs.active, old)
        self.assertIs(a.project_store, old.store)
        self.assertEqual(a.document.token, stamp[:2])
        self.assertNotEqual(a.tabs.stamp(), stamp)
        self.assertEqual(a.motion_rpm, 789)
        self.assertFalse(a.motion_document_pending)
        self.assertEqual(json.loads(old.store.session.read_text())['snapshot']['values']['parallel']['input_rpm'], 789)
        self.assertFalse(a.current_answer(stamp))

    def test_tab_mixed_and_ordinary_filters_are_independent(self):
        from model_catalog_ui import apply_selection
        a = self.launch()
        other = a.tabs.add(Document(a.project_snapshot()))
        a.view_options['support'].set_active(True)
        apply_selection(a, 'planetary', 'mixed')
        a.mixed_editor.select(3)
        a.view_options['support'].set_active(False)
        a.view_options['section'].set_active(True)
        token = a.document.token
        self.assertTrue(a.activate_tab(other.document.identity))
        self.assertFalse(a.canvas.section)
        self.assertFalse(a.canvas.show_support)
        self.assertTrue(a.activate_tab(token[0]))
        self.assertEqual(a.mixed_editor.selected, 3)
        self.assertEqual(a.document.token, token)
        self.assertTrue(a.canvas.section)
        self.assertFalse(a.canvas.show_support)
        apply_selection(a, 'planetary', 'spur')
        self.assertTrue(a.canvas.show_support)

    def test_tab_pauses_live_motion_and_keeps_reversed_pose(self):
        a = self.launch()
        other = a.tabs.add(Document(a.project_snapshot()))
        a.load_config_data(project('parallel', 'planetary'))
        first, canvas = a.document, a.canvas
        canvas.set_motion_playing(True)
        frame = canvas.render_serial
        self.assertTrue(wait_until(lambda: canvas.render_serial >= frame + 5))
        phase = canvas.motion_phase
        self.assertGreater(phase, 0)
        self.assertTrue(a.activate_tab(other.document.identity))
        self.assertFalse(canvas.motion_playing)
        self.assertTrue(a.activate_tab(first.identity))
        self.assertFalse(canvas.motion_playing)
        self.assertEqual(canvas.motion_phase, phase)
        self.assertFalse(first.dirty)
        self.assertTrue(canvas.seek_motion_phase(.75))
        a.motion_speed_text.set_text('-750')
        a.commit_motion_rate()
        def pose():
            return [canvas.motion_plan.matrix(i, canvas.motion_phase) for i in range(len(a.design.parts))]
        expected = pose()
        token = first.token
        self.assertTrue(a.activate_tab(other.document.identity))
        self.assertTrue(a.activate_tab(first.identity))
        self.assertEqual(first.token, token)
        self.assertEqual(canvas.motion_phase, .75)
        self.assertEqual(pose(), expected)
        a.stage_ui.present()
        auxiliary = a.stage_ui.workbench.canvas
        self.assertTrue(wait_until(lambda: auxiliary.render_serial))
        self.assertEqual(auxiliary.motion_phase, .75)
        self.assertEqual([auxiliary.motion_plan.matrix(i, .75) for i in range(len(expected))], expected)

    def test_tab_pending_slider_release_belongs_to_old_project(self):
        from gi.repository import Gdk
        from types import SimpleNamespace
        a = self.launch()
        other = a.tabs.add(Document(a.project_snapshot()))
        a.load_config_data(project('parallel', 'parallel'))
        ui, first = a.stage_ui, a.document
        ui.present()
        ui.set_increment(5)
        view = ui.workbench
        view.begin_slide()
        view.slider.set_value(29)
        release = SimpleNamespace(get_modifier_state=lambda: 0,
                                  get_event_type=lambda: Gdk.EventType.BUTTON_RELEASE)
        view.scale_event(None, release)
        ui.manager.close()
        self.assertTrue(a.activate_tab(other.document.identity))
        pump(.05)
        self.assertFalse(a.document.dirty)
        self.assertEqual(float(first.current['stages'][0]['angle']), 30)
        self.assertTrue(a.activate_tab(first.identity))
        ui.present()
        ui.workbench.begin_slide()
        ui.workbench.slider.set_value(51)
        ui.manager.close()
        self.assertTrue(a.activate_tab(other.document.identity))
        self.assertEqual(float(first.current['stages'][0]['angle']), 30)

    def catalog(self, app, family):
        show(app)
        picker = app.model_catalog
        picker.choose(family)
        return picker

    def pinion_sheet(self, a, name='S1_Pinion'):
        from component_sheets_ui import Editor
        i = next(i for i, p in enumerate(a.design.parts) if p.name == name)
        editor = Editor(a, i)
        editor.part_entries['drawing'].set_text('P')
        editor.commit()
        editor.close()
        return i

    def test_manager_ordinary_sidebar_and_local_results(self):
        from ratio_display import ratio_parts
        a = self.launch()
        data = project('parallel', 'planetary')
        data['stages'][0]['parameters']['input_rpm'] = 1200
        a.load_config_data(data)
        ui = a.stage_ui
        self.assertTrue(a.find_combinations_button.get_visible())
        self.assertNotIn('of 2', a.catalog_summary.get_text())
        self.assertFalse(hasattr(a, 'stage_filters'))
        token = a.document.token
        ui.toggle.emit('clicked')
        self.assertIs(ui.manager.get_transient_for(), a.win)
        self.assertTrue(ui.manager.get_modal())
        self.assertTrue(ui.angle.is_ancestor(ui.manager))
        ui.number_buttons[1].emit('clicked')
        ui.detail.emit('clicked')
        self.assertFalse(ui.manager.get_visible())
        self.assertEqual(ui.navigation.ordinal.get_text(), 'Stage 2 of 2')
        self.assertTrue(ui.navigation.detail.get_active())
        self.assertEqual(a.family, 'planetary')
        self.assertEqual(tuple(a.io_role_selectors['io_scheme']), ('fixed','input'))
        self.assertEqual(a.motion_caption.get_text(), 'Global input speed')
        self.assertNotIn('+Z', a.motion_speed.get_tooltip_text())
        self.assertEqual(a.document.token, token)
        def verify():
            row = a.design.analysis['kinematics']['stage_results'][1]
            first = a.metric_cards.get_first_child()
            self.assertEqual(first.get_child().result_value.get_text(), ratio_parts(row['signed_ratio'])[0])
            speed = first.get_next_sibling().get_child()
            self.assertIn(f"{row['input_rpm']:+.6g}", speed.result_detail.get_text())
            self.assertEqual(speed.result_value.get_text(), f"{row['output_rpm']:+.2f}")
            self.assertNotEqual(first.get_next_sibling().get_next_sibling().get_child().get_first_child().get_text(), 'Stages')
        verify()
        for rpm in ('0', '-1200'):
            a.motion_speed_text.set_text(rpm)
            a.commit_motion_rate()
            verify()
        ui.toggle.emit('clicked')
        ui.assembly.emit('clicked')
        self.assertEqual(a.metric_cards.get_first_child().get_child().result_value.get_text(),
                         ratio_parts(a.design.analysis['signed_ratio'])[0])

    def test_hidden_manager_does_not_keep_closed_project_running(self):
        a = self.launch()
        path = self.root / 'transmission.json'
        path.write_text(json.dumps(project('parallel', 'planetary')), encoding='utf-8')
        a.open_project_path(path)
        ui = a.stage_ui
        ui.toggle.emit('clicked')
        self.assertTrue(wait_until(lambda: ui.workbench.canvas.render_serial))
        ui.detail.emit('clicked')
        self.assertFalse(ui.manager.get_visible())
        self.assertFalse(a.document.dirty)
        manager, auxiliary = ui.manager, ui.workbench.canvas
        a.win.close()
        self.assertFalse(a.project_alive)
        self.assertEqual(a.get_windows(), [])
        self.assertFalse(manager.get_realized())
        self.assertIsNone(auxiliary.gl)

    def test_cancel_keeps_manager_usable_until_save_and_close(self):
        from gi.repository import Gtk
        a = self.launch()
        path = self.root / 'assembly.json'
        a.load_config_data(project('parallel', 'planetary'), path)
        ui = a.stage_ui
        ui.present()
        ui.set_angle('35')
        ui.manager.close()
        a.win.close()
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.project_alive)
        self.assertTrue(a.document.dirty)
        ui.present()
        self.assertTrue(wait_until(lambda: ui.manager.get_mapped() and ui.workbench.canvas.render_serial))
        self.assertEqual(ui.angle.get_text(), '35')
        ui.manager.close()
        a.win.close()
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(float(json.loads(path.read_text())['stages'][0]['angle']), 35)
        self.assertFalse(a.project_store.session.exists())
        self.assertEqual(a.get_windows(), [])

    def test_snap_persistence_half_steps_and_close(self):
        import app_paths
        a = self.launch()
        a.load_config_data(project('parallel', 'planetary'))
        ui = a.stage_ui
        ui.toggle.emit('clicked')
        self.assertTrue(ui.snap.get_active())
        for value in ('0', '-1', 'NaN', 'Infinity', '360.1', '360.00000000000000001'):
            ui.increment.set_text(value)
            ui.increment.emit('activate')
            self.assertTrue(ui.increment.has_css_class('field-error'))
            self.assertEqual(a.workspace_preferences['stage_increment'], 15)
        ui.increment.set_text('2,5')
        ui.increment.emit('activate')
        for angle, expected in ((-1.25, -2.5), (1.25, 2.5), (361.35, 362.5), (-361, -360)):
            self.assertEqual(ui.handle.snap_angle(angle), expected)
        ui.snap.set_active(False)
        ui.angle.set_text('-39.012')
        ui.manager.close()
        self.assertFalse(a.document.dirty)
        saved = app_paths.ui_preferences(app_paths.load_preferences(legacy_root=a.BASE))
        self.assertEqual((saved['stage_snap'], saved['stage_increment']), (False, 2.5))

    def test_visibility_preserves_manager_drafts_and_errors(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel', 'hypoid'))
        ui = a.stage_ui
        ui.select(1)
        ui.toggle.emit('clicked')
        ui.angle.set_text('-39.012')
        ui.increment.set_text('0')
        ui.increment.emit('activate')
        error = ui.hint.get_text()
        for check in ui.neighbours.values():
            check.set_active(False)
            self.assertEqual((ui.angle.get_text(), ui.increment.get_text()), ('-39.012', '0'))
            self.assertTrue(ui.increment.has_css_class('field-error'))
            self.assertEqual(ui.hint.get_text(), error)
        self.assertFalse(a.canvas.stage_context)
        self.assertFalse(a.document.dirty)
        ui.angle.emit('activate')
        self.assertEqual(ui.increment.get_text(), '0')
        self.assertEqual(ui.hint.get_text(), error)
        self.assertEqual(str(ui.rows[1]['angle']), '-39.012')

    def test_placed_pair_signs_use_local_axes(self):
        from result_controls import items
        a = self.launch()
        data = project('bevel', 'hypoid', 'face')
        data['stages'][2]['parameters']['offset'] = -3
        a.load_config_data(data)
        for i in range(3):
            a.stage_ui.select(i)
            cards = items(a.design, i)
            self.assertEqual(cards[0][3], 'Signs about local shaft axes')
            if i:
                self.assertIn('local Y', cards[2][3])

    def test_folded_preview_commits_visible_mark_after_shift_change(self):
        from gi.repository import Gdk
        from unittest.mock import Mock, patch
        from test_stage_chain import stage
        a = self.launch()
        a.load_config_data(dict(format=PROJECT_FORMAT, stages=[
            stage('planetary', module=3, input_rpm=-1200), stage('bevel', 27),
            stage('bevel', 85), stage('parallel', module=1)]))
        ui = a.stage_ui
        ui.select(3, overview=True)
        grip = ui.handle
        self.assertTrue(wait_until(lambda: grip.available() and grip.get_width() > 0))
        gesture = Mock()
        shift = Gdk.ModifierType.SHIFT_MASK
        for down in (False, True):
            with self.subTest(down=down):
                gesture.get_current_event_state.return_value = shift if down else 0
                start, target = grip.point(), grip.point(-174.875)
                args = gesture, target[0]-start[0], target[1]-start[1]
                grip.begin(gesture, *start)
                grip.move(*args)
                shown = grip.angle
                self.assertAlmostEqual(shown, -174.875 if down else -180)
                self.assertEqual(len(a.canvas.stage_preview['stretches']), 2)
                self.assertFalse(a.document.dirty)
                gesture.get_current_event_state.return_value = 0 if down else shift
                grip.end(*args)
                self.assertEqual(float(ui.rows[3]['angle']), shown)
                self.assertIsNone(a.canvas.stage_preview)
                a.undo_project()
                self.assertFalse(a.document.dirty)
        with patch('stage_placement.preview', side_effect=ValueError('No clearance')):
            grip.begin(gesture, *start)
            grip.move(*args)
            self.assertIsNone(a.canvas.stage_preview)
            grip.end(*args)
            self.assertFalse(a.document.dirty)

    def test_angle_intent_is_distinct_from_reordering_identical_pairs(self):
        a = self.launch()
        data = project('planetary', 'parallel', 'parallel')
        data['stages'][1]['angle'] = '90.'
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(2, overview=True)
        self.assertTrue(a.canvas.seek_motion_phase(2.37))
        ui.set_angle('12.5')
        self.assertAlmostEqual(a.canvas.motion_phase, 2.37)
        ui.arrange([0, 2, 1], None, 2)
        self.assertEqual(a.config()['stages'][2]['angle'], '90.')
        self.assertEqual(a.canvas.motion_phase, 0)

    def test_identical_stage_permutation_resets_motion(self):
        a = self.launch()
        a.load_config_data(project('planetary', 'parallel', 'parallel'))
        ui = a.stage_ui
        ui.select(2, overview=True)
        self.assertEqual(ui.rows[1], ui.rows[2])
        self.assertTrue(a.canvas.seek_motion_phase(2.37))
        ui.arrange([0, 2, 1], None, 2)
        self.assertEqual(ui.active, 1)
        self.assertEqual(a.canvas.motion_phase, 0)

    def test_apply_invalid_angle_restores_focus(self):
        a = self.launch()
        a.load_config_data(project('planetary', 'parallel'))
        ui = a.stage_ui
        ui.toggle.emit('clicked')
        ui.angle.set_text('abc')
        ui.apply_angle.grab_focus()
        ui.apply_angle.emit('clicked')
        self.assertEqual(ui.angle.get_text(), 'abc')
        self.assertTrue(ui.manager.get_focus().is_ancestor(ui.angle))

    def test_placed_bevel_legend(self):
        a = self.launch()
        a.load_config_data(project('bevel', 'parallel'))
        owner = a.parameter_help
        for key, axis in [('pinion', '+X'), ('wheel', '+Z')]:
            owner.bindings[key].open()
            pump()
            footer = owner.diagram_legend.get_last_child().get_last_child()
            self.assertEqual(footer.get_text(), f'{key.title()} · local {axis}')
            owner.close()

    def test_tiny_roll_drag_preserves_source_until_commit(self):
        from gi.repository import Gdk
        from unittest.mock import Mock
        a = self.launch()
        data = project('planetary', 'parallel')
        data['stages'][0]['angle'] = '1e-600'
        a.load_config_data(data)
        ui = a.stage_ui
        grip = ui.handle
        for shift in (False, True):
            with self.subTest(shift=shift):
                ui.select(0, overview=True)
                self.assertTrue(wait_until(lambda: grip.available() and grip.get_width() > 0))
                gesture = Mock()
                gesture.get_current_event_state.return_value = Gdk.ModifierType.SHIFT_MASK if shift else 0
                start, target = grip.point(), grip.point(24.5)
                args = gesture, target[0]-start[0], target[1]-start[1]
                grip.begin(gesture, *start)
                grip.move(*args)
                self.assertEqual(ui.rows[0]['angle'], '1e-600')
                self.assertIsNotNone(a.canvas.stage_preview)
                grip.end(*args)
                self.assertAlmostEqual(float(ui.rows[0]['angle']), 24.5 if shift else 30)
                a.undo_project()
                self.assertEqual(ui.rows[0]['angle'], '1e-600')

    def test_huge_roll_drag_reduces_only_after_absolute_snap(self):
        a = self.launch()
        data = project('planetary', 'parallel')
        data['stages'][0]['angle'] = '1e512'
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(0, overview=True)
        grip = ui.handle
        self.assertTrue(wait_until(lambda: grip.available() and grip.get_width() > 0))
        a.workspace_preferences['stage_increment'] = 7
        start, target = grip.point(), grip.point(grip.start_angle+17)
        args = None, target[0]-start[0], target[1]-start[1]
        grip.begin(None, *start)
        grip.move(*args)
        self.assertEqual(ui.rows[0]['angle'], '1e512')
        self.assertIsNotNone(a.canvas.stage_preview)
        grip.end(*args)
        self.assertEqual(float(ui.rows[0]['angle']), ((10**512+17+3)//7*7)%360)
        a.undo_project()
        self.assertEqual(ui.rows[0]['angle'], '1e512')

    def test_manager_nested_actions_and_ordinary_io(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'planetary'))
        ui = a.stage_ui
        a.io_mode_buttons['reverse'].set_active(True)
        self.assertEqual(a.config()['stages'][0]['parameters']['io_scheme'], 'reverse')
        ui.select(1)
        a.io_role_selectors['io_scheme']['input'].set_selected(1)
        self.assertEqual(a.config()['stages'][1]['parameters']['io_scheme'], 'carrier_sun_ring')
        ui.toggle.emit('clicked')
        ui.replace.emit('clicked')
        self.assertIs(a.model_catalog.window.get_transient_for(), ui.manager)
        self.assertFalse(a.model_catalog.add.get_visible())
        a.model_catalog.choose('bevel')
        a.model_catalog.apply.emit('clicked')
        self.assertEqual(a.family, 'bevel')
        ui.add.emit('clicked')
        self.assertFalse(a.model_catalog.apply.get_visible())
        a.model_catalog.choose('parallel')
        a.model_catalog.add.emit('clicked')
        self.assertIs(ui.arranger.window.get_transient_for(), ui.manager)
        ui.arranger.confirm.emit('clicked')
        self.assertTrue(ui.number_buttons[2].get_visible())
        ui.remove.emit('clicked')
        self.assertEqual([row['family'] for row in a.config()['stages']], ['parallel', 'bevel'])
        ui.remove.emit('clicked')
        self.assertFalse(ui.manager.get_visible())
        self.assertFalse(ui.toggle.get_visible())

    def test_new_family_editor_matches_ordinary_controls(self):
        from result_controls import items
        from geometry import generate
        a = self.launch()
        for family in ('internal', 'face', 'worm', 'cycloidal', 'harmonic', 'wolfrom'):
            with self.subTest(family=family):
                a.load_config_data(dict(format='solidcraft-riduttori/1', family=family,
                                        parameters=defaults(family)))
                original = (a.catalog_summary.get_text(), tuple(a.inputs), tuple(a.io_mode_buttons),
                            tuple(a.io_role_selectors))
                expected = items(generate(family, defaults(family)))[2]
                a.load_config_data(project('parallel', family))
                a.stage_ui.select(1)
                self.assertEqual((a.catalog_summary.get_text(), tuple(a.inputs), tuple(a.io_mode_buttons),
                                  tuple(a.io_role_selectors)), original)
                self.assertIsNotNone(a.design, a.geometry_error_label.get_text())
                self.assertEqual(items(a.design, 1)[2], expected)
                self.assertFalse(a.document.dirty)

    def test_stage_navigation_compact(self):
        a = self.launch()
        self.assertTrue(wait_until(lambda: not a.win.has_css_class('opening')))
        a.win.set_default_size(1290, 850)
        a.language.change('it')
        a.load_config_data(project('planetary', 'parallel', 'bevel', 'hypoid'))
        ui, overlay = a.stage_ui, a.preview_overlay
        nav = ui.navigation
        self.assertTrue(wait_until(lambda: nav.detail.get_mapped() and overlay.get_width() > 900))
        self.assertEqual(nav.ordinal.get_text(), 'Stadio 1 di 4')
        self.assertEqual(nav.detail.get_child().get_last_child().get_text(), 'Dettaglio')
        self.assertEqual(nav.assembly.get_child().get_last_child().get_text(), 'Assieme')
        for glyph in (nav.detail.get_child().get_first_child(), nav.assembly.get_child().get_first_child()):
            self.assertEqual(glyph.get_width(), glyph.get_height())
        menu = nav.picker.get_popover()
        self.assertEqual(menu.get_position(), fixtures.Gtk.PositionType.TOP)

        # A wide parameter pane plus the open tools leave only part of the preview free.
        a.workspace_paned.set_position(a.workspace_paned.get_property('max-position'))
        a.tools.menu.set_active(True)
        self.assertTrue(wait_until(lambda: a.tools.box.get_width() and overlay.get_width() < 800))
        self.assertFalse(nav.detail.get_mapped())
        self.assertTrue(nav.picker.get_mapped() and ui.toggle.get_mapped())
        ok, bar = nav.bar.compute_bounds(overlay)
        self.assertTrue(ok)
        self.assertGreaterEqual(bar.get_x(), 0)
        self.assertFalse(bar.intersection(a.tools.box.compute_bounds(overlay)[1])[0])
        nav.picker.grab_focus()
        nav.picker.activate()
        self.assertTrue(wait_until(nav.assembly.get_mapped))
        self.assertTrue(nav.assembly.is_ancestor(menu))
        self.assertTrue(nav.rows[0].has_focus())
        self.assertTrue(nav.assembly.grab_focus())
        nav.assembly.activate()
        self.assertTrue(wait_until(lambda: ui.overview and not menu.get_visible()))
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[2].get_mapped))
        self.assertTrue(nav.rows[2].grab_focus())
        nav.rows[2].activate()
        self.assertTrue(wait_until(lambda: nav.ordinal.get_text() == 'Stadio 3 di 4'))
        self.assertTrue(ui.overview)
        a.tools.hide()
        self.assertTrue(wait_until(nav.assembly.get_mapped))
        self.assertTrue(nav.assembly.is_ancestor(nav.bar))
        self.assertTrue(nav.assembly.get_active())
        self.assertFalse(a.document.dirty)

    def test_stage_navigation_leaves_room_for_a_tall_notice_and_tools(self):
        a = self.launch()
        self.assertTrue(wait_until(lambda: not a.win.has_css_class('opening')))
        a.language.change('it')
        a.load_config_data(project('planetary', 'parallel', 'bevel', 'hypoid'))
        a.stage_ui.select(2)
        a.text_size.set_selected(2)
        a.win.set_default_size(1290, 730)
        pump(.5)
        a.inputs['module'].set_text('0')
        self.assertFalse(a.refresh())
        if not a.preview_notice.get_reveal_child():
            a.error_counter.emit('clicked')
        self.assertTrue(wait_until(a.preview_notice.get_child_revealed))
        a.tools.show_chooser()
        self.assertTrue(wait_until(lambda: a.tools.box.get_width() > 0))
        overlay = a.preview_overlay
        notice = a.preview_notice.compute_bounds(overlay)[1]
        self.assertGreaterEqual(notice.get_y(), 0)
        for widget in (a.stage_ui.navigation.bar, a.error_counter, a.tools.box):
            self.assertFalse(notice.intersection(widget.compute_bounds(overlay)[1])[0])
        self.assertTrue(a.error_reveal.get_mapped())

    def test_short_viewer_keeps_manager_clear_of_navigation_and_notices(self):
        a = self.launch()
        pump(.6)
        a.win.set_default_size(1280, 720)
        pump(.6)
        a.load_config_data(project('planetary', 'parallel', 'bevel', 'hypoid'))
        a.stage_ui.select(2)
        a.theme_switch.set_active(True)
        a.text_size.set_selected(2)
        pump(1)
        def bounds(widget):
            valid, rect = widget.compute_bounds(a.preview_overlay)
            self.assertTrue(valid)
            return rect
        toggle = bounds(a.stage_ui.toggle)
        self.assertFalse(toggle.intersection(bounds(a.view_menu))[0])
        nav = a.stage_ui.navigation
        self.assertFalse(bounds(nav.bar).intersection(bounds(a.navigation_controls))[0])
        self.assertGreaterEqual(bounds(nav.bar).get_x(), a.preview_overlay.get_width() / 2)
        icon = bounds(a.stage_ui.toggle.get_child())
        self.assertAlmostEqual(icon.get_y()+icon.get_height()/2, toggle.get_y()+toggle.get_height()/2, delta=1)
        a.inputs['module'].set_text('0')
        self.assertFalse(a.refresh())
        if not a.preview_notice.get_reveal_child():
            a.error_counter.emit('clicked')
        self.assertTrue(wait_until(a.preview_notice.get_child_revealed))
        self.assertFalse(bounds(a.stage_ui.toggle).intersection(bounds(a.preview_notice))[0])
        for widget in (a.preview_notice, a.navigation_controls, a.error_counter):
            self.assertFalse(bounds(nav.bar).intersection(bounds(widget))[0])
        self.assertFalse(bounds(a.tools.menu).intersection(bounds(a.preview_notice))[0])
        self.assertNotIn('Stage 3:', a.parameter_error.get_text())
        self.assertNotIn('Stage 3:', a.field_feedback['module'].get_text())
        self.assertIn('Stage 3:', a.geometry_error_label.get_text())
        a.stage_ui.toggle.emit('clicked')
        self.assertFalse(a.stage_ui.apply_angle.get_sensitive())

    def test_drag_wrap_preserves_full_turns_and_exact_typed_angle(self):
        a = self.launch()
        a.load_config_data(project('planetary', 'parallel'))
        ui = a.stage_ui
        ui.select(0, overview=True)
        ui.toggle.emit('clicked')
        ui.increment.set_text('7')
        ui.increment.emit('activate')
        ui.angle.set_text('-721.1234567890123456789')
        ui.angle.emit('activate')
        self.assertEqual(a.config()['stages'][0]['angle'], '-721.1234567890123456789')
        ui.manager.close()
        grip = ui.handle
        self.assertTrue(wait_until(lambda: grip.available() and grip.get_width() > 0))
        start, target = grip.point(), grip.point(-17)
        args = None, target[0]-start[0], target[1]-start[1]
        grip.begin(None, *start)
        grip.move(*args)
        self.assertEqual(grip.angle_text(), '-735°')
        grip.end(*args)
        self.assertEqual(float(a.config()['stages'][0]['angle']), -735)
        a.undo_project()
        self.assertEqual(a.config()['stages'][0]['angle'], '-721.1234567890123456789')

    def test_round2_sheet_source_after_undo_and_recovery(self):
        import component_sheets as sheets
        a = self.launch()
        a.load_config_data(project('bevel', 'parallel'))
        self.pinion_sheet(a, 'S2_Pinion')
        a.inputs['module'].set_text('0')
        self.assertFalse(a.refresh())
        recovered = a.project_store.read_recovery(a.project_store.session, FAMILIES)
        for action in ('remove', 'reset', 'recover', 'recover_same_family'):
            with self.subTest(action=action):
                if action.startswith('recover'):
                    other = project('planetary' if action == 'recover' else 'bevel', 'parallel')
                    other['stages'][1]['parameters']['module'] = 2.25
                    a.load_config_data(other)
                    a.restore_project_snapshot(recovered.current)
                    a.document = recovered
                if action == 'reset':
                    a.reset_defaults()
                else:
                    self.catalog(a, 'rack').remove.emit('clicked')
                self.assertIsNotNone(a.design)
                name = 'S2_Pinion' if action == 'reset' else 'S1_Pinion'
                i = next(i for i, p in enumerate(a.design.parts) if p.name == name)
                draft = sheets.draft(a.design, i, a.component_sheets)
                self.assertEqual(draft['fields'].get('drawing'), 'P')
                self.assertFalse(draft['stale'])
                a.undo_project()
                self.assertIsNone(a.design)

    def test_round2_legacy_invalid_snapshot_never_borrows_canvas(self):
        a = self.launch()
        a.load_config_data(project('bevel', 'parallel'))
        self.pinion_sheet(a, 'S2_Pinion')
        a.inputs['module'].set_text('0')
        self.assertFalse(a.refresh())
        old = a.project_snapshot()
        old.pop('sheet_source', None)
        a.load_config_data(project('bevel', 'planetary'))
        a.restore_project_snapshot(old)
        with self.assertRaisesRegex(ValueError, 'last valid model'):
            a.stage_ui.apply('remove', 0, index=0)
        self.assertEqual(a.component_sheets, old['component_sheets'])
        self.assertEqual(a.project_snapshot()['stages'], old['stages'])

    def test_round2_archive_rejection_before_canvas(self):
        import component_sheets as sheets
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel'))
        key = sheets.component_key(a.design, self.pinion_sheet(a))
        records = a.component_sheets['components']
        for i in range(500):
            sheets._archive(records, key, dict(records[key], fields={'drawing':str(i)}))
        a.project_changed()
        saved = deepcopy(a.component_sheets)
        for asynchronous in (False, True):
            with self.subTest(asynchronous=asynchronous):
                accepted = a.canvas.design
                a.inputs['module'].set_text('2.25')
                if asynchronous:
                    self.assertTrue(wait_until(lambda: not a.pending, 10))
                else:
                    self.assertFalse(a.refresh())
                self.assertIn('500 archived', a.geometry_error_label.get_text())
                self.assertTrue(a.canvas.design is accepted, 'Rejected candidate replaced the preview')
                self.assertFalse(a.canvas.motion_valid)
                self.assertEqual(a.component_sheets, saved)
                with self.assertRaisesRegex(ValueError, '500 archived'):
                    a.config()
                a.undo_project()
                self.assertTrue(a.canvas.motion_valid)

    def test_round2_fusion_desktop_snapshot(self):
        from pathlib import Path
        from unittest.mock import patch
        import fusion_connection
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel'))
        self.pinion_sheet(a)
        expected = a.config()
        a.output_dir = self.root/'fusion'
        with patch.object(a, 'background') as worker:
            a.send_fusion()
        a.component_sheets['components'].clear()
        client = fusion_connection.Client()
        with patch.object(fusion_connection.Client, '__enter__', return_value=client), \
             patch.object(client, 'status', return_value={'document': {'id':'offline', 'name':'Offline'}}), \
             patch.object(client, 'call', return_value={}) as bridge:
            worker.call_args.args[0]()
        manifest = Path(bridge.call_args.args[1]['manifest_path'])
        self.assertEqual(json.loads(manifest.with_name('model.config.json').read_text()), expected)

    def test_round2_speed_draft_vs_failed_commit(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel'))
        a.stage_ui.select(1)
        a.motion_speed_text.set_text('-')
        for failed in (False, True):
            if failed:
                a.commit_motion_rate()
            recovered = a.project_store.read_recovery(a.project_store.session, FAMILIES)
            a.restore_project_snapshot(recovered.current)
            a.document = recovered
            self.assertEqual(a.motion_speed_text.get_text(), '-')
            self.assertTrue(a.motion_rate_editing)
            self.assertEqual(a.motion_input_invalid, failed)
            self.assertEqual(a.motion_rate_error.get_visible(), failed)
        a.undo_project()
        self.assertFalse(a.document.dirty)

    def test_round1_tools_open_before_and_after_chain(self):
        from gi.repository import Gtk
        a = self.launch()
        data = project('parallel', 'bevel')
        for tool in (a.interference, a.backlash, a.combination_search):
            with self.subTest(tool=tool.title if hasattr(tool, 'title') else type(tool).__module__):
                a.load_config_data(dict(format='solidcraft-riduttori/1', family='parallel',
                                        parameters=defaults('parallel')))
                tool.open()
                a.load_config_data(data)
                self.assertIsNotNone(a.design)
                self.assertTrue(a.canvas.motion_valid)
                token = a.document.token
                if tool.window:
                    tool.window.close()
                if tool is a.combination_search:
                    shortcut = a.tools.shortcuts.get_item(2)
                    self.assertTrue(shortcut.get_action().activate(Gtk.ShortcutActionFlags.EXCLUSIVE, a.win, None))
                    self.assertIsNone(tool.window)
                else:
                    tool.open()
                    self.assertIn('stage', tool.context.get_text().lower())
                    self.assertEqual(tool.run_button.get_sensitive(), tool is a.interference)
                    if tool is a.interference:
                        from interference import Settings
                        tool.start(Settings(max_poses=1, max_seconds=3))
                        self.assertTrue(wait_until(lambda: tool.cancel is None, 10))
                        self.assertIsNotNone(tool.result, tool.summary.get_text())
                    tool.window.close()
                self.assertEqual((a.document.token, a.document.dirty, a.config()), (token, False, data))

    def test_round1_saved_speed_undo_before_and_after_activation(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel'))
        a.stage_ui.select(1)
        a.motion_speed_text.set_text('90.00000000000000001')
        self.assertTrue(a.save_project(path=a.project_store.folder/'round1.json'))
        saved = a.config()
        for text, commit in (('-', False), ('-41.00000000000000002', False), ('-41.00000000000000002', True)):
            with self.subTest(text=text, commit=commit):
                a.motion_speed_text.set_text(text)
                self.assertEqual(a.document.current['stages'], saved['stages'])
                self.assertEqual(a.document.current['raw']['bevel']['input_rpm'], text)
                if commit:
                    a.commit_motion_rate()
                a.undo_project()
                self.assertEqual(a.stage_ui.active, 1)
                self.assertEqual(a.config(), saved)
                self.assertFalse(a.document.dirty)

    def test_round1_invalid_last_stage_recovery(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'bevel'))
        a.stage_ui.select(1)
        a.inputs['module'].set_text('0')
        self.assertFalse(a.refresh())
        recovery = a.project_store.read_recovery(a.project_store.session, FAMILIES)
        self.catalog(a, 'rack').remove.emit('clicked')
        self.assertEqual(a.design.family, 'parallel')
        a.undo_project()
        self.assertEqual(a.stage_ui.active, 1)
        nav = a.stage_ui.navigation
        self.assertEqual(nav.ordinal.get_text(), 'Stage 2 of 2')
        self.assertTrue(nav.bar.get_visible())
        self.assertTrue(a.stage_ui.toggle.get_visible())
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[0].get_mapped))
        self.assertFalse(nav.rows[0].get_sensitive())
        self.assertEqual(nav.rows[0].ratio.get_text(), '—')
        nav.picker.popdown()
        a.load_config_data(project('parallel', 'bevel'))
        a.restore_project_snapshot(recovery.current)
        self.assertEqual(a.stage_ui.active, 1)
        a.reset_defaults()
        self.assertTrue(a.canvas.motion_valid)

    def test_round1_unconfirmed_speed_recovery_and_undo(self):
        a = self.launch()
        data = project('parallel', 'bevel')
        for text in ('-', '-83.00000000000000001'):
            with self.subTest(text=text):
                a.load_config_data(data)
                a.stage_ui.select(1)
                a.motion_speed_text.set_text(text)
                self.assertTrue(a.document.dirty)
                recovered = a.project_store.read_recovery(a.project_store.session, FAMILIES)
                snapshot = recovered.current
                self.assertEqual(snapshot['stages'], data['stages'])
                self.assertEqual(snapshot['raw']['bevel']['input_rpm'], text)
                a.restore_project_snapshot(snapshot)
                a.document = recovered
                self.assertEqual((a.stage_ui.active, a.motion_speed_text.get_text()), (1, text))
                a.commit_motion_rate()
                if text == '-':
                    self.assertTrue(a.motion_input_invalid)
                    self.assertEqual(a.document.current['raw']['bevel']['input_rpm'], text)
                else:
                    self.assertEqual(a.config()['stages'][0]['parameters']['_decimal_inputs']['input_rpm'], text)
                a.undo_project()
                self.assertFalse(a.document.dirty)
                self.assertEqual(a.config(), data)

    def test_round1_repair_invalid_active(self):
        a = self.launch()
        data = project('parallel', 'bevel', 'planetary')
        data['stages'][0]['parameters']['module'] = 2.25
        for remove in (False, True):
            with self.subTest(remove=remove):
                a.load_config_data(data)
                a.stage_ui.select(1)
                a.inputs['module'].set_text('0')
                self.assertFalse(a.refresh())
                if remove:
                    self.catalog(a, 'rack').remove.emit('clicked')
                else:
                    a.reset_defaults()
                self.assertIsNotNone(a.design)
                self.assertTrue(a.canvas.motion_valid)
                expected = deepcopy(data['stages'][::2] if remove else data['stages'])
                if not remove:
                    # A reset uses the new editor speed only on the repaired
                    # stage. The loaded transmission keeps its original input.
                    expected[1]['parameters']['input_rpm'] = 500
                self.assertEqual(a.config()['stages'], expected)
                self.assertEqual(a.config()['stages'][0]['parameters']['input_rpm'], 1500)
                a.undo_project()
                self.assertEqual((a.stage_ui.active, float(a.inputs['module'].get_text())), (1, 0))

    def test_round1_section_uses_active_plane(self):
        import ctypes as C
        from gl_loader import bind_function
        a = self.launch()
        data = project('parallel', 'parallel', 'parallel')
        for row in data['stages']:
            row['angle'] = 90
        a.load_config_data(data)
        a.stage_ui.select(2)
        c = a.canvas
        a.view_options['section'].set_active(True)
        serial = c.render_serial
        self.assertTrue(wait_until(lambda: c.render_serial > serial))
        c.make_current()
        plane = C.c_float()
        get_uniform = bind_function(c.gl.lib, 'GetUniformfv', None, [C.c_uint, C.c_int, C.POINTER(C.c_float)])
        get_uniform(c.program, c.locations['sectionY'], C.byref(plane))
        bounds = stage_bounds(a.design, 2)
        self.assertAlmostEqual(plane.value, (bounds[0][1]+bounds[1][1])/2, places=4)

    def test_round1_inactive_family_draft(self):
        a = self.launch()
        self.catalog(a, 'rack').apply.emit('clicked')
        a.inputs['module'].set_text('2.750000000000000001')
        self.catalog(a, 'parallel').apply.emit('clicked')
        self.catalog(a, 'bevel').add.emit('clicked')
        a.stage_ui.arranger.confirm.emit('clicked')
        saved = a.config()
        recovered = a.project_store.read_recovery(a.project_store.session, FAMILIES)
        a.restore_project_snapshot(recovered.current)
        a.stage_ui.select(1)
        self.catalog(a, 'parallel').remove.emit('clicked')
        self.catalog(a, 'rack').apply.emit('clicked')
        self.assertEqual(a.inputs['module'].get_text(), '2.750000000000000001')
        a.load_config_data(saved)
        a.stage_ui.select(1)
        self.catalog(a, 'parallel').remove.emit('clicked')
        self.catalog(a, 'rack').apply.emit('clicked')
        self.assertEqual(float(a.inputs['module'].get_text()), defaults('rack')['module'])
        a.inputs['module'].set_text('3.25')
        self.catalog(a, 'parallel').apply.emit('clicked')
        self.catalog(a, 'bevel').add.emit('clicked')
        a.stage_ui.arranger.confirm.emit('clicked')
        self.assertTrue(a.save_project(path=a.project_store.folder/'inactive.json'))
        a.new_project()
        self.catalog(a, 'rack').apply.emit('clicked')
        self.assertEqual(float(a.inputs['module'].get_text()), defaults('rack')['module'])

    def test_round1_rack_draft_from_one_row_envelope(self):
        a = self.launch()
        self.catalog(a, 'rack').apply.emit('clicked')
        a.inputs['module'].set_text('-')
        self.catalog(a, 'parallel').apply.emit('clicked')
        self.catalog(a, 'bevel').add.emit('clicked')
        a.stage_ui.arranger.confirm.emit('clicked')
        a.stage_ui.select(0, overview=True)
        a.stage_ui.set_angle('12')
        a.stage_ui.select(1)
        self.catalog(a, 'parallel').remove.emit('clicked')
        self.assertEqual(len(a.config()['stages']), 1)
        self.catalog(a, 'rack').apply.emit('clicked')
        self.assertEqual(a.inputs['module'].get_text(), '-')

    def test_round1_sheet_to_chain(self):
        import component_sheets as sheets
        a = self.launch()
        i = next(i for i, p in enumerate(a.design.parts) if p.name == 'S1_Pinion')
        a.component_sheets = sheets.apply(a.design, i, {}, {}, {'drawing':'P'}, sheets.draft(a.design, i)['checks'])
        a.project_changed()
        self.catalog(a, 'bevel').add.emit('clicked')
        a.stage_ui.arranger.gaps[0].emit('clicked')
        a.stage_ui.arranger.confirm.emit('clicked')
        self.assertTrue(a.stage_ui.multiple, a.stage_ui.arranger.message.get_text() if a.stage_ui.arranger else '')
        i = next(i for i, p in enumerate(a.design.parts) if p.name == 'S2_Pinion')
        self.assertEqual(sheets.draft(a.design, i, a.component_sheets)['fields'], {'drawing':'P'})

    def test_round1_sheet_to_ordinary(self):
        import component_sheets as sheets
        a = self.launch()
        a.load_config_data(project('bevel', 'parallel'))
        i = next(i for i, p in enumerate(a.design.parts) if p.name == 'S2_Pinion')
        a.component_sheets = sheets.apply(a.design, i, {}, {}, {'drawing':'P'}, sheets.draft(a.design, i)['checks'])
        a.project_changed()
        self.catalog(a, 'rack').remove.emit('clicked')
        self.assertEqual(a.design.family, 'parallel', a.model_catalog.reason.get_text() if a.model_catalog else '')
        i = next(i for i, p in enumerate(a.design.parts) if p.name == 'S1_Pinion')
        self.assertEqual(sheets.draft(a.design, i, a.component_sheets)['fields'], {'drawing':'P'})

    def test_from_ordinary_cancel_insert_edit_reorder_and_recover(self):
        a = self.launch()
        original = a.project_snapshot()
        token = a.document.token
        self.catalog(a, 'planetary').add.emit('clicked')
        a.stage_ui.arranger.gaps[0].emit('clicked')
        a.stage_ui.arranger.window.close()
        self.assertEqual((a.project_snapshot(), a.document.token), (original, token))
        self.catalog(a, 'parallel').add.emit('clicked')
        a.stage_ui.arranger.gaps[0].emit('clicked')
        a.stage_ui.arranger.confirm.emit('clicked')
        self.assertEqual((a.stage_ui.active, a.document.index), (0, 1))
        a.inputs['module'].set_text('2.100000000000000001')
        self.assertTrue(wait_until(lambda: not a.pending and a.design))
        rows = a.config()['stages']
        self.assertEqual(rows[0]['parameters']['_decimal_inputs']['module'], '2.100000000000000001')
        self.assertEqual(rows[1]['parameters']['module'], 2)
        self.catalog(a, 'hypoid').arrange.emit('clicked')
        ar = a.stage_ui.arranger
        ar.gaps[2].emit('clicked')
        ar.confirm.emit('clicked')
        self.assertEqual(a.config()['stages'], rows[::-1])
        self.assertEqual(a.stage_ui.active, 1)
        after = a.config()
        restored = a.project_store.read_recovery(a.project_store.session, FAMILIES)
        self.assertEqual(restored.current['stages'], after['stages'])
        a.undo_project()
        self.assertEqual(a.config()['stages'], rows)
        a.redo_project()
        self.assertEqual(a.config(), after)
        path = self.root/'pair.json'
        self.assertTrue(a.save_project(path=path))
        a.load_config_data(json.loads(path.read_text()), path)
        a.stage_ui.select(1)
        self.assertEqual(a.config(), after)
        self.assertFalse(a.document.dirty)
        self.assertEqual(a.document.current, a.project_snapshot())

    def test_replace_remove_and_noop(self):
        a = self.launch()
        data = project('parallel', 'bevel', 'planetary')
        data['stages'][0]['parameters']['input_rpm'] = -70
        a.load_config_data(data)
        a.stage_ui.select(1)
        before = a.document.token
        picker = self.catalog(a, 'rack')
        self.assertFalse(picker.add.get_sensitive())
        self.assertFalse(picker.apply.get_sensitive())
        picker.arrange.emit('clicked')
        ar = a.stage_ui.arranger
        ar.gaps[2].emit('clicked')
        ar.confirm.emit('clicked')
        self.assertEqual(a.document.token, before)
        self.catalog(a, 'hypoid').apply.emit('clicked')
        self.assertEqual([s['family'] for s in a.design.stages], ['parallel','hypoid','planetary'])
        self.catalog(a, 'rack').remove.emit('clicked')
        self.assertEqual((a.stage_ui.active, a.family), (1, 'planetary'))
        a.stage_ui.select(0)
        self.catalog(a, 'bevel').remove.emit('clicked')
        self.assertEqual(a.motion_rpm, -70)
        self.assertFalse(a.stage_ui.toggle.get_visible())
        self.assertEqual(a.document.index, 3)
        a.undo_project()
        self.assertEqual(len(a.config()['stages']), 2)

    def test_imported_decimal_comma_in_both_viewers(self):
        a = self.launch()
        data = project('parallel', 'parallel')
        data['stages'][0]['angle'] = '12,5'
        path = self.root / 'comma.json'
        path.write_text(json.dumps(data))
        a.request_open(path)
        self.assertEqual(a.document.path, path)
        ui = a.stage_ui
        ui.select(0, overview=True)
        self.assertAlmostEqual(ui.handle.start_angle, 12.5)
        ui.present()
        self.assertTrue(wait_until(lambda: ui.manager.get_mapped() and ui.workbench.canvas.render_serial))
        self.assertAlmostEqual(ui.workbench.slider.get_value(), 12.5)
        ui.angle.set_text('12,5')
        ui.angle.emit('activate')
        self.assertFalse(a.document.dirty)
        self.assertEqual(a.document.index, 0)
        ui.manager.close()

    def test_global_load_edit_from_second_stage_survives_history_and_save(self):
        a = self.launch()
        data = project('parallel', 'parallel')
        data['stages'][0]['parameters'].update(input_rpm=1200, input_torque=8, efficiency=90)
        data['stages'][1]['parameters'].update(input_torque=12, efficiency=70)
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1)
        self.assertEqual(a.config(), data)
        self.assertFalse(a.document.dirty)
        self.assertEqual(a.inputs['input_torque'].get_text(), '8')
        self.assertEqual(a.inputs['efficiency'].get_text(), '90')
        a.inputs['input_torque'].set_text('10.00000000000000001')
        self.assertTrue(a.refresh())
        self.assertAlmostEqual(a.design.analysis['output']['torque_magnitude_Nm'], 81)
        a.inputs['efficiency'].set_text('80')
        self.assertTrue(a.refresh())
        self.assertAlmostEqual(a.design.analysis['output']['torque_magnitude_Nm'], 72)
        a.undo_project()
        self.assertEqual(ui.active, 1)
        self.assertAlmostEqual(a.design.analysis['output']['torque_magnitude_Nm'], 81)
        a.redo_project()
        ui.apply('move', 0, source=1, target=0)
        self.assertAlmostEqual(a.design.analysis['output']['torque_magnitude_Nm'], 72)
        path = self.root / 'loads.rtlb'
        self.assertTrue(a.save_project(path=path))
        key = a.document.identity
        a.new_tab()
        a.close_tab(key)
        a.request_open(path)
        self.assertEqual(a.document.path, path)
        ui.select(1)
        self.assertEqual(a.inputs['efficiency'].get_text(), '80')
        self.assertEqual(a.config()['stages'][0]['parameters']['_decimal_inputs']['input_torque'],
                         '10.00000000000000001')
        self.assertAlmostEqual(a.design.analysis['output']['torque_magnitude_Nm'], 72)
        self.assertFalse(a.document.dirty)

    def test_stage_navigation(self):
        a = self.launch()
        a.load_config_data(project('planetary', 'parallel', 'bevel', 'hypoid'))
        ui = a.stage_ui
        before = a.document.token, a.document.index, a.document.dirty
        nav = ui.navigation
        self.assertTrue(wait_until(nav.bar.get_mapped))
        self.assertEqual(nav.ordinal.get_text(), 'Stage 1 of 4')
        self.assertTrue(nav.detail.get_active())
        nav.assembly.emit('clicked')
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[3].get_mapped))
        self.assertEqual([r.ratio.get_text() for r in nav.rows], ['+4:1', '-3:1', '-2:1', '-2:1'])
        self.assertTrue(all(r.picture.get_paintable() for r in nav.rows))
        self.assertEqual(nav.rows[2].name.get_text(), 'Bevel gear pair')
        self.assertTrue(nav.rows[0].mark.get_visible())
        nav.rows[2].emit('clicked')
        self.assertFalse(nav.picker.get_popover().get_visible())
        self.assertEqual((ui.active, ui.overview, a.family), (2, True, 'bevel'))
        self.assertEqual(nav.ordinal.get_text(), 'Stage 3 of 4')
        self.assertTrue(nav.assembly.get_active())
        self.assertEqual(a.metric_cards.get_first_child().get_child().result_value.get_text(), '-48')
        parts = set(a.design.analysis['stage_chain']['stages'][2]['part_indices'])
        self.assertEqual(a.canvas.stage_highlight, parts)
        nav.detail.emit('clicked')
        self.assertEqual(a.canvas.stage_focus, parts)
        self.assertEqual(a.metric_cards.get_first_child().get_child().result_value.get_text(), '-2')
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[2].mark.get_mapped))
        self.assertFalse(nav.rows[0].mark.get_visible())
        self.assertTrue(nav.rows[2].has_focus())
        nav.picker.popdown()
        self.assertEqual((a.document.token, a.document.index, a.document.dirty), before)
        self.assertIsNone(ui.manager)

    def test_stage_navigation_draft(self):
        a = self.launch()
        data = project('parallel', 'parallel')
        data['stages'][1]['parameters']['width'] = 17
        a.load_config_data(data)
        ui = a.stage_ui
        nav = ui.navigation
        self.assertTrue(wait_until(nav.picker.get_mapped))
        a.motion_speed_text.set_text('-')
        before = a.document.token
        nav.assembly.emit('clicked')
        self.assertFalse(ui.overview)
        self.assertTrue(nav.detail.get_active())
        self.assertFalse(nav.assembly.get_active())
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[1].get_mapped))
        self.assertFalse(nav.rows[1].get_sensitive())
        self.assertFalse(nav.rows[2].get_visible())
        nav.picker.popdown()
        self.assertEqual((ui.active, a.motion_speed_text.get_text()), (0, '-'))
        self.assertEqual(a.document.token, before)
        a.motion_speed_text.set_text('1200')
        a.commit_motion_rate()
        nav.picker.popup()
        self.assertTrue(wait_until(lambda: nav.rows[1].get_mapped() and nav.rows[1].get_sensitive()))
        nav.rows[1].emit('clicked')
        self.assertEqual(nav.ordinal.get_text(), 'Stage 2 of 2')
        self.assertEqual(float(a.inputs['width'].get_text()), 17)

    def test_stage_navigation_keypress_cannot_follow_a_project_switch(self):
        a = self.launch()
        single = Document(a.project_snapshot())
        a.load_config_data(project('parallel', 'parallel', 'parallel', 'parallel'))
        ui = a.stage_ui
        nav = ui.navigation
        self.assertTrue(wait_until(nav.bar.get_mapped))
        nav.picker.popup()
        self.assertTrue(wait_until(nav.rows[3].get_mapped))
        for button in (nav.rows[3], nav.assembly, ui.toggle):
            with self.subTest(button=button):
                clicks = []
                button.connect('clicked', clicks.append)
                self.assertTrue(button.activate())
                # GTK completes a keyboard activation after its pressed animation.
                a.load_config_data(project('parallel', 'parallel'))
                self.assertTrue(wait_until(lambda: bool(clicks)))
                self.assertEqual((ui.active, ui.overview), (0, False))
                self.assertEqual(nav.ordinal.get_text(), 'Stage 1 of 2')
                self.assertTrue(nav.detail.get_active())
                self.assertIsNone(ui.manager)
                self.assertFalse(a.document.dirty)
        a.tabs.add(single)
        nav.picker.activate()
        self.assertTrue(a.activate_tab(single.identity))
        pump(.5)
        self.assertFalse(nav.picker.get_popover().get_visible())
        self.assertFalse(nav.bar.get_mapped())

    def test_detail_and_assembly(self):
        a = self.launch()
        data = project('parallel','planetary','bevel','hypoid')
        a.load_config_data(data)
        c, ui = a.canvas, a.stage_ui
        ui.select(1)
        a.view_options['housing'].set_active(True)
        plan = a.design.analysis['stage_chain']['stages']
        self.assertEqual(set(a.components.visible_indices()), set(plan[1]['part_indices']))
        camera = c.camera_state()
        self.assertAlmostEqual(c.ground_z, stage_bounds(a.design, 1)[0][2])
        for side in ('previous','next'):
            ui.neighbours[side].set_active(False)
        self.assertFalse(c.stage_context)
        self.assertEqual(camera, c.camera_state())
        ui.toggle.emit('clicked')
        self.assertFalse(ui.overview)
        ui.assembly.emit('clicked')
        self.assertTrue(ui.overview)
        self.assertTrue(c.motion_plan.supported)
        self.assertEqual(a.config(), data)
        self.assertFalse(a.document.dirty)
        ui.select(0, overview=True)
        ui.angle.set_text('32.00000000000000001')
        ui.angle.emit('activate')
        self.assertEqual(a.config()['stages'][0]['angle'], '32.00000000000000001')
        self.assertNotEqual(a.design.analysis['stage_chain']['stages'][3]['output'], plan[3]['output'])
        for j in (0, 2, 3):
            ui.select(j, overview=True)
            self.assertTrue(wait_until(lambda: c.get_width() > 0 and c.get_height() > 0))
            grip = ui.handle
            self.assertTrue(grip.available())
            start = grip.point()
            target = grip.point(grip.start_angle+15)
            args = (None, target[0]-start[0], target[1]-start[1])
            grip.begin(None, *start)
            grip.move(*args)
            self.assertIsNotNone(c.stage_preview)
            self.assertEqual(a.config()['stages'][j]['angle'], ui.rows[j]['angle'])
            grip.end(*args)
            self.assertIsNone(c.stage_preview)
            self.assertAlmostEqual(float(a.config()['stages'][j]['angle']), 45 if not j else 15)
        self.assertEqual(a.document.index, 4)

    def test_drag_repeated_instances_and_cancel_preserve_sheets(self):
        import component_sheets as sheets
        a = self.launch()
        data = project('parallel', 'parallel', 'parallel', 'parallel')
        for i, stage in enumerate(data['stages']):
            stage['parameters']['module'] = 2+.25*i
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1)
        pinion = next(i for i,p in enumerate(a.design.parts) if p.name == 'S2_Pinion')
        draft = sheets.draft(a.design, pinion)
        a.component_sheets = sheets.apply(a.design, pinion, {}, {}, {'drawing':'S2'}, draft['checks'])
        a.project_changed()
        saved = deepcopy(a.config())
        before = a.document.token
        for cancel in (True, False):
            picker = self.catalog(a, 'planetary')
            self.assertFalse(picker.add.get_sensitive())
            picker.arrange.emit('clicked')
            ar = ui.arranger
            self.assertTrue(wait_until(lambda: ar.cards[1].get_width() > 0))
            def center(w):
                ok, box = w.compute_bounds(ar.strip)
                self.assertTrue(ok)
                return box.get_x()+box.get_width()/2
            start = center(ar.cards[1])
            end = center(ar.gaps[3])
            ar.drag.emit('drag-begin', start, 30)
            ar.drag.emit('drag-update', end-start, 0)
            self.assertEqual(ar.order, [0, 2, 1, 3])
            ar.drag.emit('drag-end', end-start, 0)
            self.assertEqual(a.config(), saved)
            if cancel:
                ar.gaps[0].emit('clicked')
                ar.window.close()
                self.assertEqual((ui.active, a.document.token, a.config()), (1, before, saved))
            else:
                ar.confirm.emit('clicked')
        self.assertEqual(ui.active, 2)
        moved = next(i for i,p in enumerate(a.design.parts) if p.name == 'S3_Pinion')
        self.assertEqual(sheets.draft(a.design, moved, a.component_sheets)['fields'], {'drawing':'S2'})
        a.undo_project()
        self.assertEqual(a.config(), saved)

    def test_signed_rate_and_incomplete_recovery(self):
        a = self.launch()
        data = project('parallel', 'parallel')
        data['stages'][1]['parameters']['input_rpm'] = 240
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1)
        a.motion_speed_text.set_text('-83.00000000000000001')
        a.commit_motion_rate()
        rows = a.config()['stages']
        self.assertEqual(rows[1], data['stages'][1])
        self.assertEqual(rows[0]['parameters']['_decimal_inputs']['input_rpm'], '-83.00000000000000001')
        self.assertAlmostEqual(a.design.values['input_rpm'], -83)
        token = a.document.token
        ui.select(0)
        ui.select(1)
        self.assertEqual(a.document.token, token)
        a.inputs['module'].set_text('-')
        a.refresh()
        recovered = a.project_store.read_recovery(a.project_store.session, FAMILIES)
        a.restore_project_snapshot(recovered.current)
        self.assertEqual(ui.active, 1)
        self.assertEqual(a.inputs['module'].get_text(), '-')
        a.undo_project()
        self.assertEqual(a.config()['stages'], rows)

    def test_single_returns_to_plain_model_and_preserves_nonzero_angle(self):
        a = self.launch()
        data = project('parallel', 'bevel')
        data['stages'][0]['angle'] = '40.00000000000001'
        a.load_config_data(data)
        a.stage_ui.select(1)
        self.catalog(a, 'rack').remove.emit('clicked')
        self.assertEqual(a.config()['stages'], data['stages'][:1])
        self.assertFalse(a.stage_ui.navigation.bar.get_visible())
        self.catalog(a, 'parallel').apply.emit('clicked')
        self.assertEqual(a.config()['stages'], data['stages'][:1])
        a.undo_project()
        a.stage_ui.select(0)
        self.catalog(a, 'rack').remove.emit('clicked')
        self.assertEqual(a.config()['family'], 'bevel')
        self.assertFalse(a.stage_ui.toggle.get_visible())
        self.assertFalse(a.stage_ui.navigation.bar.get_visible())
        self.assertTrue(a.find_combinations_button.get_visible())

    def test_select_geometry_and_tooth_focus_on_second_instance(self):
        a = self.launch()
        a.load_config_data(project('parallel', 'parallel'))
        ui, c = a.stage_ui, a.canvas
        ui.select(0, overview=True)
        self.assertTrue(wait_until(lambda: c.get_width() and c.get_height() and c.render_serial))
        token = a.document.token
        def ids():
            buf = c._part_id_frame()
            return {i-1 for i in buf[::4] if i}, buf
        second = set(a.design.analysis['stage_chain']['stages'][1]['part_indices'])
        visible, buf = ids()
        self.assertTrue(visible & second)
        pixels = [i for i, index in enumerate(buf[::4]) if index-1 in second]
        i = pixels[len(pixels)//2]
        scale = c.get_scale_factor()
        width = c.get_width()*scale
        c.emit('component-click', (i % width+.5)/scale, c.get_height()-(i//width+.5)/scale, False)
        self.assertEqual((ui.active, ui.overview), (1, False))
        focused, _ = ids()
        self.assertTrue(focused)
        self.assertTrue(focused <= second)
        a.tooth_tips.focus('pinion_topping_mm')
        self.assertTrue(wait_until(lambda: c.tooth_detail is not None))
        self.assertEqual(c.tooth_detail.part_name, 'S2_Pinion')
        self.assertEqual(a.document.token, token)

    def stage_point(self, canvas, stage):
        """Find an exposed surface independently of neighbour picking."""
        focus = canvas.stage_focus
        try:
            canvas.stage_focus = None
            image = canvas._part_id_frame()
        finally:
            canvas.stage_focus = focus
        self.assertTrue(image)
        parts = canvas.design.analysis['stage_chain']['stages'][stage]['part_indices']
        ids = image[::4]  # These small fixtures have fewer than 255 parts.
        scale = canvas.get_scale_factor()
        width = canvas.get_width() * scale
        inside = [i for i, p in enumerate(ids) if p-1 in parts and
                  3*width <= i < len(ids)-3*width and
                  all(ids[i+d] == p for d in (-3, 3, -3*width, 3*width))]
        self.assertTrue(inside)
        i = inside[len(inside)//2]
        return (i % width+.5)/scale, canvas.get_height()-(i//width+.5)/scale

    def test_click_translucent_neighbour_switches_editor_not_document(self):
        from math import pi
        a = self.launch()
        data = project('planetary', 'parallel', 'planetary', 'bevel')
        data['stages'][1]['angle'] = 30
        data['stages'][2]['angle'] = 150
        a.load_config_data(data)
        ui, c = a.stage_ui, a.canvas
        ui.select(2)
        token = a.document.token
        c.yaw, c.tilt, c.zoom = -1.24, -pi/2, .65
        self.assertTrue(wait_until(lambda: c.get_width() and c.get_height() and c.render_serial))
        target = self.stage_point(c, 3)
        self.assertIsNone(c.pick_component(*target))
        c.emit('component-click', *target, True)
        self.assertEqual(ui.active, 2)
        ui.neighbours['next'].set_active(False)
        c.emit('component-click', *target, False)
        self.assertEqual(ui.active, 2)
        ui.neighbours['next'].set_active(True)
        c.emit('component-click', *target, False)
        self.assertEqual((ui.active, a.family, ui.overview), (3, 'bevel', False))
        self.assertEqual(ui.navigation.ordinal.get_text(), 'Stage 4 of 4')
        self.assertFalse(a.components.selected)
        c.zoom = .48
        c.emit('component-click', *self.stage_point(c, 3), False)
        self.assertTrue(a.components.selected, 'The newly active gear remains selectable')
        a.pick_mode.set_selected(0)
        c.emit('component-click', *self.stage_point(c, 2), False)
        self.assertEqual((ui.active, a.family), (2, 'planetary'))
        self.assertEqual((a.document.token, a.document.dirty, a.config()), (token, False, data))

    def test_neighbour_occlusion_is_directional_and_removes_the_entire_stage(self):
        from math import pi
        a = self.launch()
        data = project('planetary', 'parallel', 'bevel')
        data['stages'][1]['angle'] = 45
        a.load_config_data(data)
        ui, c = a.stage_ui, a.canvas
        ui.select(1)
        c.yaw, c.zoom = -1.24, .71
        self.assertTrue(wait_until(lambda: c.get_width() and c.get_height() and c.render_serial))

        def capture():
            images = []
            c.capture_png(lambda image, error: images.append(image))
            self.assertTrue(images[0])
            return images[0]

        for tilt, blocked, visible in ((-2.35, 'previous', 'next'), (-.8, 'next', 'previous')):
            with self.subTest(tilt=tilt):
                c.tilt = tilt
                both = capture()
                ui.neighbours[blocked].set_active(False)
                without_blocker = capture()
                ui.neighbours[visible].set_active(False)
                alone = capture()
                for check in ui.neighbours.values():
                    check.set_active(True)
                self.assertTrue(both == without_blocker, 'Only the rear neighbour should be drawn')
                self.assertTrue(both != alone, 'The rear neighbour must still be visible')
        ui.select(2)
        c.zoom, c.tilt = .5, 0.
        target = self.stage_point(c, 1)
        rear = capture()
        c.tilt = -pi
        front = capture()
        ui.neighbours['previous'].set_active(False)
        self.assertTrue(front == capture(), 'The front stage should disappear entirely')
        ui.neighbours['previous'].set_active(True)
        c.emit('component-click', target[0], c.get_height()-target[1], False)
        self.assertEqual(ui.active, 2)
        c.tilt = 0.
        self.assertTrue(rear == capture())
        c.emit('component-click', *target, False)
        self.assertEqual(ui.active, 1)
        self.assertFalse(a.document.dirty)

    def test_manager_3d_navigation_shares_selection_not_camera(self):
        from math import pi
        a = self.launch()
        data = project('planetary', 'parallel', 'bevel')
        data['stages'][1]['angle'] = '32.125'
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(2)
        token = a.document.token
        ui.toggle.emit('clicked')
        self.assertTrue(hasattr(ui, 'workbench'), 'Manage stages needs its own 3D view')
        view = ui.workbench
        c = view.canvas
        self.assertTrue(wait_until(lambda: c.get_mapped() and c.render_serial))
        main = a.canvas.camera_state()
        c.yaw, c.tilt, c.zoom = -1.24, -pi, .55
        self.assertFalse(set(c.stage_context) & {p-1 for p in c._part_id_frame(neighbours=True)[::4]})
        c.tilt = 0
        target = self.stage_point(c, 1)
        self.assertEqual(a.canvas.camera_state(), main)
        c.emit('component-click', *target, False)
        self.assertEqual((ui.active, a.family, ui.overview), (1, 'parallel', False))
        self.assertTrue(ui.manager.get_visible())
        self.assertTrue(ui.number_buttons[1].has_css_class('selected'))
        self.assertEqual((ui.angle.get_text(), view.slider.get_value()), ('32.125', 32.125))
        self.assertEqual(c.stage_context, a.canvas.stage_context)
        self.assertEqual((a.canvas.yaw, a.canvas.tilt), main[:2])
        ui.neighbours['next'].set_active(False)
        self.assertEqual(c.stage_context, set(a.design.analysis['stage_chain']['stages'][0]['part_indices']))
        view.show_all.emit('clicked')
        self.assertIsNone(c.stage_focus)
        self.assertTrue(ui.overview)
        c.tilt, c.zoom = -pi/2, 1.
        c.emit('component-click', *self.stage_point(c, 0), False)
        self.assertEqual((ui.active, ui.overview), (0, True))
        view.isolate.emit('clicked')
        self.assertFalse(ui.overview)
        self.assertFalse(c.stage_context)
        ui.manager.close()
        ui.toggle.emit('clicked')
        self.assertTrue(wait_until(lambda: c.get_mapped() and c.get_width() > 0))
        self.assertEqual((a.config(), a.document.token, a.document.dirty), (data, token, False))

    def test_manager_axial_view_centres_the_shaft_and_restores_the_camera(self):
        from math import atan2, degrees
        from component_geometry import project as screen_point
        a = self.launch()
        data = project('bevel', 'parallel', 'planetary')
        data['stages'][0]['parameters']['io_scheme'] = 'reverse'
        data['stages'][1]['angle'] = '30'
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1)
        ui.present()
        view = ui.workbench
        c, grip = view.canvas, view.handle
        self.assertTrue(wait_until(lambda: c.render_serial and grip.get_width()))
        original = c.camera_state()
        view.axial.emit('clicked')
        c.finish_camera_transition()
        def check_axis(angle):
            x, y = screen_point(grip.origin, *grip.camera())
            self.assertAlmostEqual(x, c.get_width()/2)
            self.assertAlmostEqual(y, c.get_height()/2)
            u, v = grip.point()
            self.assertAlmostEqual(degrees(atan2(y-v, u-x)), angle, places=5)
            for step in range(0, 360, 15):
                u, v = grip.point(step)
                self.assertGreater(min(u, v, c.get_width()-u, c.get_height()-v), 15)
        check_axis(30)
        view.dial.emit('clicked')
        self.assertFalse(grip.get_visible())
        view.dial.emit('clicked')
        self.assertTrue(grip.get_visible())
        ui.set_angle('-90')
        c.finish_camera_transition()
        check_axis(-90)
        view.axial.emit('clicked')
        c.finish_camera_transition()
        self.assertEqual(c.camera_state()[:4], original[:4])
        self.assertEqual(c.camera_center, c.camera_target)
        self.assertEqual(a.document.index, 1)

    def test_manager_angle_preview_cancel_commit_and_restore(self):
        a = self.launch()
        data = project('planetary', 'parallel', 'bevel')
        data['stages'][1]['angle'] = '-721.1234567890123456789'
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1)
        ui.toggle.emit('clicked')
        self.assertTrue(hasattr(ui, 'workbench'), 'Manage stages needs an angle slider and grip')
        view = ui.workbench
        self.assertTrue(wait_until(lambda: view.canvas.render_serial and view.handle.get_width()))
        ui.increment.set_text('7.5')
        ui.increment.emit('activate')
        token = a.document.token
        self.assertAlmostEqual(view.slider.get_value(), -1.123456789)
        view.begin_slide()
        view.slider.set_value(28)
        self.assertIsNotNone(view.canvas.stage_preview)
        self.assertIsNone(a.canvas.stage_preview)
        self.assertEqual(float(ui.angle.get_text()), -690)
        self.assertEqual((a.config(), a.document.token), (data, token))
        view.finish_slide(False)
        self.assertIsNone(view.canvas.stage_preview)
        self.assertEqual(ui.angle.get_text(), data['stages'][1]['angle'])
        self.assertFalse(a.document.dirty)
        view.begin_slide()
        for value in (8, 24, 27):
            view.slider.set_value(value)
        view.finish_slide(True)
        self.assertEqual(float(a.config()['stages'][1]['angle']), -690)
        self.assertEqual(a.document.index, 1)
        self.assertIs(view.canvas.design, a.design)
        self.assertIsNone(view.canvas.stage_preview)
        view.axial.emit('clicked')
        view.canvas.finish_camera_transition()
        grip = view.handle
        start, end = grip.point(), grip.point(45)
        grip.begin(None, *start)
        grip.move(None, end[0]-start[0], end[1]-start[1])
        self.assertIsNotNone(view.canvas.stage_preview)
        self.assertEqual(float(ui.angle.get_text()), -675)
        grip.cancel()
        self.assertIsNone(view.canvas.stage_preview)
        self.assertEqual(float(ui.angle.get_text()), -690)
        ui.manager.close()
        a.undo_project()
        self.assertEqual(a.config(), data)

    def test_invalid_operation_and_navigation_leave_model_clean(self):
        a = self.launch()
        data = project('parallel', 'planetary')
        a.load_config_data(data)
        ui = a.stage_ui
        ui.select(1, overview=True)
        before = a.document.token
        ui.set_angle('not a number')
        self.assertTrue(ui.angle.has_css_class('field-error'))
        a.rebuild_options({'variant':'two_stage'})
        self.assertEqual(a.config(), data)
        self.assertEqual(a.document.token, before)
        self.assertIsNotNone(a.design)
        ui.select(0, overview=True)
        self.assertTrue(wait_until(lambda: a.canvas.get_width() > 0))
        grip = ui.handle
        grip.begin(None, *grip.point())
        grip.move(None, 45, 28)
        self.assertIsNotNone(a.canvas.stage_preview)
        grip.cancel()
        self.assertIsNone(a.canvas.stage_preview)
        self.assertEqual(a.document.token, before)
