# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Project names and paths are data, even when they look like UI messages."""
from pathlib import Path
import unittest
from unittest.mock import patch

import test_workspace_theme_preferences as fixtures
from gi.repository import Gtk, Pango
from project_document import Document, atomic_json
from ui_language import catalog


class ProjectLabelTests(unittest.TestCase):
    setUpClass = fixtures.WorkspaceThemePreferencesTests.setUpClass
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def setUp(self):
        fixtures.WorkspaceThemePreferencesTests.setUp(self)
        home = patch.object(Path, 'home', return_value=self.root)
        home.start()
        self.addCleanup(home.stop)
        self.app = self.launch()

    def languages(self):
        for code in ('en', 'it', 'zh-CN', 'en'):
            self.app.language.change(code)
            yield code, catalog()['translations'][code]

    def test_recent_localizes_only_missing_status_at_creation_and_in_place(self):
        app = self.app
        folder = self.root / 'Save · Wheel · {arg0}'
        present = folder / 'Gear · Pinion · Missing'
        missing = folder / 'Wheel · {arg0} · Missing'
        atomic_json(present, app.config())
        app.project_store.remember(present)
        app.project_store.remember(missing)
        recent = app.project_store.folder / 'recent-projects.json'
        before = recent.read_bytes(), present.read_bytes(), app.tabs.stamp()

        def show():
            windows = set(app.get_windows())
            app.show_recent()
            popup, = set(app.get_windows()) - windows
            rows = popup.get_child().get_child().get_child()
            return popup, rows.get_first_child(), rows.get_last_child()

        popup, first, last = show()
        for code, messages in self.languages():
            for button, path, status in ((first, missing, messages[' · Missing']), (last, present, '')):
                with self.subTest(language=code, file=path.name):
                    self.assertIs(button.get_root(), popup)
                    self.assertEqual(button.get_accessible_role(), Gtk.AccessibleRole.BUTTON)
                    self.assertEqual(button.get_tooltip_text(), str(path))
                    name = button.get_child().get_first_child()
                    location = button.get_child().get_last_child()
                    self.assertEqual(location.get_text(), str(path))
                    self.assertEqual(location.get_ellipsize(), Pango.EllipsizeMode.MIDDLE)
                    self.assertEqual(name.get_ellipsize(), Pango.EllipsizeMode.MIDDLE)
                    self.assertEqual(name.get_text(), path.name + status)
        self.assertEqual((recent.read_bytes(), present.read_bytes(), app.tabs.stamp()), before)
        first.emit('clicked')
        self.assertIn(missing.name, app.status.get_text())
        self.assertEqual(app.tabs.stamp(), before[2])
        self.assertFalse(missing.exists())
        app.language.change('it')
        popup, first, last = show()
        with self.subTest(language='it', phase='before first refresh'):
            self.assertEqual(first.get_child().get_first_child().get_text(),
                             missing.name + catalog()['translations']['it'][' · Missing'])
        last.emit('clicked')
        self.assertEqual(app.document.path, present)
        self.assertEqual(present.read_bytes(), before[1])

    def test_recovery_keeps_entire_path_and_translates_only_default_and_explanation(self):
        app = self.app
        record = app.project_store.folder / 'recovery' / 'draft.json'
        before = app.tabs.stamp(), app.project_snapshot()
        for path in (self.root / 'Gear · Wheel · {arg0}.json', self.root / 'Save\nWheel', None):
            draft = Document(app.project_snapshot(), path)
            changed = draft.current
            changed['raw'][app.family]['width'] = 'unfinished'
            draft.record(changed)
            atomic_json(record, draft.recovery())
            saved = record.read_bytes()
            app.offer_recovery()
            dialog = app.project_dialog
            details = dialog.get_content_area().get_first_child()
            keep = dialog.get_default_widget()
            for code, messages in self.languages():
                with self.subTest(language=code, path=path):
                    self.assertIs(app.project_dialog, dialog)
                    self.assertIs(dialog.get_default_widget(), keep)
                    self.assertEqual(keep.get_child().get_text(), messages['Keep for later'])
                    self.assertEqual(details.get_first_child().get_text(),
                                     str(path) if path else messages['Untitled project'])
                    self.assertEqual(details.get_last_child().get_text(),
                                     messages['\nIncomplete numeric edits are included.'].lstrip('\n'))
            keep.emit('clicked')
            self.assertIsNone(app.project_dialog)
            self.assertEqual(record.read_bytes(), saved)
            self.assertEqual((app.tabs.stamp(), app.project_snapshot()), before)

    def test_unreadable_recovery_preserves_record_name_and_system_error_path(self):
        app = self.app
        record = app.project_store.folder / 'recovery' / 'Gear · Wheel · {arg0}.json'
        atomic_json(record, {})
        for kind in ('format', 'filesystem'):
            if kind == 'filesystem':
                record.unlink()
                record.mkdir()
                with self.assertRaises(OSError) as caught:
                    record.read_text(encoding='utf-8')
            app.offer_recovery()
            dialog = app.project_dialog
            details = dialog.get_content_area().get_first_child()
            for code, messages in self.languages():
                with self.subTest(language=code, kind=kind, field='name'):
                    self.assertEqual(details.get_first_child().get_text(), record.name)
                with self.subTest(language=code, kind=kind, field='error'):
                    expected = messages['Unknown recovery format'] if kind == 'format' else str(caught.exception)
                    self.assertEqual(details.get_last_child().get_text(), expected)
            dialog.get_titlebar().get_child().get_last_child().emit('clicked')
            self.assertIsNone(app.project_dialog)
            self.assertTrue(record.exists())
