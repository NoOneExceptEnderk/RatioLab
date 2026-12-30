# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Use the actual project, catalogue, BOM worker and independent GL preview."""
import unittest
from unittest.mock import patch

import bom
import bom_ui
import geometry
import test_workspace_theme_preferences as fixture
from gi.repository import Gtk
from gui_workflow import _descendants
from test_interference_gui import pump, wait_until


def labels(widget):
    return '\n'.join(w.get_text() for w in _descendants(widget) if isinstance(w, Gtk.Label))


class InventoryTests(unittest.TestCase):
    setUpClass = classmethod(fixture.WorkspaceThemePreferencesTests.setUpClass.__func__)
    setUp = fixture.WorkspaceThemePreferencesTests.setUp
    close_apps = fixture.WorkspaceThemePreferencesTests.close_apps
    launch = fixture.WorkspaceThemePreferencesTests.launch

    def project(self, app, **values):
        parameters = dict(geometry.editor_defaults('parallel'), **values)
        app.load_config_data(dict(format='solidcraft-riduttori/1', family='parallel', parameters=parameters))
        self.assertTrue(wait_until(lambda: app.design and not app.pending and not app._geometry_waiting))

    def opened(self, app):
        window = app.show_bom()
        self.addCleanup(window.destroy)
        c = window.bom
        self.assertTrue(wait_until(lambda: c.rows and c.list.get_selected_row() and c.preview.render_serial, 25))
        return c

    def test_open_bill_localizes_one_support_and_the_machining_count(self):
        app = self.launch()
        self.project(app, output_bore=0)
        token, original = app.document.token, bom.as_text(bom.build(app.design))
        c = self.opened(app)
        c.list.select_row(c.rows[1])
        for language, machining, guide in (
                ('en', '3 machining entries', '1 support to select. No extra lots.'),
                ('it', '3 voci di lavorazione', '1 supporto da scegliere. Nessun lotto aggiuntivo.'),
                ('ru', 'Позиций мехобработки: 3', 'Нужно выбрать 1 опору. Дополнительных партий нет.'),
                ('zh-CN', '3 项加工任务', '待选 1 个支承。无附加批次。')):
            with self.subTest(language=language):
                app.language.change(language)
                self.assertEqual(c.guide.get_text(), guide)
                self.assertIn(machining, c.totals.get_text())
                self.assertIs(c.list.get_selected_row(), c.rows[1])
                self.assertEqual((app.document.token, c.report), (token, original))

    def test_zero_and_one_machining_entries_and_more_than_two_supports(self):
        app = self.launch()
        self.project(app)
        c = self.opened(app)
        # Exercise the general plural beyond the catalogue's exact two-support caption.
        with patch.object(c, 'shafts', {i: {'open': True} for i in range(3)}):
            for language, entries, machining, supports in (
                    ('en', 1, '1 machining entry', '3 supports to select.'),
                    ('it', 1, '1 voce di lavorazione', '3 supporti da scegliere.'),
                    ('ru', 0, 'Позиций мехобработки: 0', 'Требуется выбрать опоры: 3.')):
                with self.subTest(language=language), patch.object(c, 'manufacture', entries):
                    app.language.change(language)
                    c._totals()
                    self.assertIn(supports, c.guide.get_text())
                    self.assertIn(machining, c.totals.get_text())

    def test_each_selected_bearing_code_stays_on_its_shaft_after_translation(self):
        app = self.launch()
        self.project(app, bearing_mode='shaft', bearing='608', hardware_mode='standard')
        app.language.change('it')
        c = self.opened(app)
        c.requirements.set_expanded(True)
        detail = c.requirement_text
        for member, translated in (('Pignone:', 'Pinion:'), ('Ruota:', 'Wheel:')):
            app.language.change('it')
            start = detail.get_text().index('NSK 608', detail.get_text().index(member))
            detail.select_region(start, start + len('NSK 608'))
            for code, name in (('en', translated), ('it', member)):
                app.language.change(code)
                with self.subTest(language=code, shaft=name):
                    selected, a, b = detail.get_selection_bounds()
                    value = detail.get_text()
                    self.assertTrue(selected)
                    self.assertEqual(value[a:b], 'NSK 608')
                    self.assertTrue(value[value.rfind('\n', 0, a)+1:a].startswith(name))

    def test_language_updates_lots_and_requirements_in_place_without_moving_the_preview(self):
        app = self.launch()
        self.project(app, bearing_mode='shaft', bearing='608', hardware_mode='standard')
        app.language.change('it')
        c = self.opened(app)
        row, check = c.rows[2], c.checks[2]
        c.list.select_row(row)
        check.set_active(True)
        c.requirements.set_expanded(True)
        c.modes['isolate'].set_active(True)
        c.single.emit('clicked')
        c.next_piece.emit('clicked')
        c.controls.get_last_child().emit('clicked')
        camera, indices = c.preview.camera_state(), c.preview.isolated_indices
        token, state, serial = app.document.token, app.project_snapshot(), c.worker.serial
        original = bom.as_text(bom.build(app.design)).encode()
        self.assertIn('Ø10,1 est. · foro Ø8 · 5,09 mm', labels(row))
        for code, heading, prefix, size, member in (
                ('en', 'Parts made', 'Available: 4', 'Ø10.1 OD · Ø8 bore · 5.09 mm', 'Pinion: 1 key'),
                ('it', 'Pezzi realizzati', 'Disponibili: 4', 'Ø10,1 est. · foro Ø8 · 5,09 mm', 'Pignone: 1 linguetta')):
            with self.subTest(language=code):
                app.language.change(code)
                pump(.2)
                self.assertIs(app.bom_window, c.window)
                self.assertIs(c.design, app.design)
                self.assertEqual((app.document.token, app.project_snapshot(), c.worker.serial), (token, state, serial))
                self.assertIs(c.list.get_selected_row(), row)
                self.assertIs(c.checks[2], check)
                self.assertTrue(check.get_active() and c.requirements.get_expanded())
                self.assertTrue(c.modes['isolate'].get_active())
                self.assertEqual((c.position, c.preview.isolated_indices, c.preview.camera_state()), (1, indices, camera))
                self.assertEqual(c.report.encode(), original)
                self.assertIn(heading + '  4 / 8', c.totals.get_text())
                self.assertIn(prefix, check.get_tooltip_text())
                self.assertIn(size, check.get_tooltip_text())
                self.assertTrue(Gtk.test_accessible_has_property(check, Gtk.AccessibleProperty.LABEL))
                self.assertTrue(Gtk.test_accessible_has_property(c.preview, Gtk.AccessibleProperty.DESCRIPTION))
                self.assertIn(size, labels(row))
                self.assertIn(member, labels(c.requirements))
                self.assertIn('NSK 608', labels(c.requirements))
        app.language.change('es')
        self.assertEqual(c.window.get_title(), 'Lista de materiales')
        self.assertIn('Piñón:', labels(c.requirements))
        c.modes['all'].set_active(True)
        self.assertIn('Montaje · ', c.selected_name.get_text())
        app.language.change('it')
        self.assertIn('Montaggio · ', c.selected_name.get_text())
        check.set_active(False)
        self.assertIn('Pezzi realizzati  0 / 8', c.totals.get_text())

    def test_language_change_before_worker_delivery_uses_latest_language(self):
        app = self.launch()
        self.project(app)
        app.language.change('it')
        c = app.show_bom().bom
        self.addCleanup(c.window.destroy)
        # The worker delivers on the GTK loop, which has not run yet.
        serial = c.worker.serial
        app.language.change('es')
        app.language.change('en')
        self.assertFalse(c.rows)
        self.assertEqual(c.heading.get_text(), 'Preparing the bill of materials…')
        self.assertTrue(wait_until(lambda: c.rows and c.list.get_selected_row(), 25))
        self.assertEqual(c.worker.serial, serial)
        c.requirements.set_expanded(True)
        self.assertIn('2 supports to select.', c.guide.get_text())
        self.assertIn('Base shafts without keys or stops.', labels(c.requirements))
        c.list.select_row(c.rows[1])
        app.language.change('it')
        self.assertIn('Albero della ruota', c.part.get_text())
        self.assertIn('2 supporti da scegliere.', c.guide.get_text())
        self.assertIn('Alberi di base senza linguette né fermi.', labels(c.requirements))
        self.assertIs(c.list.get_selected_row(), c.rows[1])
        c.example.set_active(True)
        serial = c.worker.serial
        app.language.change('en')
        self.assertTrue(wait_until(lambda: len(c.rows) == 6, 25))
        self.assertEqual(c.worker.serial, serial)
        self.assertIn('Purchases available', c.totals.get_text())
        self.assertIn('igus GSM-0304-05', c.checks[0].get_tooltip_text())
        app.language.change('it')
        self.assertIn('Acquisti disponibili', c.totals.get_text())
        self.assertIn('igus GSM-0304-05', labels(c.rows[0]))

    def test_wheel_support_goes_to_the_real_dropdown_without_applying_a_bearing(self):
        app = self.launch()
        self.project(app)
        token, state = app.document.token, app.project_snapshot()
        app.language.change('it')
        c = self.opened(app)
        c.list.select_row(c.rows[1])
        app.language.refresh()
        self.assertEqual(c.preview.selected_indices, (3,))
        self.assertIn('Albero della ruota', c.part.get_text())
        self.assertIn('Ritegno assiale', c.cad.get_text())
        self.assertTrue(c.configure.get_mapped())
        self.assertIn('entrambi', c.warning.get_text())
        self.assertIn('4', c.totals.get_text())
        self.assertIn('2 supporti da scegliere', c.guide.get_text())
        self.assertFalse(c.checks)
        self.assertEqual(c.report, bom.as_text(bom.build(app.design)))
        c.configure.emit('clicked')
        self.assertTrue(wait_until(lambda: app.fields.get_visible_child_name() == 'assembly'
                                   and app.bearing_selector.get_mapped()))
        focus = app.win.get_focus()
        self.assertTrue(focus is app.bearing_selector or focus.is_ancestor(app.bearing_selector))
        self.assertEqual((app.document.token, app.project_snapshot()), (token, state))
        app.bearing_selector.set_selected(1)
        self.assertTrue(wait_until(lambda: app.design and len(app.design.parts) == 12))
        self.assertEqual(app.design.values['output_bore'], 6)
        app.undo_button.emit('clicked')
        self.assertTrue(wait_until(lambda: app.design and len(app.design.parts) == 4))
        self.assertEqual(app.design.values['output_bore'], 8)

    def test_txt_saves_the_original_and_never_switches_between_example_and_project(self):
        from gi.repository import Gio
        import engineering
        app = self.launch()
        self.project(app)
        app.language.change('it')
        with patch.object(Gtk, 'FileChooserNative') as chooser:
            dialog = chooser.return_value
            dialog.get_property.return_value = None
            path = self.root/'shot.txt'
            dialog.get_file.return_value = Gio.File.new_for_path(str(path))
            r = app.show_model_notes().reader
            r.search.set_text('fermi')
            r.save.emit('clicked')
            app.language.change('en')
            dialog.connect.call_args.args[1](dialog, Gtk.ResponseType.ACCEPT)
            self.assertEqual(path.read_bytes(), engineering.report_text(app.design).encode())
            self.assertEqual(r.status.get_text(), 'Text report saved')
            app.language.change('it')
            self.assertEqual(r.status.get_text(), 'Rapporto salvato')
            r.window.close()
            path.unlink()
            c = self.opened(app)
            c.save.emit('clicked')
            callback = dialog.connect.call_args.args[1]
            c.example.set_active(True)
            self.assertTrue(wait_until(lambda: len(c.rows) == 6, 25))
            callback(dialog, Gtk.ResponseType.ACCEPT)
            self.assertFalse(path.exists(), 'A pending export belongs to the previous model')
            c.save.emit('clicked')
            app.language.change('en')
            dialog.connect.call_args.args[1](dialog, Gtk.ResponseType.ACCEPT)
            self.assertEqual(path.read_bytes(), bom.as_text(bom.build(c.design)).encode())
            self.assertIn(b'GSM-0304-05', path.read_bytes())
            app.language.change('it')
            self.assertEqual(c.message.get_text(), 'Rapporto salvato')

    def test_txt_errors_keep_literal_filenames_and_subsequent_actions_are_localized(self):
        from gi.repository import Gio
        app = self.launch()
        self.project(app)
        with patch.object(Gtk, 'FileChooserNative') as chooser:
            dialog = chooser.return_value
            dialog.get_property.return_value = None
            for kind in ('reader', 'bom'):
                app.language.change('it')
                if kind == 'reader':
                    c = app.show_model_notes().reader
                    status, original = c.status, c.original
                else:
                    c = self.opened(app)
                    status, original = c.message, c.report
                path = self.root/kind/'demo · Save · report.txt'
                dialog.get_file.return_value = Gio.File.new_for_path(str(path))
                c.save.emit('clicked')
                dialog.connect.call_args.args[1](dialog, Gtk.ResponseType.ACCEPT)
                self.assertFalse(path.exists())
                with self.subTest(window=kind, check='first write'):
                    self.assertIn(path.name, status.get_text())
                app.language.change('en')
                error = status.get_text()
                self.assertIn(path.name, error)
                app.language.change('it')
                app.language.refresh()
                with self.subTest(window=kind, check='refresh'):
                    self.assertEqual(status.get_text(), error)
                if kind == 'reader':
                    c.copy.emit('clicked')
                    self.assertEqual(status.get_text(), 'Testo copiato')
                    app.language.change('en')
                    self.assertEqual(status.get_text(), 'Text copied')
                    app.language.change('it')
                path.parent.mkdir()
                c.save.emit('clicked')
                dialog.connect.call_args.args[1](dialog, Gtk.ResponseType.ACCEPT)
                self.assertEqual(status.get_text(), 'Rapporto salvato')
                app.language.change('en')
                self.assertEqual(status.get_text(), 'Text report saved')
                self.assertEqual(path.read_bytes(), original.encode())
                c.window.close()

    def test_worker_error_is_literal_and_retry_localizes_the_preview_warning(self):
        app = self.launch()
        self.project(app)
        app.language.change('it')
        error = 'demo · Save · report.txt'
        with patch.object(bom, 'presentation', side_effect=ValueError(error)):
            c = app.show_bom().bom
            self.addCleanup(c.window.destroy)
            self.assertTrue(wait_until(lambda: c.retry.get_visible()))
            self.assertEqual(c.heading.get_text(), 'Impossibile aprire la distinta componenti.')
            self.assertEqual(c.message.get_text(), error)
            app.language.change('en')
            self.assertEqual(c.message.get_text(), error)
        with patch.object(bom_ui, 'build_scene', side_effect=RuntimeError('preview')):
            c.retry.emit('clicked')
            self.assertTrue(wait_until(lambda: c.rows, 15))
        self.assertIn('The 3D preview is unavailable.', c.message.get_text())
        app.language.change('it')
        self.assertIn('L’anteprima 3D non è disponibile.', c.message.get_text())

    def test_isolation_is_optional_and_camera_returns_when_reselecting_the_assembly(self):
        app = self.launch()
        self.project(app)
        c = self.opened(app)
        c.modes['all'].set_active(True)
        c.preview.zoom = 1.27
        before = c.preview.camera_state()
        c.modes['isolate'].set_active(True)
        self.assertLess(c.preview.camera_radius, before[-1])
        c.modes['all'].set_active(True)
        self.assertEqual(before, c.preview.camera_state())
        self.assertIsNone(c.preview.isolated_indices)
        self.assertFalse(c.preview.selected_indices)

    def test_lot_identity_is_per_document_and_measure_even_after_a_speed_change(self):
        app = self.launch()
        options = dict(bearing_mode='shaft', bearing='608', hardware_mode='standard')
        self.project(app, **options)
        state = app.project_snapshot()
        c = self.opened(app)
        self.assertTrue(hasattr(c, 'checks'), 'Quantity rows should be checkable')
        self.assertIn('22', c.totals.get_text())
        self.assertEqual(c.rows[2].bom_item['dimensions'], 'Ø10.1 OD · Ø8 bore · 5.09 mm')
        c.checks[2].set_active(True)
        self.assertIn('4 / 8', c.totals.get_text())
        self.assertFalse(c.checks[3].get_active())
        self.assertEqual(state, app.project_snapshot())
        self.assertEqual(c.report, bom.as_text(bom.build(app.design)))
        c.window.close()
        app.motion_speed_text.set_text('375.5')
        app.motion_speed_text.emit('activate')
        self.assertTrue(wait_until(lambda: app.design.values['input_rpm'] == 375.5))
        c = self.opened(app)
        self.assertTrue(c.checks[2].get_active())
        c.window.close()
        self.project(app, **options)
        c = self.opened(app)
        self.assertFalse(c.checks[2].get_active())

    def test_example_has_its_own_list_camera_and_text(self):
        app = self.launch()
        self.project(app)
        state = app.project_snapshot(), app.document.token, app.canvas.camera_state()
        c = self.opened(app)
        self.assertTrue(hasattr(c, 'example'), 'A separate sample must be available')
        c.example.set_active(True)
        self.assertTrue(wait_until(lambda: len(c.rows) == 6 and len(c.design.parts) == 93, 30))
        self.assertEqual(set(c.checks), {0, 1, 2, 3})
        for box in c.checks.values():
            box.set_active(True)
        self.assertIn('32 / 32', c.totals.get_text())
        self.assertIn('54 / 54', c.totals.get_text())
        self.assertFalse(c.configure.get_visible())
        self.assertEqual(c.report, bom.as_text(bom.build(c.design)))
        self.assertNotEqual(c.report, bom.as_text(bom.build(app.design)))
        c.modes['isolate'].set_active(True)
        self.assertEqual(len(c.preview.isolated_indices), 32)
        c.single.emit('clicked')
        self.assertEqual(len(c.preview.isolated_indices), 1)
        first = c.preview.selected_indices
        c.next_piece.emit('clicked')
        self.assertNotEqual(first, c.preview.selected_indices)
        self.assertLess(c.preview.camera_radius, c.preview.scene.radius)
        c.current_model.set_active(True)
        self.assertTrue(wait_until(lambda: len(c.rows) == 2 and c.design is app.design))
        self.assertFalse(c.checks)
        self.assertEqual(state, (app.project_snapshot(), app.document.token, app.canvas.camera_state()))
        self.assertIsNone(c.preview.isolated_indices)

    def test_no_catalogue_jump_for_hubs_or_partly_equipped_shafts(self):
        app = self.launch()
        for values in (dict(construction_preset='hub'), dict(construction_preset='double_hub'),
                       dict(shaft_bushing='GSM-0810-05')):
            with self.subTest(**values):
                self.project(app, **values)
                c = self.opened(app)
                self.assertTrue(hasattr(c, 'configure'))
                self.assertFalse(c.configure.get_visible())
                if 'construction_preset' in values:
                    self.assertIn('hub', c.warning.get_text().lower())
                else:
                    self.assertEqual(c.rows[0].bom_item['quantity'], 2)
                    self.assertIn('alignment', c.cad.get_text().lower())
                    c.list.select_row(c.rows[-1])
                    self.assertFalse(c.configure.get_visible())
                c.window.close()

    def test_failed_preparation_can_retry_without_mutating_the_project(self):
        app = self.launch()
        self.project(app)
        token = app.document.token
        with patch.object(bom, 'presentation', side_effect=ValueError('bad catalogue')):
            c = app.show_bom().bom
            self.assertTrue(wait_until(lambda: 'bad catalogue' in c.message.get_text()))
            self.assertTrue(hasattr(c, 'retry'))
            self.assertTrue(c.retry.get_visible())
        c.retry.emit('clicked')
        self.assertTrue(wait_until(lambda: c.rows and c.configure.get_visible(), 15))
        self.assertEqual(token, app.document.token)
        self.assertFalse(c.retry.get_visible())
        c.window.close()
