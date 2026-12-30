# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Retiring one native workspace must release its display and event resources."""
import unittest
from unittest.mock import patch
from gi.repository import Gtk
import test_workspace_theme_preferences as fixtures
from test_workspace_theme_preferences import wait_until


class WorkspaceLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def test_close_multistage_tab_releases_hidden_manager(self):
        from test_stage_ui import project
        a = self.launch()
        first, main = a.document, a.canvas
        a.new_tab()
        a.load_config_data(project('parallel', 'planetary'))
        a.stage_ui.present()
        manager, auxiliary = a.stage_ui.manager, a.stage_ui.workbench.canvas
        self.assertTrue(wait_until(lambda: auxiliary.render_serial))
        manager.close()
        a.close_tab(a.document.identity)
        self.assertNotIn(manager, a.get_windows())
        self.assertIsNone(auxiliary.gl)
        self.assertIs(a.document, first)
        self.assertIs(a.canvas, main)
        self.assertIsNotNone(main.gl)
        a.win.close()
        self.assertFalse(a.get_windows())

    def test_clean_close_finishes_without_an_unhandled_gtk_callback_error(self):
        app = self.launch()
        # PyGObject forwards callback errors to the hook instead of the caller.
        with patch('sys.excepthook') as error:
            app.win.close()
        error.assert_not_called()
        self.assertFalse(app.project_alive)
        self.assertFalse(app.win.get_visible())

    def test_late_activation_does_not_show_a_retired_workspace(self):
        app = self.launch()
        app.win.destroy()
        self.assertTrue(app.geometry_worker.closed)
        app.activate()
        self.assertFalse(app.win.get_visible())

    def test_destroy_releases_style_worker_and_ticks_without_stopping_other_workspace(self):
        first = self.launch()
        first.canvas.set_motion_playing(True)
        self.assertTrue(wait_until(lambda: first.canvas.motion_phase > 0))
        second = self.launch()
        second.canvas.set_motion_playing(True)
        self.assertTrue(wait_until(lambda: second.canvas.motion_phase > 0))
        original = Gtk.StyleContext.remove_provider_for_display
        with patch.object(Gtk.StyleContext, 'remove_provider_for_display', wraps=original) as remove:
            first.win.destroy()
            self.assertEqual(first.canvas.motion_tick, 0)
            self.assertIsNone(first.canvas.gl)
            self.assertTrue(first.geometry_worker.closed)
            self.assertIsNone(first.language.timer)
            providers = [call.args[1] for call in remove.call_args_list]
            self.assertIn(first.workspace_style, providers)
            self.assertNotIn(second.workspace_style, providers)
            phase = second.canvas.motion_phase
            self.assertTrue(wait_until(lambda: second.canvas.motion_phase > phase))
            second.win.destroy()
            providers = [call.args[1] for call in remove.call_args_list]
            self.assertIn(second.workspace_style, providers)
