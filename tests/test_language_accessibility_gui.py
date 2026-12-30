# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK names and descriptions follow the UI language without editing data."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gtk
import test_settings as fixtures
from test_interference_gui import wait_until
from ui_language import catalog


class AccessibleLanguageTests(unittest.TestCase):
    setUpClass = fixtures.DesktopLanguageTests.setUpClass
    close_apps = fixtures.DesktopLanguageTests.close_apps
    launch = fixtures.DesktopLanguageTests.launch

    def setUp(self):
        fixtures.DesktopLanguageTests.setUp(self)
        # GTK's variadic property-value check isn't available through GI.
        # Keep the actual writes, forwarding them to GTK and retaining no widgets.
        update = Gtk.Accessible.update_property

        def record(widget, properties, values):
            update(widget, properties, values)
            for prop, value in zip(properties, values):
                if prop in (Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION):
                    if not hasattr(widget, '_test_writes'):
                        widget._test_writes = {}
                    widget._test_writes.setdefault(prop, []).append(value)

        spy = patch.object(Gtk.Accessible, 'update_property', record)
        spy.start()
        self.addCleanup(spy.stop)

    def value(self, widget, prop=Gtk.AccessibleProperty.LABEL):
        self.assertTrue(Gtk.test_accessible_has_property(widget, prop))
        return widget._test_writes[prop][-1]

    def languages(self, app, codes=('en', 'it', 'zh-CN', 'en')):
        for code in codes:
            app.language.choices[code].set_active(True)
            yield code, catalog()['translations'][code]

    def test_quick_search_existing_and_regenerated_choices_keep_raw_input(self):
        app = self.launch()
        search = app.combination_search
        search.open(quick=True)
        search.construction_details.set_expanded(True)
        target = search.quick_fields['target']
        target.set_text('-3.000000000012345:1')
        selected = search.quick_choices['teeth'][1].get_selected()
        before = app.document.token, deepcopy(app.project_snapshot())
        for code, messages in self.languages(app):
            with self.subTest(language=code, control='target'):
                self.assertEqual(self.value(target), search.quick_rows['target'].get_first_child().get_text())
                self.assertEqual(self.value(target), messages['Target ratio'])
                self.assertEqual(target.get_text(), '-3.000000000012345:1')
            with self.subTest(language=code, control='tooth type'):
                control = search.quick_choices['teeth'][1]
                self.assertEqual(self.value(control), messages['Tooth type'])
                self.assertEqual(control.get_selected(), selected)
            if code == 'it':
                search.construction_details.set_expanded(False)
                search.rebuild_construction(app.design)
                rebuilt = search.quick_choices['teeth'][1]
                self.assertIsNot(rebuilt, control)
                with self.subTest(language=code, control='rebuilt'):
                    self.assertEqual(self.value(rebuilt), messages['Tooth type'])
                app.language.refresh()
            if code == 'zh-CN':
                search.construction_details.set_expanded(True)
                search.window.close()
                search.open(quick=True)
                target = search.quick_fields['target']
                with self.subTest(language=code, control='reopened'):
                    self.assertEqual(self.value(target), search.quick_rows['target'].get_first_child().get_text())
                    self.assertEqual(self.value(target), messages['Target ratio'])
        self.assertEqual((app.document.token, app.project_snapshot()), before)
        search.window.close()

    def test_full_parameter_and_step_names_with_precise_edits(self):
        app = self.launch()
        key = 'pinion_topping_mm'
        spin, step = app.inputs[key], app.tooth_tips.step_inputs[key]
        step.set_text('0.000000123456789')
        step.emit('activate')
        raw = '2.000000000012345'
        app.inputs['module'].set_text(raw)
        self.assertTrue(wait_until(lambda: not app.pending and app.design.values['module'] == float(raw)))
        before = app.document.token, deepcopy(app.project_snapshot()), spin.get_increments(), step.get_text()
        for code, messages in self.languages(app):
            title = messages['Stage 1 pinion topping removal [mm]']
            with self.subTest(language=code, control='full name'):
                self.assertEqual(self.value(app.inputs['module']), messages['Normal module [mm]'])
                self.assertEqual(self.value(spin), title)
            with self.subTest(language=code, control='step'):
                self.assertEqual(self.value(step), title + ' · ' + messages['Step size'])
            self.assertEqual(app.inputs['module'].get_text(), raw)
            self.assertEqual((app.document.token, app.project_snapshot(), spin.get_increments(), step.get_text()), before)
        count = len(spin._test_writes[Gtk.AccessibleProperty.LABEL])
        app.language.refresh()
        app.language.refresh()
        self.assertEqual(len(spin._test_writes[Gtk.AccessibleProperty.LABEL]), count)

    def test_f1_open_guide_and_rebuilt_trigger(self):
        app = self.launch()
        owner = app.parameter_help
        binding = owner.bindings['module']
        binding.control.grab_focus()
        self.assertTrue(binding.key_controllers[0].emit('key-pressed', Gdk.KEY_F1, 0, Gdk.ModifierType(0)))
        popup = owner.popover
        self.assertIsNotNone(popup)
        for code, messages in self.languages(app):
            owner.diagram_expander.set_expanded(True)
            with self.subTest(language=code, control='guide'):
                self.assertIs(owner.popover, popup)
                self.assertIs(owner.active, binding)
                self.assertEqual(self.value(owner.close_button), messages['Close parameter guide'])
            with self.subTest(language=code, control='diagram'):
                diagram = messages.get('Diagram: {message0}') or messages['Diagram: ']+'{message0}'
                self.assertEqual(self.value(owner.drawing), diagram.format(message0=messages['mn = tooth size']))
                self.assertIn(messages['Press F1 for illustrated help.'],
                              self.value(binding.control, Gtk.AccessibleProperty.DESCRIPTION))
            with self.subTest(language=code, control='trigger'):
                explain = messages.get('Explain {message0}') or messages['Explain']+' {message0}'
                self.assertEqual(self.value(binding.button), explain.format(message0=binding.label.get_text()))
            owner.diagram_expander.set_expanded(False)
        owner.close_button.emit('clicked')
        self.assertIsNone(owner.popover)
        app.language.choices['it'].set_active(True)
        app.make_fields()
        with self.subTest(control='rebuilt parameter and step'):
            self.assertEqual(self.value(app.inputs['module']), 'Modulo normale [mm]')
            self.assertEqual(self.value(app.tooth_tips.step_inputs['pinion_topping_mm']),
                             'Stadio 1 · Pignone · Asportazione topping [mm] · Incremento')
        app.language.refresh()
        rebuilt = owner.bindings['module']
        self.assertIsNot(rebuilt, binding)
        self.assertIn('Modulo', self.value(rebuilt.button))
        self.assertIn(rebuilt.label.get_text(), self.value(rebuilt.button))

    def test_stage_controls_and_positions_change_without_reordering_the_project(self):
        from test_stage_ui import project
        app = self.launch()
        app.language.choices['it'].set_active(True)
        app.load_config_data(project('planetary', 'parallel'))
        ui = app.stage_ui
        ui.select(0)
        roles = app.io_role_selectors['io_scheme']
        choices = {k: v.get_selected() for k, v in roles.items()}
        before = app.document.token, deepcopy(app.project_snapshot())
        ui.present()
        ui.arrange_button.emit('clicked')
        arranger = ui.arranger
        for code, messages in self.languages(app, ('it', 'zh-CN', 'en')):
            for role, name in (('input', 'Input'), ('fixed', 'Fixed member')):
                with self.subTest(language=code, control=role):
                    self.assertEqual(self.value(roles[role]), messages['Stage 1']+' '+messages[name])
            close = ui.manager.get_titlebar().get_child().get_last_child()
            fit = ui.workbench.axial.get_next_sibling()
            for widget, title in ((ui.toggle, 'Manage stages'), (ui.number_buttons[0], 'Stage 1'),
                                  (ui.workbench.slider, 'Angle (°)'), (close, 'Close dialog'),
                                  (fit, 'Fit model in the current orientation'),
                                  (fit.get_next_sibling(), 'Isometric view and fit')):
                with self.subTest(language=code, control=title):
                    self.assertEqual(self.value(widget), messages[title])
            with self.subTest(language=code, control='card'):
                self.assertIn(messages['Planetary gearbox'], self.value(arranger.cards[0]))
                self.assertIn('1', self.value(arranger.cards[0]))
            for gap, position in ((2, 2), (0, 1)):
                arranger.gaps[gap].emit('clicked')
                with self.subTest(language=code, position=position):
                    expected = messages['Move to position {arg0}'].format(arg0=position)
                    self.assertEqual(self.value(arranger.gaps[1]), expected)
            self.assertEqual({k: v.get_selected() for k, v in roles.items()}, choices)
            self.assertEqual((app.document.token, app.project_snapshot()), before)
        arranger.window.close()
        ui.manager.close()

    def test_settings_and_recovery_keep_paths_literal(self):
        app = self.launch()
        path = '/Wheel / Save / Wheel.json'
        app.workspace_preferences['mcp_workspace'] = path
        dialog = app.settings.present()
        field = app.settings.mcp_path
        for code, messages in self.languages(app):
            with self.subTest(language=code, control='workspace'):
                self.assertEqual(self.value(field), messages['MCP workspace'])
            with self.subTest(language=code, control='settings'):
                self.assertEqual(self.value(dialog.get_titlebar().get_child().get_last_child()), messages['Close dialog'])
            with self.subTest(language=code, control='path'):
                self.assertEqual((field.get_text(), field.get_tooltip_text()), (path, path))
            with self.subTest(language=code, control='preview'):
                self.assertEqual(self.value(app.explode_slider), messages['Explode'])
            with self.subTest(language=code, control='warning'):
                self.assertEqual(self.value(app.study.get_next_sibling()), messages['Close'])
        dialog.close()
        app.language.choices['it'].set_active(True)
        dialog = app.recovery_popup('Recovery', 'Wheel.json', [('Cancel', Gtk.ResponseType.CANCEL)], lambda _: None)
        for code, messages in self.languages(app, ('it', 'zh-CN', 'en')):
            with self.subTest(language=code, control='recovery'):
                self.assertEqual(self.value(dialog.get_titlebar().get_child().get_last_child()), messages['Close dialog'])
        dialog.close()

    def test_cad_actions_and_detail_follow_state_and_preserve_document_names(self):
        app = self.launch()
        name = 'Wheel · Save / Wheel.json'
        app.set_fusion_connection({'document': {'name': name}})
        status = app.cad_compact_status['fusion']
        button = app.cad_compact_buttons['fusion']
        for code, messages in self.languages(app):
            with self.subTest(language=code, control='action'):
                self.assertEqual(self.value(button), messages['Connected']+' Autodesk Fusion')
            with self.subTest(language=code, control='status'):
                self.assertEqual(button.get_child().get_text(), messages['Connected'])
                self.assertEqual(status.get_text(), messages['Connected · selected'])
            with self.subTest(language=code, control='setup'):
                self.assertEqual(self.value(app.cad_setup_button), messages['Setup & connection status'])
            with self.subTest(language=code, control='document'):
                detail = app.fusion_connection_label.get_text()
                self.assertEqual(detail, messages['● Connected']+' · '+name)
                self.assertEqual(self.value(status, Gtk.AccessibleProperty.DESCRIPTION), detail)
                self.assertEqual(status.get_tooltip_text(), detail)
            app.set_connection(True)
            with self.subTest(language=code, control='select'):
                self.assertEqual(self.value(button), messages['Select']+' Autodesk Fusion')
                self.assertEqual(self.value(app.cad_compact_buttons['solidcraft']), messages['Connected']+' SolidCraft')
                self.assertEqual(status.get_text(), messages['Connected'])
            app.set_fusion_connection({'document': None})
            with self.subTest(language=code, control='check'):
                self.assertEqual(self.value(button), messages['Check']+' Autodesk Fusion')
                self.assertIn(messages['no design document'], self.value(status, Gtk.AccessibleProperty.DESCRIPTION))
                self.assertEqual(status.get_text(), messages['Connected · no active document'])
            app.set_fusion_connection(None)
            with self.subTest(language=code, control='connect'):
                self.assertEqual(self.value(button), messages['Connect']+' Autodesk Fusion')
                self.assertEqual(status.get_text(), messages['Not connected'])
            app.fusion_connection_label.set_text('Wheel')
            with self.subTest(language=code, control='external detail'):
                self.assertEqual(self.value(status, Gtk.AccessibleProperty.DESCRIPTION), 'Wheel')
                self.assertEqual(status.get_tooltip_text(), 'Wheel')
            app.set_fusion_connection({'document': {'name': name}})
