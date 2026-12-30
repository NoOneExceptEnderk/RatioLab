# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK mixed train editor, projected wheel handle and document boundaries."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import test_workspace_theme_preferences as fixtures
from gi.repository import Gdk, Gtk
from test_interference_gui import wait_until
from model_catalog_ui import apply_selection
from component_geometry import project
import gui_workflow


class MixedUI(unittest.TestCase):
    setUpClass = fixtures.WorkspaceThemePreferencesTests.__dict__['setUpClass']
    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def test_support_follows_mixed_transitions(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'mixed')
        saved = app.config()
        apply_selection(app, 'planetary', 'spur')
        support = app.view_options['support']
        support.set_active(False)
        app.load_config_data(saved)
        self.assertTrue(app.canvas.show_support)
        support.set_active(False)
        app.rebuild_options({'body1': 'cage'})
        self.assertFalse(app.canvas.show_support)
        app.undo_project()
        self.assertFalse(app.canvas.show_support)
        support.set_active(True)
        apply_selection(app, 'planetary', 'spur')
        self.assertFalse(app.canvas.show_support)
        support.set_active(True)
        app.undo_project()
        self.assertIsNotNone(app.mixed_editor)
        support.set_active(False)
        app.redo_project()
        self.assertTrue(app.canvas.show_support)

    def test_measurement_marker_matches_pick_ray(self):
        from component_geometry import ray
        from components_ui import Controller
        camera = ((2, 4, 6), 80, 1.2, .4, .6, 800, 600, .7)
        origin, direction = ray(475, 220, *camera)
        point = tuple(a + 320*b for a, b in zip(origin, direction))
        canvas = SimpleNamespace(scene=SimpleNamespace(radius=120), tooth_detail=None)
        (canvas.camera_center, canvas.camera_radius, canvas.zoom, canvas.yaw,
         canvas.tilt, width, height, canvas.roll) = camera
        controller = SimpleNamespace(app=SimpleNamespace(canvas=canvas), points=[(0, point)], cursor=None)
        cr = Mock()
        Controller.draw(controller, None, cr, width, height)
        x, y = cr.arc.call_args.args[:2]
        self.assertAlmostEqual(x, 475)
        self.assertAlmostEqual(y, 220)

    def test_draft_snapshot_boundary(self):
        from project_document import equivalent, validate_snapshot
        from precise_numbers import attach, from_text
        app = self.launch()
        original = app.project_snapshot()
        values = {'variant': 'spur'}
        attach(values, 'width', from_text('13.12345678901234567'))
        app.inactive_planetary = dict(family='planetary', values={'planetary': values},
            raw={'planetary': {'width': '13.12345678901234567', 'bore': '-'}},
            automatic={'planetary': ['width']})
        app.project_changed()
        recovered = app.project_store.read_recovery(app.project_store.session, app.families)
        draft = recovered.current
        self.assertTrue(recovered.dirty)
        self.assertTrue(equivalent(original, recovered.clean))
        app.restore_project_snapshot(original)
        self.assertIsNone(app.inactive_planetary)
        app.restore_project_snapshot(draft)
        self.assertTrue(equivalent(draft, app.project_snapshot()))
        self.assertEqual(app.inactive_planetary['raw']['planetary']['bore'], '-')
        self.assertEqual(app.inactive_planetary['values']['planetary']['width'].expression,
                         values['width'].expression)
        draft['inactive_planetary']['automatic']['planetary'].append('missing')
        with self.assertRaises(ValueError):
            validate_snapshot(draft, app.families)

    def test_signed_control_and_active_sources(self):
        import motion_controls
        from precise_numbers import attach, from_text
        app = self.launch()
        apply_selection(app, 'planetary', 'spur')
        app.building = True
        try:
            motion_controls.configure(app, {'variant': 'mixed', 'input_rpm': -125},
                                      [('input_rpm', 'Input', 3000, -45000, 64000, 1)])
            for text in ('Signed', '-45,000', '+64,000'):
                self.assertIn(text, app.motion_speed.get_tooltip_text())
            app.inputs['width'].set_text('12.12345678901234567')
            attach(app.values['planetary'], 'angle4', from_text('22.345678901234567'))
            app.values['planetary']['kind4'] = 'parallel'
            app.option_values['variant'] = 'mixed'
            active = app.read_values()
            self.assertEqual(active['input_rpm'], -125)
            self.assertNotIn('kind4', active)
            self.assertNotIn('angle4', active)
            self.assertNotIn('angle4', active['_decimal_inputs'])
            self.assertEqual(active['_decimal_inputs']['width'], '12.12345678901234567')
        finally:
            app.option_values.pop('variant', None)
            app.building = False

    def test_explosion_controls_with_existing_plan(self):
        app = self.launch()
        canvas = app.canvas
        original = canvas.design
        canvas.set_motion_playing(False)
        app.set_explosion(.5)
        app.motion_play.emit('clicked')
        self.assertEqual(canvas.exploded, 0)
        canvas.set_motion_playing(False)
        try:
            canvas.design = SimpleNamespace(family='planetary', values={'variant': 'mixed'})
            app.set_explosion(.5)
            app.motion_play.emit('clicked')
            self.assertEqual(canvas.exploded, .5)
            app.set_explosion(.8)
            self.assertTrue(canvas.motion_playing)
            self.assertTrue(canvas.seek_motion_phase(.75))
            self.assertEqual(canvas.exploded, .8)
            self.assertIs(canvas.display_motion_plan, canvas.motion_plan)
        finally:
            canvas.design = original
            canvas.set_motion_playing(False)
            app.set_explosion(0)

    def test_projected_handle(self):
        from mixed_ui import WheelHandle
        app = self.launch()
        view = app.canvas
        view.set_motion_playing(False)
        angles = []
        handle = WheelHandle(app, angles.append)
        handle.set_stage(dict(origin_xy=(18, 30), output_xy=(42, 30), z_mm=11))
        self.assertTrue(wait_until(lambda: handle.get_width() > 0))
        camera = view.camera_state()
        def point(x, y):
            return project((x, y, 11), view.camera_center, view.camera_radius, view.zoom,
                           view.yaw, view.tilt, view.get_width(), view.get_height(), view.roll)
        x, y = point(42, 30)
        self.assertTrue(handle.contains(x, y))
        self.assertFalse(handle.contains(0, 0))
        self.assertIs(app.preview_overlay.pick(x, y, Gtk.PickFlags.DEFAULT), handle)
        handle.drag.emit('drag-begin', x, y)
        a, b = point(18, 45)
        handle.drag.emit('drag-update', a-x, b-y)
        self.assertFalse(angles)
        handle.drag.emit('drag-end', a-x, b-y)
        self.assertAlmostEqual(angles[0], 90)
        self.assertEqual(camera, view.camera_state())
        handle.drag.emit('drag-begin', x, y)
        handle.drag.emit('drag-update', a-x, b-y)
        token = app.document.token
        self.assertTrue(handle.key_pressed(None, Gdk.KEY_Escape, 0, 0))
        handle.drag.emit('drag-end', a-x, b-y)
        handle.drag.emit('drag-begin', x, y)
        handle.drag.emit('drag-update', a-x, b-y)
        cx, cy = point(18, 30)
        handle.drag.emit('drag-end', cx-x, cy-y)
        handle.drag.emit('drag-begin', x, y)
        handle.drag.emit('drag-update', a-x, b-y)
        handle.drag.emit('cancel', None)
        handle.drag.emit('drag-end', a-x, b-y)
        self.assertEqual(len(angles), 1)
        self.assertEqual(app.document.token, token)
        app.set_explosion(1)
        self.assertFalse(handle.contains(x, y))
        handle.close()

    def test_stage_tooltip_keeps_signed_ratio_at_rest_and_in_reverse(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'mixed')
        for rpm in (3000, 0, -3000):
            with self.subTest(rpm=rpm):
                app.motion_speed_text.set_text(str(rpm))
                app.motion_speed_text.emit('activate')
                self.assertTrue(wait_until(lambda: app.design and app.design.values['input_rpm'] == rpm))
                tooltip = app.mixed_editor.buttons[3].get_tooltip_text()
                self.assertEqual(tooltip.split(' · ')[-1], 'i -3')

    def test_spur_standard_speed_reuses_scene(self):
        app = self.launch()
        apply_selection(app, 'spur', None)
        self.assertTrue(wait_until(lambda: app.design and app.design.family == 'spur' and app.canvas.scene))
        self.assertNotIn('construction_preset', app.design.values)
        self.assertEqual(app.option_values['construction_preset'], 'standard')
        scene = app.canvas.scene
        app.motion_speed_text.set_text('1234')
        app.motion_speed_text.emit('activate')
        self.assertTrue(wait_until(lambda: app.design and app.design.values['input_rpm'] == 1234))
        self.assertTrue(app.canvas.scene is scene, 'RPM-only edit rebuilt the Spur scene')

    def test_context_preset_and_undo(self):
        app = self.launch()

        def labels():
            return [item.get_string() for item in app.construction_selector.get_model()]

        def control():
            if app.family == 'differential':
                return app.differential_selectors['carrier_style']
            return next(widget for widget in app.sections['bearings'][1]
                        if isinstance(widget, Gtk.DropDown) and
                        any(item.get_string() == 'Shaft support bearings' for item in widget.get_model()))

        for family, variant, key, index, blocked in (
                ('differential', 'straight', 'carrier_style', 1, ['Cage', 'Windowed']),
                ('cycloidal', 'single', 'bearing_mode', 2, ['Two-sided pin support'])):
            apply_selection(app, family, variant)
            for label in blocked:
                with self.subTest(preset=label):
                    app.construction_selector.set_selected(labels().index(label))
                    before = app.read_values()
                    history = app.document.index
                    control().set_selected(index)
                    self.assertEqual(app.read_values()[key], 'split' if index == 1 else 'shaft')
                    self.assertEqual(app.option_values['construction_preset'], 'standard')
                    self.assertNotIn('construction_preset', app.read_values())
                    self.assertTrue(set(blocked).isdisjoint(labels()))
                    self.assertEqual(app.document.index, history + 1)
                    app.undo_project()
                    self.assertEqual(app.read_values(), before)
                    self.assertEqual(app.construction_selector.get_selected_item().get_string(), label)
                    app.redo_project()
                    control().set_selected(0)
                    self.assertIn(label, labels())

    def test_parallel_compound_preset_and_undo(self):
        from parallel_multistage import VARIANTS
        app = self.launch()
        apply_selection(app, 'parallel', 'spur')

        def labels():
            return [item.get_string() for item in app.construction_selector.get_model()]

        app.construction_selector.set_selected(labels().index('Double hub'))
        self.assertEqual(app.read_values()['construction_preset'], 'double_hub')
        before = app.document.index
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                apply_selection(app, 'parallel', variant)
                self.assertEqual(app.read_values()['variant'], variant)
                self.assertEqual(app.option_values['construction_preset'], 'standard')
                self.assertNotIn('construction_preset', app.read_values())
                self.assertNotIn('Double hub', labels())
                self.assertEqual(app.document.index, before + 1)
                app.undo_project()
                self.assertEqual(app.read_values()['variant'], 'spur')
                self.assertEqual(app.read_values()['construction_preset'], 'double_hub')
                self.assertEqual(app.construction_selector.get_selected_item().get_string(), 'Double hub')

    def test_stage_path_and_history(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'spur')
        app.inputs['width'].set_text('13')
        app.combination_search.open(quick=True)
        apply_selection(app, 'planetary', 'mixed')
        self.assertIsNone(app.combination_search.window)
        self.assertFalse(app.find_combinations_button.get_sensitive())
        self.assertFalse(app.io_frame.get_visible())
        app.combination_search.open(quick=True)
        self.assertIsNone(app.combination_search.window)
        ui = app.mixed_editor
        self.assertIsNotNone(app.design, app.status.get_text())
        self.assertEqual(ui.selected, 3)
        self.assertEqual(app.motion_rpm, 500)
        self.assertTrue(app.canvas.show_support)
        self.assertIn('Signed', app.motion_speed.get_tooltip_text())
        for limit in app.motion_rate_limits:
            self.assertIn(f'{limit:+,g}', app.motion_speed.get_tooltip_text())
        ui.top_buttons[3].emit('clicked')
        app.canvas.finish_camera_transition()
        self.assertAlmostEqual(app.canvas.tilt, 0)
        self.assertEqual(app.design.values['width'], 10)
        self.assertEqual(app.design.values['bore'], 6)
        self.assertEqual(app.metric_cards.get_child_at_index(2).get_child().result_value.get_text(), '3')
        # GL realization can precede the sidebar's first allocation.
        wait_until(lambda: app.parameter_panel.get_width() > 0)
        self.assertEqual(app.parameter_panel.get_width(), 230)
        for key in ('input_torque', 'efficiency'):
            if key in app.inputs:
                self.assertEqual(app.input_pages[key], 'motion')
        self.assertEqual(ui.speeds[3].get_text(), '-15 rpm')
        self.assertNotIn('sun3', app.inputs)
        self.assertTrue(wait_until(lambda: app.inputs['angle3'].get_mapped()))
        token = app.document.token
        ui.buttons[1].emit('clicked')
        self.assertTrue(wait_until(lambda: app.inputs['sun1'].get_mapped()))
        self.assertFalse(app.inputs['angle3'].get_mapped())
        self.assertEqual(token, app.document.token)
        ui.buttons[3].emit('clicked')
        ui.directions[3, 90].emit('clicked')
        self.assertTrue(wait_until(lambda: not app.pending and app.design
                                   and app.design.values['angle3'] == 90))
        stage = app.design.analysis['kinematics']['stage_results'][2]
        self.assertAlmostEqual(stage['output_xy'][1], 54)
        app.inputs['angle3'].set_text('21.12345678901234567')
        ui.add.emit('clicked')
        self.assertEqual(app.mixed_editor.selected, 4)
        self.assertFalse(app.mixed_editor.add.get_sensitive())
        app.undo_project()
        self.assertEqual(len(app.mixed_editor.buttons), 3)
        self.assertEqual(gui_workflow.numeric_snapshot_text(app.inputs['angle3']), '21.12345678901234567')
        app.mixed_editor.choices['body3'].set_selected(1)
        app.mixed_editor.choices['kind3'].set_selected(0)
        self.assertEqual(app.option_values['body3'], 'standard')
        self.assertIn('sun3', app.inputs)
        self.assertNotIn('angle3', app.inputs)
        self.assertNotIn('angle3', app.read_values())
        self.assertNotIn('wheel3', app.read_values())
        self.assertNotIn('angle3', app.read_values().get('_decimal_inputs', {}))
        app.mixed_editor.choices['kind3'].set_selected(1)
        self.assertEqual(gui_workflow.numeric_snapshot_text(app.inputs['angle3']), '21.12345678901234567')
        self.assertEqual(app.option_values['body3'], 'hub')
        app.mixed_editor.choices['kind3'].set_selected(0)
        self.assertEqual(app.mixed_editor.choices['body3'].get_model().get_n_items(), 7)
        apply_selection(app, 'planetary', 'spur')
        self.assertTrue(app.find_combinations_button.get_sensitive())
        self.assertTrue(app.io_frame.get_visible())
        self.assertIsNone(app.mixed_editor)
        self.assertNotIn('kind3', app.read_values())
        self.assertEqual(app.read_values()['width'], 13)
        self.assertTrue(app.construction_selector.is_ancestor(app.pages['assembly']))
        app.undo_project()
        self.assertIsNotNone(app.mixed_editor)
        apply_selection(app, 'planetary', 'spur')
        self.assertEqual(app.read_values()['width'], 13)

    def test_angle_reload_and_stage_limits(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'mixed')
        app.inputs['angle3'].set_text('45.12345678901234567')
        saved = app.config()
        app.mixed_editor.remove.emit('clicked')
        values = app.read_values()
        for key in ('kind3', 'body3', 'link3', 'wheel3', 'angle3'):
            self.assertNotIn(key, values)
            self.assertNotIn(key, values.get('_decimal_inputs', {}))
        self.assertIn('angle3', app.project_snapshot()['values']['planetary'])
        app.mixed_editor.add.emit('clicked')
        self.assertEqual(gui_workflow.numeric_snapshot_text(app.inputs['angle3']), '45.12345678901234567')
        app.mixed_editor.remove.emit('clicked')
        app.mixed_editor.remove.emit('clicked')
        self.assertEqual(app.mixed_editor.selected, 1)
        self.assertFalse(app.mixed_editor.remove.get_sensitive())
        self.assertNotIn('angle3', app.inputs)
        app.load_config_data(saved, None)
        self.assertEqual(len(app.mixed_editor.buttons), 3)
        self.assertEqual(gui_workflow.numeric_snapshot_text(app.inputs['angle3']), '45.12345678901234567')
        self.assertFalse(app.document.dirty)

    def test_inactive_schema_recovery_and_new_document(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'spur')
        app.inputs['width'].set_text('13.12345678901234567')
        apply_selection(app, 'planetary', 'mixed')
        saved = app.config()
        self.assertFalse(any(key.startswith('_inactive_') for key in saved['parameters']))
        recovered = app.project_store.read_recovery(app.project_store.session, app.families)
        app.load_config_data(saved, None)
        apply_selection(app, 'planetary', 'spur')
        self.assertNotEqual(app.read_values()['width'], 13.12345678901234567)
        app.restore_project_snapshot(recovered.current)
        app.document = recovered
        apply_selection(app, 'planetary', 'spur')
        self.assertEqual(gui_workflow.numeric_snapshot_text(app.inputs['width']), '13.12345678901234567')

    def test_angle_transactions(self):
        app = self.launch()
        apply_selection(app, 'planetary', 'mixed')
        app.inputs['angle3'].set_text('30')
        before = app.document.index
        for value in (45, 80):
            app.mixed_editor.handle.commit(value)
        app.inputs['angle3'].set_text('120')
        self.assertEqual(app.document.index, before + 3)
        for value in (80, 45, 30):
            app.undo_project()
            self.assertEqual(app.read_values()['angle3'], value)

    def test_exploded_play_and_seek(self):
        app = self.launch()
        canvas = app.canvas
        canvas.set_motion_playing(False)
        app.set_explosion(.5)
        app.motion_play.emit('clicked')
        self.assertEqual(canvas.exploded, 0)
        canvas.set_motion_playing(False)
        apply_selection(app, 'planetary', 'mixed')
        app.set_explosion(.5)
        app.motion_play.emit('clicked')
        self.assertTrue(canvas.motion_playing)
        self.assertEqual(canvas.exploded, .5)
        app.set_explosion(.8)
        self.assertTrue(canvas.motion_playing)
        self.assertTrue(canvas.seek_motion_phase(.75))
        self.assertEqual(canvas.exploded, .8)
        self.assertIs(canvas.display_motion_plan, canvas.motion_plan)
        offsets = {}
        for part in canvas.scene.parts:
            stage = app.design.parts[part.source_index].port['stage']
            self.assertEqual(tuple(part.explosion[:2]), (0, 0))
            self.assertEqual(offsets.setdefault(stage, part.explosion[2]), part.explosion[2])
        self.assertEqual(len(set(offsets.values())), 3)

    def test_stage_card(self):
        from result_controls import items
        design = SimpleNamespace(family='planetary', values={'variant': 'mixed', 'stage_count': 3},
                                 analysis={'signed_ratio': -33.333, 'input': {'rpm': 3000},
                                           'output': {'rpm': -90}, 'center_distance_mm': 54}, metrics=[])
        self.assertEqual(items(design)[2][:2], ('Stages', '3'))
