# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Desktop project file transactions on the shared editor."""
import json
from threading import Event
import unittest
from unittest.mock import patch

import test_workspace_theme_preferences as fixtures
from gi.repository import Gio, Gtk
from model_catalog_ui import apply_selection
from project_document import Document, atomic_json
from test_stage_ui import project
from test_workspace_theme_preferences import pump, wait_until


class ProjectFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def record(self, app, name, text, path=None):
        draft = Document(app.project_snapshot(), path)
        changed = draft.current
        changed['raw'][app.family]['width'] = text
        draft.record(changed)
        record = app.project_store.folder / 'recovery' / name
        atomic_json(record, draft.recovery())
        return record

    def test_file_actions_use_visible_tab(self):
        a = self.launch()
        first = a.document
        a.inputs['width'].set_text('-')
        a.activate_action('new', None)
        self.assertIsNone(a.project_dialog)
        self.assertEqual(len(a.tabs.by_id), 2)
        second = a.document
        second.path = self.root / 'drive.json'
        a.inputs['width'].set_text('18.25')
        a.activate_action('save', None)
        self.assertEqual(json.loads(second.path.read_text())['parameters']['width'], 18.25)
        a.inputs['width'].set_text('20')
        a.activate_action('undo', None)
        self.assertFalse(second.dirty)
        a.home_button.emit('clicked')
        self.assertTrue(wait_until(lambda: a.home.page.get_mapped() and not a.home.tick))
        buttons = a.home.projects
        self.assertEqual(list(buttons), [second.identity, first.identity])
        self.assertGreater(buttons[second.identity].get_height(), buttons[first.identity].get_height())
        self.assertTrue(buttons[first.identity].get_focusable())
        self.assertTrue(Gtk.test_accessible_has_property(buttons[first.identity], Gtk.AccessibleProperty.LABEL))
        for button in buttons.values():
            self.assertEqual(button.get_child().get_last_child().get_layout().get_line_count(), 1)
        a.busy = True
        buttons[first.identity].emit('clicked')
        a.home.close_buttons[first.identity].emit('clicked')
        self.assertIs(a.document, second)
        self.assertTrue(a.home.page.get_visible())
        self.assertIsNone(a.project_dialog)
        a.busy = False
        buttons[first.identity].emit('clicked')
        self.assertTrue(wait_until(lambda: not a.home.page.get_visible()))
        self.assertIs(a.document, first)
        self.assertTrue(first.dirty)
        self.assertEqual(a.inputs['width'].get_text(), '-')
        a.activate_action('close', None)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, second)
        self.assertTrue(a.win.get_visible())
        self.assertEqual(a.inputs['width'].get_text(), '18.25')

    def test_home_identifies_same_names_and_closes_only_the_requested_project(self):
        a = self.launch()
        paths = [self.root / folder / 'Drive.json' for folder in ('A', 'B')]
        for path in paths:
            atomic_json(path, project('parallel', 'planetary', 'bevel'))
            a.open_project_path(path)
        self.assertEqual(len(a.tabs.by_id), 3)
        a.stage_ui.select(2)
        a.inputs['width'].set_text('-')
        edited = a.document
        a.new_project()
        original = a.document
        a.home_button.emit('clicked')
        self.assertEqual(len(a.home.projects), 4)
        for path in paths:
            button = a.home.projects[a.tabs.owner(path).document.identity]
            self.assertIn(str(path), button.get_tooltip_text())
            self.assertNotIn(path, a.home.recent)
        self.assertIn('Stage 3 of 3', a.home.projects[edited.identity].get_tooltip_text())
        a.language.change('it')
        self.assertIn('Senza titolo 2', a.home.projects[original.identity].get_tooltip_text())
        self.assertIn('Senza titolo 1', list(a.home.projects.values())[1].get_tooltip_text())
        a.home.close_buttons[edited.identity].emit('clicked')
        self.assertIs(a.document, edited)
        self.assertIn(str(paths[1]), a.project_dialog.get_title())
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, original)
        self.assertIsNone(a.tabs.owner(paths[1]))
        self.assertIsNotNone(a.tabs.owner(paths[0]))
        a.home_button.emit('clicked')
        self.assertIn(paths[1], a.home.recent)

    def test_close_command_leaves_other_clean_projects_open(self):
        a = self.launch()
        first = a.document
        a.new_tab()
        a.activate_action('close', None)
        self.assertTrue(a.project_alive)
        self.assertEqual(list(a.tabs.by_id), [first.identity])
        self.assertIs(a.document, first)

    def test_untitled_identity_survives_closing_an_earlier_project(self):
        a = self.launch()
        first = a.document
        a.new_project()
        second = a.document
        a.inputs['width'].set_text('-')
        a.close_tab(first.identity)
        a.home_button.emit('clicked')
        self.assertIn('Untitled 2', a.home.projects[second.identity].get_tooltip_text())
        a.language.change('it')
        self.assertEqual(a.project_title.get_text(), 'Senza titolo 2')
        self.assertIn('Modifiche non salvate', a.document_label.get_text())
        a.home.close_buttons[second.identity].emit('clicked')
        self.assertIn('Senza titolo 2', a.project_dialog.get_title())
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertIs(a.document, second)

    def test_speed_edits_keep_the_localized_tab_number_and_filename(self):
        a = self.launch()
        a.new_tab()
        session = a.project_store.session

        def caption():
            return a.win.get_title(), a.project_title.get_text()

        def next_frame():
            clock = a.win.get_frame_clock()
            frames = []
            handler = clock.connect('after-paint', lambda *_: frames.append(caption()))
            try:
                a.win.queue_draw()
                self.assertTrue(wait_until(lambda: frames))
                return frames[0]
            finally:
                clock.disconnect(handler)

        def step(name):
            rpm = a.motion_rpm
            previous = session.read_bytes() if session.exists() else None
            a.motion_plus.emit('clicked')
            immediate = caption()
            self.assertEqual(a.motion_rpm, rpm + 1)
            self.assertTrue(a.document.dirty)
            self.assertTrue(a.motion_document_pending)
            self.assertEqual(session.read_bytes() if session.exists() else None, previous)
            painted = next_frame()
            self.assertTrue(wait_until(lambda: not a.motion_document_pending))
            recovery = json.loads(session.read_text(encoding='utf-8'))
            self.assertEqual(recovery['snapshot']['values'][a.family]['input_rpm'], rpm + 1)
            for phase, observed in [('callback', immediate), ('first frame', painted), ('checkpoint', caption())]:
                with self.subTest(name=name, phase=phase):
                    self.assertEqual(observed, (f'• {name} — RatioLab', name))

        def switch_language(code, name):
            before = a.document.token, a.project_snapshot()
            a.language.choices[code].set_active(True)
            expected = (f'• {name} — RatioLab', name)
            self.assertEqual(caption(), expected)
            self.assertEqual(next_frame(), expected)
            self.assertTrue(a.document.dirty)
            self.assertEqual((a.document.token, a.project_snapshot()), before)

        self.assertEqual(caption(), ('Untitled 2 — RatioLab', 'Untitled 2'))
        step('Untitled 2')
        switch_language('zh-CN', '未命名 2')
        step('未命名 2')
        path = self.root / 'Never saved · 齿轮.json'
        self.assertTrue(a.save_project(path=path))
        saved = path.read_bytes()
        self.assertEqual(caption(), (f'{path.name} — RatioLab', path.name))
        step(path.name)
        switch_language('en', path.name)
        a.motion_minus.emit('clicked')
        self.assertFalse(a.document.dirty)
        self.assertEqual(caption(), (f'{path.name} — RatioLab', path.name))
        self.assertTrue(wait_until(lambda: not a.motion_document_pending))
        self.assertFalse(session.exists())
        self.assertEqual(path.read_bytes(), saved)

    def test_native_open_uses_a_new_project_and_rejects_a_stale_response(self):
        a = self.launch()
        first = a.document
        target = self.root / 'saved.json'
        atomic_json(target, a.config())
        a.inputs['width'].set_text('-')
        for stale in (True, False):
            with patch.object(Gtk.FileChooserNative, 'show', lambda widget: None):
                a.activate_action('open', None)
            chooser = a.project_dialog
            if stale:
                a.inputs['width'].set_text('18')
            with patch.object(chooser, 'get_file', return_value=Gio.File.new_for_path(str(target))):
                chooser.emit('response', Gtk.ResponseType.ACCEPT)
            self.assertIsNone(a.project_dialog)
            if stale:
                self.assertIs(a.document, first)
                self.assertIsNone(a.tabs.owner(target))
        self.assertEqual(a.document.path, target)
        self.assertTrue(first.dirty)
        self.assertTrue(a.activate_tab(first.identity))
        self.assertEqual(a.inputs['width'].get_text(), '18')

    def test_close_other_tab(self):
        a = self.launch()
        original = a.document
        a.inputs['width'].set_text('-')
        session = a.project_store.session
        a.new_tab()
        other = a.tabs.active
        other.document.path = self.root / 'drive.json'
        a.inputs['width'].set_text('18.25')
        self.assertTrue(a.activate_tab(original.identity))
        a.close_tab(other.document.identity)
        self.assertIs(a.document, other.document)
        self.assertIn('drive.json', a.project_dialog.get_title())
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertIs(a.document, original)
        self.assertTrue(other.store.session.exists())
        a.close_tab(other.document.identity)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, original)
        self.assertEqual(a.inputs['width'].get_text(), '-')
        self.assertTrue(a.win.get_visible() and session.exists())
        self.assertNotIn(other.document.identity, a.tabs.by_id)
        self.assertFalse(other.store.session.exists())
        a.close_tab(original.identity)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertFalse(a.project_alive)
        self.assertFalse(session.exists())

    def test_close_neighbour_failure_keeps_draft(self):
        a = self.launch()
        first = a.document
        a.new_tab()
        second = a.tabs.active
        a.inputs['width'].set_text('18.25')
        a.new_tab()
        third = a.document
        self.assertTrue(a.activate_tab(second.document.identity))
        a.close_tab(a.document.identity)
        bind = a._bind_tab
        def fail(key):
            if key == third.identity:
                raise ValueError('bad neighbour')
            bind(key)
        with patch.object(a, '_bind_tab', side_effect=fail):
            a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, second.document)
        self.assertTrue(second.store.session.exists())
        self.assertEqual(len(a.tabs.by_id), 3)
        a.close_tab(a.document.identity)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, third)
        a.close_tab(third.identity)
        self.assertIs(a.document, first)

    def test_window_cancel_defers_discards_but_keeps_saved_project(self):
        a = self.launch()
        tabs = []
        for i in range(3):
            if i:
                a.new_tab()
            a.document.path = self.root / str(i) / 'same.json'
            a.inputs['width'].set_text(str(21+i))
            tabs.append(a.tabs.active)
        first, second, third = tabs
        a.win.close()
        self.assertIs(a.document, first.document)
        dialog = a.project_dialog
        self.assertIn(str(first.document.path.parent), dialog.get_title())
        dialog.response(Gtk.ResponseType.REJECT)
        self.assertIs(a.document, second.document)
        self.assertIs(a.project_dialog, dialog)
        self.assertIn(str(second.document.path.parent), dialog.get_title())
        dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertIs(a.document, third.document)
        dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.project_alive)
        self.assertEqual(list(a.tabs.by_id.values()), tabs)
        self.assertTrue(first.store.session.exists() and third.store.session.exists())
        self.assertFalse(first.document.path.exists())
        self.assertFalse(second.store.session.exists() or second.document.dirty)
        self.assertEqual(json.loads(second.document.path.read_text())['parameters']['width'], 22)
        a.win.close()
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertFalse(a.get_windows())
        self.assertFalse(any(t.store.session.exists() for t in tabs))

    def test_opens_wait_for_cancel_and_stale_discard_is_rejected(self):
        a = self.launch()
        path = self.root / 'deferred.json'
        atomic_json(path, a.config())
        first = a.tabs.active
        a.inputs['width'].set_text('21')
        a.new_tab()
        a.inputs['width'].set_text('22')
        a.win.close()
        a.request_open(path)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        pump()
        self.assertEqual(len(a.tabs.by_id), 2)
        change = first.document.current
        change['raw'][a.family]['width'] = '-'
        first.document.record(change)
        first.store.checkpoint(first.document)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertTrue(wait_until(lambda: a.document.path == path))
        self.assertEqual(len(a.tabs.by_id), 3)
        self.assertTrue(first.store.session.exists())

    def test_close_card_motion_and_reduced_motion(self):
        a = self.launch()
        a.language.change('it')
        settings = a.win.get_settings()
        self.addCleanup(settings.set_property, 'gtk-enable-animations', settings.get_property('gtk-enable-animations'))
        settings.set_property('gtk-enable-animations', True)
        a.inputs['width'].set_text('21')
        a.new_tab()
        a.inputs['width'].set_text('22')
        opacity = a.workspace_plane.get_opacity()
        a.win.close()
        dialog = a.project_dialog
        self.assertIn('Senza titolo 1', dialog.get_title())
        self.assertTrue(wait_until(lambda: dialog.cards.get_width() > 0))
        pump(.35)
        self.assertTrue(dialog.get_modal())
        self.assertLess(a.workspace_plane.get_opacity(), opacity)
        image = dialog.cards.get_visible_child().get_first_child()
        self.assertIsNotNone(image.get_paintable())
        self.assertLess(image.get_width(), dialog.cards.get_width() / 3)
        height = dialog.get_height()
        discard = dialog.discard
        discard.emit('clicked')
        self.assertIn('Senza titolo 2', dialog.get_title())
        self.assertIs(dialog.discard, discard)
        discard.emit('clicked')
        self.assertTrue(a.project_alive)
        pump(.25)
        self.assertEqual(dialog.get_height(), height)
        self.assertTrue(a.project_alive)
        dialog.close()
        self.assertTrue(wait_until(lambda: a.project_dialog is None))
        self.assertEqual(a.workspace_plane.get_opacity(), opacity)
        self.assertTrue(a.project_alive)
        settings.set_property('gtk-enable-animations', False)
        a.win.close()
        a.project_dialog.close()
        self.assertIsNone(a.project_dialog)
        self.assertTrue(all(t.store.session.exists() for t in a.tabs.by_id.values()))

    def test_save_chooser_keeps_untitled_numbers_and_modal_parent(self):
        a = self.launch()
        a.inputs['width'].set_text('21')
        a.new_tab()
        a.inputs['width'].set_text('22')
        a.win.close()
        dialog = a.project_dialog
        self.assertIn('Untitled 1', dialog.get_title())
        path = self.root / 'one.json'
        with patch.object(Gtk.FileChooserNative, 'show', lambda widget: None):
            dialog.response(Gtk.ResponseType.ACCEPT)
        chooser = a.project_dialog
        self.assertIs(chooser.get_transient_for(), dialog)
        with patch.object(chooser, 'get_file', return_value=Gio.File.new_for_path(str(path))):
            chooser.emit('response', Gtk.ResponseType.ACCEPT)
        self.assertTrue(path.is_file())
        self.assertIn('Untitled 2', dialog.get_title())
        dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.document.dirty)
        self.assertTrue(a.win.get_visible())

    def test_missing_thumbnail_cannot_trap_exit(self):
        a = self.launch()
        a.inputs['width'].set_text('21')
        with patch('project_close_ui.catalog_image', side_effect=OSError('image unavailable')):
            a.win.close()
        self.assertIsNotNone(a.project_dialog)
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.project_store.session.exists())
        a.win.close()
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertFalse(a.project_alive)

    def test_save_cannot_take_another_tabs_path(self):
        a = self.launch()
        original = self.root / 'saved.json'
        original.write_bytes(b'other project')
        other = a.tabs.add(Document(a.project_snapshot(), original))
        alias = self.root / 'alias.json'
        alias.hardlink_to(original)
        a.inputs['width'].set_text('18.25')
        for path in alias, original:
            self.assertFalse(a.save_project(path=path))
            self.assertIsNone(a.document.path)
            self.assertTrue(a.document.dirty)
            self.assertIs(a.tabs.owner(path), other)
            self.assertEqual(path.read_bytes(), b'other project')

    def test_reopen_alias_keeps_dirty_tab(self):
        a = self.launch()
        original, second = self.root / 'A' / 'same.json', self.root / 'B' / 'same.json'
        self.assertTrue(a.save_project(path=original))
        initial = original.read_bytes()
        alias = self.root / 'alias.json'
        alias.symlink_to(original)
        first, session = a.document, a.project_store.session
        a.inputs['width'].set_text('-')
        atomic_json(second, project('planetary', 'parallel'))
        a.request_open(second)
        self.assertEqual(a.document.path, second)
        self.assertFalse(a.save_project(path=alias))
        self.assertTrue(a.save_project())
        self.assertTrue(session.exists())
        a.request_open(alias)
        self.assertIs(a.document, first)
        self.assertTrue(first.dirty)
        self.assertEqual(a.inputs['width'].get_text(), '-')
        self.assertEqual(original.read_bytes(), initial)
        self.assertEqual(len(a.tabs.by_id), 2)

    def test_save_as_rechecks_alias_created_after_both_opens(self):
        a = self.launch()
        first, second = self.root / 'a.json', self.root / 'b.json'
        self.assertTrue(a.save_project(path=first))
        atomic_json(second, project('planetary'))
        a.request_open(second)
        a.request_open(first)
        a.inputs['width'].set_text('21')
        # Another process changed the destination while both tabs were live.
        second.unlink()
        second.hardlink_to(first)
        self.assertFalse(a.save_project(path=second))
        self.assertTrue(second.samefile(first))
        self.assertTrue(a.document.dirty)

    def test_new_and_full_project_round_trips(self):
        a = self.launch()
        apply_selection(a, 'planetary', 'mixed')
        mixed = self.root / 'mixed.json'
        atomic_json(mixed, a.config())
        first = a.document
        a.new_tab()
        self.assertIsNot(a.document, first)
        self.assertTrue(first.dirty)
        self.assertIsNone(a.project_dialog)
        self.assertIsNone(a.document.path)
        self.assertEqual(a.family, 'parallel')
        self.assertFalse(a.document.dirty)
        paths = [mixed]
        for n in range(1, 5):
            paths.append(self.root / f'chain-{n}.json')
            atomic_json(paths[-1], project(*(['parallel'] * n)))
        for path in paths + paths[::-1]:
            a.request_open(path)
            self.assertEqual(a.document.path, path)
            self.assertIsNotNone(a.design)
            if path == mixed:
                self.assertIsNotNone(a.mixed_editor)
            else:
                self.assertEqual(len(a.design.stages), paths.index(path))
            self.assertEqual(a.document.index, 0)
            self.assertFalse(a.document.dirty)
        self.assertEqual(len(a.tabs.by_id), 7)

    def test_invalid_or_unbuildable_project_does_not_replace_draft(self):
        a = self.launch()
        a.inputs['width'].set_text('-')
        first = a.document
        bad = self.root / 'broken.json'
        invalid = project('parallel', 'planetary', 'parallel', 'parallel')
        invalid['stages'][-1]['parameters']['width'] = -1
        def check():
            a.request_open(bad)
            self.assertIs(a.document, first)
            self.assertEqual(len(a.tabs.by_id), 1)
            self.assertEqual(a.inputs['width'].get_text(), '-')
            self.assertEqual(a.project_store.recent(), [])
        check()
        atomic_json(bad, invalid)
        check()
        atomic_json(bad, project('planetary'))
        restore = a.restore_project_snapshot
        def broken(snapshot, **kwargs):
            restore(snapshot, **kwargs)
            if snapshot.get('stages'):
                raise ValueError('construction failed')
        with patch.object(a, 'restore_project_snapshot', broken):
            check()
        self.assertIn('construction failed', a.status.get_text())
        with patch.object(a.stage_ui, 'release_manager', side_effect=RuntimeError('cannot leave')):
            check()
        self.assertIn('cannot leave', a.status.get_text())

    def test_recovery_survives_disk_full(self):
        a = self.launch()
        path = self.root / 'live.json'
        self.assertTrue(a.save_project(path=path))
        first, initial = a.document, path.read_bytes()
        record = self.record(a, 'old.json', '-', path)
        source = record.read_bytes()
        with patch('project_document.os.replace', side_effect=OSError('disk full')):
            self.assertFalse(a.recover_tab(record))
        self.assertEqual(record.read_bytes(), source)
        self.assertIs(a.document, first)
        self.assertEqual(len(a.tabs.by_id), 1)
        self.assertTrue(a.recover_tab(record))
        self.assertFalse(record.exists())
        self.assertIsNone(a.document.path)
        self.assertTrue(a.document.dirty)
        self.assertEqual(a.inputs['width'].get_text(), '-')
        self.assertIsNone(json.loads(a.project_store.session.read_text())['path'])
        self.assertEqual(path.read_bytes(), initial)
        self.assertIs(a.tabs.owner(path).document, first)
        self.assertFalse(a.recover_tab(a.project_store.session))
        self.assertTrue(a.project_store.session.exists())

    def test_recovery_offers_continue_past_success_and_corruption(self):
        a = self.launch()
        first = self.record(a, '1.json', '-')
        corrupt = first.with_name('2.json')
        corrupt.write_text('{broken')
        last = self.record(a, '3.json', 'unfinished')
        a.offer_recovery()
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        draft = a.document
        self.assertIsNotNone(a.project_dialog)
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertIsNone(a.project_dialog)
        self.assertEqual(a.inputs['width'].get_text(), 'unfinished')
        self.assertTrue(a.activate_tab(draft.identity))
        self.assertEqual(a.inputs['width'].get_text(), '-')
        self.assertFalse(first.exists() or last.exists())
        self.assertEqual(a.tabs.recoveries(), [corrupt])

    def test_deferred_opens_reread_paths_in_order_after_background(self):
        a = self.launch()
        release = Event()
        self.addCleanup(release.set)
        first, second = self.root / 'first.json', self.root / 'second.json'
        atomic_json(first, project('planetary'))
        a.background(lambda: release.wait(10))
        a.request_open(first)
        a.request_open(second)
        self.assertEqual(len(a.tabs.by_id), 1)
        atomic_json(first, project('parallel', 'parallel'))
        atomic_json(second, a.config())
        release.set()
        self.assertTrue(wait_until(lambda: not a.busy))
        self.assertEqual(a.project_store.recent(), [str(second), str(first)])
        self.assertEqual(a.document.path, second)
        a.request_open(first)
        self.assertEqual(len(a.design.stages), 2)

    def test_modal_queue_waits_through_followup_and_stops_on_exit(self):
        a = self.launch()
        path = self.root / 'deferred.json'
        atomic_json(path, a.config())
        popup = Gtk.Window(application=a, transient_for=a.win, modal=True)
        popup.present()
        a.request_open(path)
        self.assertIsNone(a.document.path)
        popup.destroy()
        self.assertTrue(wait_until(lambda: a.document.path == path))
        a.inputs['width'].set_text('19')
        other = self.root / 'other.json'
        atomic_json(other, a.config())
        a.protect_document(lambda: a.load_dialog())
        a.request_open(other)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        # Let the native chooser finish its portal request before simulating
        # the user's cancellation (as in the other native chooser tests).
        pump(.2)
        self.assertIsInstance(a.project_dialog, Gtk.FileChooserNative)
        self.assertTrue(a.project_dialog.get_visible())
        self.assertEqual(a.document.path, path)
        # Exercise the case where the idle callback has reached the successor
        # before cancellation, even on a slow first portal startup.
        a.drain_opens()
        self.assertEqual(a.document.path, path)
        a.project_dialog.emit('response', Gtk.ResponseType.CANCEL)
        self.assertTrue(wait_until(lambda: a.document.path == other))
        a.inputs['width'].set_text('21')
        a.win.close()
        a.request_open(path)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertTrue(a.project_alive)
        self.assertEqual(a.document.path, other)
        a.project_dialog.response(Gtk.ResponseType.REJECT)
        pump()
        self.assertFalse(a.project_alive)
        self.assertEqual(a.document.path, other)

    def test_open_resumes_when_surface_detail_closes(self):
        from quality_ui import open_quality
        a = self.launch()
        path = self.root / 'after-quality.json'
        atomic_json(path, project('planetary'))
        open_quality(a)
        a.request_open(path)
        self.assertIsNone(a.document.path)
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(wait_until(lambda: a.document.path == path, seconds=3))

    def test_failed_recovery_does_not_block_next_record(self):
        a = self.launch()
        first = self.record(a, '1.json', '-')
        last = self.record(a, '2.json', 'unfinished')
        a.offer_recovery()
        with patch('project_document.os.replace', side_effect=OSError('disk full')):
            a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertTrue(first.exists())
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertIsNone(a.project_dialog)
        self.assertEqual(a.inputs['width'].get_text(), 'unfinished')
        self.assertFalse(last.exists())
        self.assertEqual(a.tabs.recoveries(), [first])

    def test_startup_restores_each_draft_and_home_reaches_both(self):
        a = self.launch()
        first = self.record(a, '1.json', '-')
        last = self.record(a, '2.json', 'unfinished')
        a.win.destroy()
        b = self.launch()
        self.assertTrue(wait_until(lambda: b.project_dialog is not None))
        b.project_dialog.response(Gtk.ResponseType.ACCEPT)
        restored = b.document
        self.assertIsNotNone(b.project_dialog)
        self.assertEqual(b.inputs['width'].get_text(), '-')
        self.assertFalse(first.exists())
        b.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertIsNone(b.project_dialog)
        self.assertEqual(b.inputs['width'].get_text(), 'unfinished')
        self.assertFalse(last.exists())
        self.assertEqual(b.tabs.recoveries(), [])
        b.home_button.emit('clicked')
        self.assertEqual(len(b.home.projects), 3)
        b.home.projects[restored.identity].emit('clicked')
        self.assertIs(b.document, restored)
        self.assertEqual(b.inputs['width'].get_text(), '-')
        self.assertEqual(sum(t.store.session.exists() for t in b.tabs.by_id.values()), 2)

    def test_overflow_in_one_record_does_not_stop_recovery_offers(self):
        a = self.launch()
        last = self.record(a, '2.json', 'unfinished')
        corrupt = last.with_name('1.json')
        data = json.loads(last.read_text())
        data['snapshot']['values']['parallel']['width'] = 10 ** 400
        data['snapshot']['raw']['parallel']['width'] = '18'
        atomic_json(corrupt, data)
        a.offer_recovery()
        a.project_dialog.response(Gtk.ResponseType.CANCEL)
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertTrue(corrupt.exists())
        self.assertEqual(a.inputs['width'].get_text(), 'unfinished')
