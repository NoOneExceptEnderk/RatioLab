# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import cairo
import test_workspace_theme_preferences as fixtures
from gi.repository import Gio, Gtk
from geometry import defaults, generate, FAMILIES
from project_archive import read_preview, read_project, write_project
from project_thumbnail import render_preview


class ThumbnailTests(unittest.TestCase):
    def test_preview_matches_saved_design(self):
        images = set()
        for family in FAMILIES:
            with self.subTest(family=family):
                design = generate(family, defaults(family))
                data = render_preview(design)
                surface = cairo.ImageSurface.create_from_png(BytesIO(data))
                self.assertEqual((surface.get_width(), surface.get_height()), (480, 320))
                self.assertGreater(len(set(bytes(surface.get_data()))), 20)
                images.add(data)
        self.assertEqual(len(images), len(FAMILIES))
        with TemporaryDirectory() as folder:
            path = Path(folder)/'preview.rtlb'
            from geometry_quality import project
            write_project(path, project(design), data)
            with ZipFile(path) as z:
                self.assertEqual(set(z.namelist()), {'manifest.json','project.json','preview.png'})
            self.assertEqual(read_preview(path), data)


class ArchiveGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def choose(self, app, path):
        with patch.object(Gtk.FileChooserNative, 'show', lambda widget: None):
            app.save_as_dialog()
        chooser = app.project_dialog
        self.assertTrue(chooser.get_current_name().endswith('.rtlb'))
        with patch.object(chooser, 'get_file', return_value=Gio.File.new_for_path(str(path))):
            chooser.emit('response', Gtk.ResponseType.ACCEPT)

    def test_save_formats_and_alias(self):
        a = self.launch()
        path = self.root/'drive.rtlb'
        path.write_bytes(b'old')
        a.inputs['width'].set_text('21')
        self.choose(a, self.root/'drive')
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.document.dirty)
        self.assertEqual(path.read_bytes(), b'old')
        self.choose(a, self.root/'drive')
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(a.document.path, path)
        self.assertEqual(read_project(path)['parameters']['width'], 21)
        before = path.read_bytes()
        alias = self.root/'alias.RTLB'
        alias.symlink_to(path)
        a.new_tab()
        a.inputs['width'].set_text('23')
        self.assertFalse(a.save_project(path=alias))
        self.assertTrue(a.document.dirty)
        self.assertEqual(path.read_bytes(), before)
        legacy = self.root/'legacy.json'
        self.assertTrue(a.save_project(path=legacy))
        a.inputs['width'].set_text('24')
        self.assertTrue(a.save_project())
        self.assertEqual(json.loads(legacy.read_text())['parameters']['width'], 24)
        other = self.root/'other.RTLB'
        self.choose(a, other)
        self.assertIsNotNone(read_preview(other))
        self.assertEqual(read_project(other), read_project(legacy))

    def test_home_archive(self):
        from test_stage_ui import project
        a = self.launch()
        a.load_config_data(project('parallel', 'planetary', 'bevel', 'parallel'))
        path = self.root/'Drive Ω.rtlb'
        camera = a.canvas.camera_state()
        expected = a.config()
        self.assertTrue(a.save_project(path=path))
        self.assertEqual(a.canvas.camera_state(), camera)
        a.new_tab()
        a.close_tab(a.tabs.owner(path).document.identity)
        broken = self.root/'broken.rtlb'
        invalid = project('parallel', 'planetary')
        invalid['stages'][1]['family'] = 'unknown'
        write_project(broken, invalid, None)
        a.remember_project(broken)
        a.home_button.emit('clicked')
        icon = a.home.recent[path].get_child().get_first_child()
        self.assertIsInstance(icon, Gtk.Image)
        self.assertEqual(icon.get_paintable().get_intrinsic_width(), 480)
        self.assertNotIsInstance(a.home.recent[broken].get_child().get_first_child(), Gtk.Image)
        a.home.recent[path].emit('clicked')
        self.assertEqual(a.config(), expected)
        edited = a.document
        a.inputs['width'].set_text('-')
        a.request_open(broken)
        self.assertIs(a.document, edited)
        a.new_tab()
        a.request_open(path)
        self.assertIs(a.document, edited)
        self.assertEqual(a.inputs['width'].get_text(), '-')

    def test_mixed_and_precise_parameters_reopen_from_disk(self):
        from precise_numbers import SOURCE_KEY
        a = self.launch()
        for family, variant in [('parallel', None), ('planetary', 'mixed')]:
            with self.subTest(family=family):
                a.load_config_data(dict(format='solidcraft-riduttori/1', family=family,
                    parameters=defaults(family, variant), quality={'preview_mm': .005},
                    component_sheets={'format':'ratiolab-component-sheets/1',
                                      'company':{'customer':'A & Ω'}, 'components':{}}))
                if not variant:
                    a.inputs['module'].set_text('2.00000000000000000001')
                path = self.root/(family+'.rtlb')
                self.assertTrue(a.save_project(path=path))
                expected = a.config()
                if not variant:
                    self.assertEqual(expected['parameters'][SOURCE_KEY]['module'], '2.00000000000000000001')
                self.assertEqual(expected['component_sheets']['company']['customer'], 'A & Ω')
                self.assertEqual(expected['quality']['preview_mm'], .005)
                previous = a.document
                a.new_tab()
                a.close_tab(previous.identity)
                a.request_open(path)
                self.assertIsNot(a.document, previous)
                self.assertEqual(a.config(), expected)

    def test_external_open(self):
        a = self.launch()
        first = self.root/'First Ω.rtlb'
        second = self.root/'Second.rtlb'
        for path in (first, second):
            write_project(path, a.config(), None)
        draft = a.document
        a.inputs['width'].set_text('-')
        a.close_tab(draft.identity)
        files = [Gio.File.new_for_path(str(p)) for p in (first, self.root/'missing.rtlb', second)]
        a.do_open(files, len(files), '')
        self.assertIs(a.document, draft)
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(fixtures.wait_until(lambda: a.document.path == second))
        self.assertEqual(len(a.tabs.by_id), 3)
        self.assertTrue(draft.dirty)
        alias = self.root/'alias.rtlb'
        alias.symlink_to(first)
        a.do_open([Gio.File.new_for_path(str(alias))], 1, '')
        self.assertIs(a.document, a.tabs.owner(first).document)
        self.assertEqual(len(a.tabs.by_id), 3)

    def test_external_open_waits_for_recovery(self):
        from test_project_tabs_gui import ProjectFilesTests
        a = self.launch()
        original = a.document
        ProjectFilesTests.record(self, a, 'draft.json', '-')
        path = self.root/'new.rtlb'
        write_project(path, a.config(), None)
        if not a.recovery_idle:
            a.offer_recovery()
        a.do_open([Gio.File.new_for_path(str(path))], 1, '')
        self.assertIs(a.document, original)
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertTrue(fixtures.wait_until(lambda: a.document.path == path))
        self.assertEqual(len(a.tabs.by_id), 3)
        self.assertTrue(any(tab.document.dirty for tab in a.tabs.by_id.values()))
