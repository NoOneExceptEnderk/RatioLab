# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK language changes across a collapsed search and reused controls."""
from copy import deepcopy
import gc
import unittest
from unittest.mock import call, patch
from weakref import ref

import test_settings as fixtures
from test_interference_gui import wait_until
from gi.repository import GLib, Gtk
from ratiolab_checks import _wait_for_frame


class LanguageBindingTests(unittest.TestCase):
    setUpClass = fixtures.DesktopLanguageTests.setUpClass
    setUp = fixtures.DesktopLanguageTests.setUp
    close_apps = fixtures.DesktopLanguageTests.close_apps
    launch = fixtures.DesktopLanguageTests.launch

    def test_search_check_buttons_notify_their_own_labels_without_toggling(self):
        from ui_language import catalog
        app = self.launch()
        search = app.combination_search
        search.open(quick=False)
        self.addCleanup(search.window.close)
        locked, draft, _ = search.axes['pinion']
        vary = search.axis_controls['pinion']['vary']
        before = locked.get_active(), vary.get_active(), draft.get_text()
        toggles = []
        labels = {locked: [], vary: []}
        for check in labels:
            check.connect('toggled', lambda widget: toggles.append(widget.get_active()))
            # Editing only the child also changes get_label(), but leaves GTK's
            # own accessible name stale and never notifies the check button.
            check.connect('notify::label', lambda widget, _, log=labels[check]: log.append(widget.get_label()))
        for code in ('it', 'zh-CN', 'en'):
            app.language.choices[code].set_active(True)
            app.language.refresh()
            for check, key in ((locked, 'Keep current'), (vary, 'Vary')):
                with self.subTest(language=code, control=key):
                    expected = catalog()['translations'][code][key]
                    self.assertEqual(check.get_label(), expected)
                    self.assertEqual(labels[check], [expected])
                    labels[check].clear()
            self.assertEqual(toggles, [])
            self.assertEqual((locked.get_active(), vary.get_active(), draft.get_text()), before)

    def test_return_to_advanced_after_running_a_localized_quick_search(self):
        app = self.launch()
        search = app.combination_search
        token, data = app.document.token, deepcopy(app.project_snapshot())
        app.find_combinations_button.emit('clicked')
        self.assertTrue(wait_until(lambda: search.window and search.window.get_mapped()))
        search.compact.set_active(False)
        search.mode_button.emit('clicked')
        search.envelope.set_expanded(True)
        search.advanced.set_expanded(True)
        self.assertFalse(search.quick)
        # Keep only a native weak reference: GTK owns the collapsed subtree.
        heading = search.setup.get_child().get_first_child().weak_ref()

        def captions():
            return (heading().get_text(), heading().get_next_sibling().get_text(),
                    search.fields['x'].get_tooltip_text())

        original = ('1. Desired ratio', 'Ratio = |input speed / output speed|',
                    'Use ∞ for an unrestricted axis.')
        self.assertEqual(captions(), original)
        search.mode_button.emit('clicked')
        self.assertTrue(search.quick)
        app.language.choices['zh-CN'].set_active(True)
        localized = captions()
        for value, source in zip(localized, original):
            self.assertNotEqual(value, source)
        _wait_for_frame(app.canvas, GLib.MainContext.default())
        self.assertEqual(captions(), localized)

        search.quick_fields['target'].set_text('-3:1')
        search.run_button.emit('clicked')
        self.assertFalse(search.setup.get_expanded())
        self.assertIsNone(heading().get_root())
        self.assertTrue(wait_until(lambda: search.cancel is None and search.result is not None, 45),
                        search.status.get_text())
        self.assertTrue(search.result.proposals)
        report = search.result.text()
        app.language.choices['en'].set_active(True)
        self.assertEqual(search.result.text(), report)
        self.assertEqual(search.quick_fields['target'].get_text(), '-3:1')
        search.mode_button.emit('clicked')
        self.assertTrue(search.setup.get_expanded())
        self.assertIs(heading().get_root(), app.win)
        self.assertEqual(captions(), original)
        _wait_for_frame(app.canvas, GLib.MainContext.default())
        self.assertTrue(heading().get_mapped())
        self.assertEqual(captions(), original)
        self.assertEqual((search.fields['target'].get_text(), search.direction.get_selected()), ('3', 2))
        self.assertEqual((app.document.token, app.project_snapshot()), (token, data))
        self.assertFalse(app.document.dirty)
        search.window.close()

    def test_reuse_distinguishes_detached_edits_from_previous_translations(self):
        app = self.launch()
        window = Gtk.Window(application=app, transient_for=app.win)
        row = Gtk.Box()
        window.set_child(row)
        label = Gtk.Label(label='Pinion', tooltip_text='Wheel')
        entry = Gtk.Entry(text='Open', placeholder_text='Save')
        filename = Gtk.Label(label='Save')
        filename._ratiolab_no_translate = True
        transformed = Gtk.Label(label='Open!')
        transformed._ratiolab_source_label = 'Open'
        transformed._ratiolab_label_transform = lambda value: value + '!'
        row.append(label)
        row.append(entry)
        row.append(filename)
        row.append(transformed)
        window.present()

        def values():
            return (label.get_text(), label.get_tooltip_text(), entry.get_placeholder_text(),
                    transformed.get_text(), entry.get_text(), filename.get_text())

        app.language.choices['it'].set_active(True)
        self.assertEqual(values(), ('Pignone', 'Ruota', 'Salva', 'Apri!', 'Open', 'Save'))
        window.set_child(None)
        app.language.choices['zh-CN'].set_active(True)
        label.set_text('Open')
        self.assertEqual(label.get_text(), 'Open')
        window.set_child(row)
        app.language.choices['en'].set_active(True)
        self.assertEqual(values(), ('Open', 'Wheel', 'Save', 'Open!', 'Open', 'Save'))
        window.set_child(None)
        app.language.choices['zh-CN'].set_active(True)
        label.set_tooltip_text('Pinion')
        entry.set_placeholder_text('Wheel')
        window.set_child(row)
        app.language.choices['it'].set_active(True)
        self.assertEqual(values(), ('Apri', 'Pignone', 'Ruota', 'Apri!', 'Open', 'Save'))
        _wait_for_frame(app.canvas, GLib.MainContext.default())
        app.language.choices['en'].set_active(True)
        self.assertEqual(values(), ('Open', 'Pinion', 'Wheel', 'Open!', 'Open', 'Save'))

    def test_detached_report_keeps_its_source_and_coalesces_later_writes(self):
        app = self.launch()
        window = Gtk.Window(application=app, transient_for=app.win)
        view = Gtk.TextView(editable=False)
        view._ratiolab_localize_report = True
        buffer = view.get_buffer()
        buffer.set_text('Wheel')
        window.set_child(view)
        app.language.choices['it'].set_active(True)
        self.assertEqual(buffer.props.text, 'Ruota')
        window.set_child(None)
        app.language.choices['zh-CN'].set_active(True)
        window.set_child(view)
        app.language.choices['en'].set_active(True)
        self.assertEqual(buffer.props.text, 'Wheel')
        app.language.choices['it'].set_active(True)
        buffer.set_text('Open')
        buffer.set_text('Pinion')
        self.assertTrue(wait_until(lambda: buffer.props.text == 'Pignone'))
        app.language.choices['en'].set_active(True)
        self.assertEqual(buffer.props.text, 'Pinion')

    def test_refresh_releases_detached_dropdown_before_cyclic_collection(self):
        app = self.launch()
        window = Gtk.Window(application=app, transient_for=app.win)
        self.addCleanup(window.destroy)
        dropdown = Gtk.DropDown.new_from_strings(['First', 'Second'])
        window.set_child(dropdown)
        native_ref = dropdown.weak_ref()
        # A scan must not keep the entire widget tree alive until a later GC
        # cycle, when the popup and its list items may already be unparented.
        if gc.isenabled():
            gc.disable()
            self.addCleanup(gc.enable)
        app.language.refresh()
        window.set_child(None)
        del dropdown
        app.language.refresh()
        self.assertIsNone(native_ref())

    def test_rebinding_once_and_releasing_discarded_widgets(self):
        app = self.launch()
        window = Gtk.Window(application=app, transient_for=app.win)
        label = Gtk.Label(label='Open', tooltip_text='Save')
        renders = []
        label._ratiolab_label_transform = lambda text: renders.append(text) or text
        for _ in range(3):
            window.set_child(label)
            app.language.choices['it'].set_active(True)
            self.assertEqual(label.get_text(), 'Apri')
            window.set_child(None)
            app.language.choices['en'].set_active(True)
        window.set_child(label)
        app.language.refresh()
        renders.clear()
        label.set_text('Wheel')
        self.assertEqual(renders, ['Wheel'])
        app.language.choices['it'].set_active(True)
        self.assertEqual(label.get_text(), 'Ruota')
        python_ref, native_ref = ref(label), label.weak_ref()
        window.set_child(None)
        del label
        app.language.refresh()
        gc.collect()
        self.assertIsNone(python_ref())
        self.assertIsNone(native_ref())

    def test_drawings_refresh_once_per_language_change_even_with_metrology_closed(self):
        app = self.launch()
        cube, gauge = app.navigation_cube, app.gear_measurement
        with patch.object(cube, 'refresh_language', wraps=cube.refresh_language) as faces, \
             patch.object(gauge, 'refresh_language', wraps=gauge.refresh_language) as diagram:
            app.language.choices['it'].set_active(True)
            gauge.open()
            self.assertTrue(wait_until(lambda: gauge.sketch and gauge.diagram.get_mapped()))
            sketch = gauge.sketch
            app.language.choices['en'].set_active(True)
            app.language.change('en')
            app.language.refresh()
            _wait_for_frame(app.canvas, GLib.MainContext.default())
            self.assertIs(gauge.sketch, sketch)
            for name, callback in (('cube', faces), ('metrology', diagram)):
                with self.subTest(drawing=name):
                    self.assertEqual(callback.call_args_list, [call('it'), call('en')])
