# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Display-backed RPM controls, clock integration and document regression checks."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch
from math import pi
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, Gio, GLib
import app as module
import preview3d
from geometry import generate
from motion import build_plan, IDENTITY
from motion_controls import scale_rpm


def pump(seconds=.04):
    until = time.monotonic()+seconds
    context = GLib.MainContext.default()
    while time.monotonic() < until:
        while context.pending() and time.monotonic() < until:
            context.iteration(False)
        time.sleep(.002)


class MotionRateGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('GTK display required')
        cls.temp = TemporaryDirectory(prefix='ratiolab-motion-rate-tests-')
        cls.root = Path(cls.temp.name)
        cls.env = patch.dict(os.environ, dict(XDG_CONFIG_HOME=str(cls.root/'config'),
                                             XDG_DATA_HOME=str(cls.root/'data')))
        cls.env.start()
        cls.app = module.ReducerApp()
        cls.app.set_application_id(f'local.solidcraft.reducers.motionratetests.p{os.getpid()}')
        cls.app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        cls.app.register(None)
        cls.app.activate()
        pump(.2)
        assert cls.app.canvas.gl is not None and cls.app.canvas.failure is None

    @classmethod
    def tearDownClass(cls):
        for window in cls.app.get_windows():
            window.destroy()
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.app.canvas.reset_motion()
        self.load('planetary', input_rpm=60)

    def load(self, family, **values):
        self.app.load_config_data(dict(format='solidcraft-riduttori/1', family=family,
                                       parameters=generate(family, values).values))
        pump(.03)

    def commit(self, value):
        self.app.motion_speed_text.set_text(str(value))
        self.app.motion_speed_text.emit('activate')

    def assert_nominal_angle(self, oracle, angle):
        c = self.app.canvas
        for i in range(len(c.design.parts)):
            for x, y in zip(c.motion_plan.matrix(i, c.motion_phase), oracle.matrix(i, angle)):
                self.assertAlmostEqual(x, y, places=8)

    def test_direction_and_slider_are_independent(self):
        a = self.app
        scale = a.motion_speed
        limits = scale.get_adjustment()
        self.assertEqual((limits.get_lower(), limits.get_upper()), (0, 1000))
        scale.set_value(500)
        self.assertEqual(a.motion_rpm, 500)
        a.motion_direction.emit('clicked')
        self.assertEqual(a.design.values['input_rpm'], -500)
        self.assertEqual(scale.get_value(), 500)
        self.assertTrue(a.motion_direction.get_active())
        a.motion_plus.emit('clicked')
        self.assertEqual(a.motion_rpm, -501)
        a.motion_minus.emit('clicked')
        self.assertEqual(a.motion_rpm, -500)
        a.begin_motion_rate_drag()
        scale.set_value(1000)
        self.assertEqual(a.motion_rate_preview.get_text(), '-1000')
        self.assertEqual(a.motion_rpm, -500)
        a.end_motion_rate_drag()
        self.assertEqual(a.motion_rpm, -1000)
        scale.set_value(0)
        self.assertEqual(a.motion_rpm, 0)
        token = a.document.token
        a.motion_direction.emit('clicked')
        self.assertEqual(a.document.token, token)
        self.assertFalse(a.motion_direction.get_active())
        scale.set_value(300)
        self.assertEqual(a.motion_rpm, 300)

    def test_direction_preserves_precise_rate_above_slider_limit(self):
        a = self.app
        self.commit('2350,1234567890123456789')
        self.assertEqual(a.motion_speed.get_value(), 1000)
        a.motion_direction.emit('clicked')
        self.assertEqual(a.config()['parameters']['_decimal_inputs']['input_rpm'], '-2350.1234567890123456789')
        self.assertTrue(a.motion_direction.get_active())
        a.undo_project()
        self.assertGreater(a.motion_rpm, 2350)
        self.assertFalse(a.motion_direction.get_active())
        a.redo_project()
        self.assertTrue(a.motion_direction.get_active())
        self.assertEqual(a.motion_speed.get_value(), 1000)
        self.commit('100000')
        a.motion_direction.emit('clicked')
        self.assertEqual(a.motion_rpm, -100000)
        self.commit('100001')
        self.assertTrue(a.motion_input_invalid)
        a.motion_direction.emit('clicked')
        self.assertEqual(a.motion_speed_text.get_text(), '100001')
        self.assertEqual(a.motion_rpm, -100000)
        self.assertTrue(a.motion_direction.get_active())

    def test_direction_at_rest_and_signed_speed_survive_tab_switch(self):
        a = self.app
        self.commit(0)
        first = a.document.identity
        a.motion_direction.emit('clicked')
        self.assertTrue(a.motion_direction.get_active())
        a.new_tab()
        second = a.document.identity
        self.assertFalse(a.motion_direction.get_active())
        self.assertTrue(a.activate_tab(first))
        self.assertTrue(a.motion_direction.get_active())
        a.motion_speed.set_value(520)
        self.assertEqual(a.motion_rpm, -520)
        self.assertTrue(a.activate_tab(second))
        self.assertTrue(a.activate_tab(first))
        self.assertTrue(a.motion_direction.get_active())
        self.assertEqual(a.motion_speed.get_value(), 520)
        a.close_tab(second)

    def test_reverse_running_input_keeps_pose_and_scene(self):
        a, c = self.app, self.app.canvas
        scene, oracle = c.scene, build_plan(a.design)
        with patch('preview3d.GLib.get_monotonic_time', return_value=1000000) as clock:
            c.set_motion_playing(True)
            clock.return_value = 1250000
            a.motion_direction.emit('clicked')
            self.assert_nominal_angle(oracle, pi/2)
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 1500000))
            self.assert_nominal_angle(oracle, 0)
            self.assertTrue(c.motion_playing)
            self.assertIs(c.scene, scene)
            c.set_motion_playing(False)

    def test_controlled_clock_old_and_new_rates_zero_and_stale_frame(self):
        a, c = self.app, self.app.canvas
        oracle = build_plan(a.design)
        mesh = c.scene
        with patch('preview3d.GLib.get_monotonic_time', return_value=1000000) as clock:
            c.set_motion_playing(True)
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 1250000))
            self.assert_nominal_angle(oracle, pi/2)
            clock.return_value = 1500000
            self.commit(120)
            self.assert_nominal_angle(oracle, pi)
            # An already queued older frame cannot rewind the event clock.
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 1400000))
            self.assert_nominal_angle(oracle, pi)
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 2000000))
            self.assert_nominal_angle(oracle, 3*pi)
            clock.return_value = 2250000
            self.commit(0)
            self.assert_nominal_angle(oracle, 4*pi)
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 3000000))
            self.assert_nominal_angle(oracle, 4*pi)
            clock.return_value = 3500000
            self.commit(90)
            c.on_motion_tick(c, SimpleNamespace(get_frame_time=lambda: 4000000))
            self.assert_nominal_angle(oracle, 5.5*pi)
            self.assertTrue(c.motion_playing)
            self.assertIs(c.scene, mesh)
        c.set_motion_playing(False)
        phase = c.motion_phase
        self.commit(18)
        self.assertFalse(c.motion_playing)
        self.assertEqual(c.motion_phase, phase)

    def test_slider_burst_reuses_mesh_buffers_and_bounds_recovery(self):
        a, c = self.app, self.app.canvas
        mesh = c.scene
        states = len(a.document.states)
        revision = a.document.revision
        c.set_motion_playing(True)
        pump(.05)
        with patch('app.generate', wraps=module.generate) as generation, \
             patch('preview3d.build_scene', wraps=preview3d.build_scene) as scene, \
             patch.object(c.gl, 'BufferData', wraps=c.gl.BufferData) as upload, \
             patch.object(a.project_store, 'checkpoint', wraps=a.project_store.checkpoint) as saves:
            a.begin_motion_rate_drag()
            for value in range(61, 91):
                a.motion_speed.set_value(scale_rpm(value))
                self.assertEqual(a.design.values['input_rpm'],60)
                self.assertEqual(a.document.revision,revision)
                self.assertEqual(a.motion_rate_preview.get_text(),str(value))
            a.end_motion_rate_drag()
            pump(.3)
            self.assertEqual((generation.call_count, scene.call_count, upload.call_count), (0, 0, 0))
            self.assertLessEqual(saves.call_count, 2)
        self.assertIs(c.scene, mesh)
        self.assertTrue(c.motion_playing)
        self.assertEqual(a.document.revision-revision, 1)
        self.assertEqual(len(a.document.states), states+1)
        self.assertEqual(a.design.values['input_rpm'], 90)
        c.set_motion_playing(False)
        a.undo_project()
        self.assertEqual(a.motion_rpm, 60)
        a.redo_project()
        self.assertEqual(a.motion_rpm, 90)

    def test_slider_retains_continuous_position_and_static_results(self):
        a = self.app
        cards = []
        child = a.metric_cards.get_first_child()
        while child:
            cards.append(child)
            child = child.get_next_sibling()
        summary = a.bom_summary.get_text()
        with patch('app.bom.build', side_effect=AssertionError('rate edit rebuilt BOM')):
            a.begin_motion_rate_drag()
            a.motion_speed.set_value(scale_rpm(12.3))
            self.assertEqual(a.design.values['input_rpm'], 60)
            self.assertEqual(a.motion_rate_preview.get_text(),'12')
            self.assertEqual(a.motion_rate_display.get_visible_child_name(),'preview')
            self.assertEqual(a.project_snapshot()['values']['planetary']['input_rpm'],60)
            self.assertAlmostEqual(a.motion_speed.get_value(), scale_rpm(12.3))
            revision = a.document.revision
            a.motion_speed.set_value(scale_rpm(12.4))
            self.assertEqual(a.document.revision, revision)
            self.assertAlmostEqual(a.motion_speed.get_value(), scale_rpm(12.4))
            a.end_motion_rate_drag()
            self.assertEqual(a.design.values['input_rpm'],12)
            self.assertEqual(a.motion_rate_display.get_visible_child_name(),'value')
        self.assertEqual(a.bom_summary.get_text(), summary)
        child = a.metric_cards.get_first_child()
        for previous in cards:
            self.assertIs(child, previous)
            child = child.get_next_sibling()
        self.assertIsNone(child)
        self.commit('12.3456789')
        self.assertEqual(a.design.values['input_rpm'], 12.3456789)
        self.assertAlmostEqual(a.motion_speed.get_value(), scale_rpm(12.3456789))
        self.commit(12)
        self.commit('invalid')
        self.assertTrue(a.motion_input_invalid)
        a.motion_speed.set_value(scale_rpm(12.3))
        self.assertFalse(a.motion_input_invalid)
        self.assertEqual(a.design.values['input_rpm'], 12)
        self.assertEqual(a.motion_speed_text.get_text(), '12')

    def test_drag_group_survives_slow_changes_and_ends_before_next_edit(self):
        a = self.app
        count = len(a.document.states)
        a.begin_motion_rate_drag()
        for value in (75, 60, 120):
            a.motion_speed.set_value(scale_rpm(value))
            pump(.75)
        a.end_motion_rate_drag()
        self.assertEqual(len(a.document.states), count+1)
        a.motion_speed.set_value(scale_rpm(150))
        self.assertEqual(len(a.document.states), count+2)
        a.undo_project()
        self.assertEqual(a.motion_rpm, 120)
        a.undo_project()
        self.assertEqual(a.motion_rpm, 60)

    def test_slider_focus_leave_confirms_the_drag_history_group(self):
        a = self.app
        count = len(a.document.states)
        a.begin_motion_rate_drag()
        a.motion_speed.set_value(scale_rpm(80))
        a.motion_rate_slider_focus.emit('leave');pump(.04)
        a.motion_speed.set_value(scale_rpm(90))
        self.assertEqual(len(a.document.states), count+2)
        a.undo_project()
        self.assertEqual(a.motion_rpm, 80)
        a.undo_project()
        self.assertEqual(a.motion_rpm, 60)

    def test_cancelled_drag_or_model_replacement_never_applies_preview(self):
        a=self.app;revision=a.document.revision
        with patch.object(a,'apply_motion_rate',wraps=a.apply_motion_rate) as apply:
            a.begin_motion_rate_drag()
            a.motion_speed.set_value(scale_rpm(120))
            self.assertEqual(a.motion_rate_preview.get_text(),'120')
            a.cancel_motion_rate_drag()
            self.assertEqual(apply.call_count,0)
        self.assertEqual(a.motion_rpm,60)
        self.assertEqual(a.document.revision,revision)
        self.assertAlmostEqual(a.motion_speed.get_value(),scale_rpm(60))
        a.begin_motion_rate_drag();a.motion_speed.set_value(scale_rpm(200))
        self.load('wolfrom',input_rpm=-30)
        a.end_motion_rate_drag()
        self.assertEqual(a.design.values['input_rpm'],-30)
        self.assertEqual(a.motion_rate_display.get_visible_child_name(),'value')

    def test_save_interrupts_drag_and_preserves_saved_undo_position(self):
        a = self.app
        a.begin_motion_rate_drag()
        a.motion_speed.set_value(scale_rpm(75))
        a.save_project(path=self.root/'rpm-drag-save.json')
        self.assertFalse(a.document.dirty)
        a.motion_speed.set_value(scale_rpm(90))
        a.undo_project()
        self.assertEqual(a.motion_rpm, 75)
        self.assertFalse(a.document.dirty)

    def test_numeric_draft_keeps_committed_rate_through_refresh_and_invalid_commit(self):
        a, c = self.app, self.app.canvas
        c.set_motion_playing(True)
        for draft, valid in (('-', False), ('2.', True), ('1e-', False),
                             ('invalid', False), ('00123,45000', True)):
            a.motion_speed_text.set_text(draft)
            # Invalid drafts block export, but playback uses the committed RPM.
            self.assertIs(a.refresh(), valid)
            self.assertEqual(a.export_menu.get_sensitive(), valid)
            self.assertEqual(a.send_btn.get_sensitive(), valid)
            self.assertEqual(a.fusion_send_btn.get_sensitive(), valid)
            self.assertEqual(a.design.values['input_rpm'], 60)
            self.assertEqual(a.motion_rpm, 60)
            self.assertEqual(a.motion_speed_text.get_text(), draft)
            self.assertTrue(c.motion_playing)
        self.commit('invalid')
        self.assertTrue(a.motion_input_invalid)
        self.assertTrue(c.motion_playing)
        self.assertEqual(a.motion_rpm, 60)
        self.commit('00123,45000')
        self.assertEqual(a.motion_rpm, 123.45)
        self.assertEqual(a.motion_speed_text.get_text(), '123.45')
        self.assertTrue(c.motion_playing)

    def test_save_confirms_valid_focused_draft_and_blocks_invalid_draft(self):
        a, c = self.app, self.app.canvas
        path = self.root/'rpm-focused-save.json'
        path.unlink(missing_ok=True)
        c.set_motion_playing(True)
        a.motion_speed_text.grab_focus()
        a.motion_speed_text.set_text('incomplete')
        a.save_project(path=path)
        self.assertFalse(path.exists())
        self.assertTrue(a.document.dirty)
        self.assertTrue(c.motion_playing)
        self.assertEqual(a.motion_rpm, 60)
        a.motion_speed_text.set_text('00123,45000')
        a.save_project(path=path)
        self.assertEqual(json.loads(path.read_text())['parameters']['input_rpm'], 123.45)
        self.assertFalse(a.document.dirty)
        self.assertTrue(c.motion_playing)

    def test_complete_draft_history_rebuild_and_recovery_keep_committed_speed(self):
        a = self.app
        a.motion_speed_text.set_text('00123,45678912345000')
        for snapshot in (a.project_snapshot(), a.document.current):
            self.assertEqual(snapshot['values']['planetary']['input_rpm'], 60)
            self.assertEqual(snapshot['raw']['planetary']['input_rpm'], '00123,45678912345000')
        a.make_fields()
        self.assertEqual(a.motion_rpm, 60)
        self.assertEqual(a.design.values['input_rpm'], 60)
        self.assertEqual(a.motion_speed_text.get_text(), '00123,45678912345000')
        a.undo_project()
        self.assertEqual(a.motion_rpm, 60)
        a.redo_project()
        self.assertEqual(a.motion_rpm, 60)
        self.assertEqual(a.motion_speed_text.get_text(), '00123,45678912345000')
        recovered = a.project_store.read_recovery(a.project_store.session, a.families)
        a.restore_project_snapshot(recovered.current)
        self.assertEqual(a.motion_rpm, 60)
        self.assertEqual(a.design.values['input_rpm'], 60)
        self.assertEqual(a.motion_speed_text.get_text(), '00123,45678912345000')
        a.motion_speed_text.emit('activate')
        self.assertEqual(a.motion_rpm, 123.45678912345)
        self.assertEqual(a.design.values['input_rpm'], 123.45678912345)

    def test_inspection_uses_nominal_plan_and_reset_clears_live_offsets(self):
        a, c = self.app, self.app.canvas
        for family in ('planetary', 'cycloidal', 'harmonic', 'differential'):
            with self.subTest(family=family):
                self.load(family, input_rpm=60)
                c.motion_enabled = True
                c.motion_phase = .8
                self.commit(0)
                live = c.motion_plan
                c.show_inspection(.37, (0, 1))
                nominal = build_plan(a.design)
                for i in range(len(a.design.parts)):
                    self.assertEqual(c.motion_plan.matrix(i, .37), nominal.matrix(i, .37))
                    self.assertEqual(c.motion_plan.deformation(i, .37), nominal.deformation(i, .37))
                c.clear_inspection()
                self.assertIs(c.motion_plan, live)
                c.reset_motion()
                self.assertFalse(c.motion_playing)
                self.assertFalse(c.motion_enabled)
                self.assertEqual(c.motion_phase, 0)
                for i in range(len(a.design.parts)):
                    self.assertEqual(c.motion_plan.matrix(i, 0), IDENTITY)


if __name__ == '__main__':
    unittest.main()
