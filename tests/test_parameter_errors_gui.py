# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Actual GTK fields, language changes, valid recovery and incomplete drafts."""
from copy import deepcopy
import unittest
from parameter_errors import ParameterError
import gui_workflow
import test_tooth_tips_gui as fixtures
from test_interference_gui import pump, wait_until


class ParameterErrorGuiTests(unittest.TestCase):
    setUpClass = fixtures.ToothTipGuiTests.__dict__['setUpClass']
    setUp = fixtures.ToothTipGuiTests.setUp
    close_apps = fixtures.ToothTipGuiTests.close_apps
    launch = fixtures.ToothTipGuiTests.launch
    load = fixtures.ToothTipGuiTests.load

    def settle(self, app):
        self.assertTrue(wait_until(lambda:not app.pending and not app._geometry_waiting and app.field_correction.request is None))

    def test_manual_width_button_below_error_and_undo(self):
        a = self.launch()
        self.load(a, 'cycloidal')
        self.settle(a)
        a.language.change('it')
        field = a.inputs['width']
        button = a.field_buttons['width']
        for raw, target in [('60','40'), ('-2','1')]:
            field.grab_focus()
            field.set_text(raw)
            self.assertTrue(wait_until(button.get_visible))
            self.assertEqual(field.get_text(), raw)
            self.assertIs(a.field_feedback['width'].get_next_sibling(), button)
            self.assertEqual(button.get_child().get_last_child().get_text(), 'Correggi')
            self.assertTrue(wait_until(lambda: button.get_tooltip_text() == 'Trova un valore compatibile con gli altri parametri.'))
            button.grab_focus()
            button.emit('clicked')
            self.settle(a)
            self.assertEqual(a.design.values['width'], int(target))
            self.assertFalse(button.get_visible())
            self.assertTrue(a.export_menu.get_sensitive())
        a.undo_project()
        self.settle(a)
        self.assertEqual(a.inputs['width'].get_text(), '-2')
        self.assertTrue(a.field_buttons['width'].get_visible())
        a.redo_project()
        self.settle(a)
        self.assertEqual(a.design.values['width'], 1)

    def test_cycloidal_radius_one_fix_validates_the_assembly_and_undo_restores_five(self):
        a = self.launch()
        self.load(a, 'cycloidal', {'radius':59})
        self.settle(a)
        self.assertEqual(a.design.analysis['ring_rollers']['carrier_diameter_mm'], 132)
        entry, feedback, button = a.inputs['radius'], a.field_feedback['radius'], a.field_buttons['radius']
        entry.grab_focus()
        entry.set_text('59')
        entry.delete_text(1,2)
        self.assertTrue(wait_until(button.get_visible))
        self.assertEqual(entry.get_text(),'5')
        self.assertEqual(feedback.get_text(),'Too small. Minimum: 10.')
        self.assertIs(feedback.get_next_sibling(),button)
        self.assertEqual(button.get_child().get_last_child().get_text(),'Fix')
        self.assertEqual(button.get_tooltip_text(),'Find a compatible value for this field.')
        self.assertFalse(any(b.get_visible() for k,b in a.field_buttons.items() if k!='radius'))
        button.grab_focus()
        button.emit('clicked')
        self.settle(a)
        self.assertEqual(entry.get_text(),'30.4')
        self.assertEqual(a.design.values['radius'],30.4)
        self.assertEqual(a.inputs['eccentric'].get_text(),'1.2')
        self.assertEqual(a.inputs['pins'].get_value_as_int(),16)
        self.assertFalse(feedback.get_visible())
        self.assertTrue(a.export_menu.get_sensitive())
        a.undo_project()
        self.settle(a)
        self.assertEqual(a.inputs['radius'].get_text(),'5')
        self.assertTrue(a.field_buttons['radius'].get_visible())
        a.redo_project()
        self.settle(a)
        self.assertEqual(a.design.values['radius'],30.4)

    def test_coupled_limits_appear_under_each_field_and_expire(self):
        a = self.launch()
        self.load(a, 'parallel')
        self.settle(a)
        pinion, wheel = a.field_buttons['pinion'], a.field_buttons['wheel']
        a.inputs['pinion'].set_text('80')
        self.assertTrue(wait_until(pinion.get_visible))
        self.assertEqual(a.field_feedback['pinion'].get_text(),'Too large. Maximum: 59.')
        self.assertEqual(a.field_feedback['wheel'].get_text(),'Too small. Minimum: 81.')
        self.assertTrue(wheel.get_visible())
        self.assertIs(a.field_feedback['wheel'].get_next_sibling(), wheel)
        a.inputs['pinion'].set_text('30')
        pinion.emit('clicked')
        self.settle(a)
        self.assertEqual(a.design.values['pinion'], 30)
        a.inputs['wheel'].set_text('7')
        self.assertTrue(wait_until(wheel.get_visible))
        self.assertEqual(a.field_feedback['wheel'].get_text(),'Too small. Minimum: 22.')
        wheel.emit('clicked')
        self.settle(a)
        self.assertEqual((a.design.values['wheel'], a.design.values['pinion']), (31, 30))
        a.inputs['pinion'].set_text('-')
        self.settle(a)
        self.assertFalse(pinion.get_visible())
        self.assertFalse(wheel.get_visible())

    def test_inline_limit_on_restored_invalid_draft(self):
        from gi.repository import Gtk
        a = self.launch()
        self.load(a,'cycloidal')
        a.inputs['radius'].set_text('5')
        self.assertTrue(wait_until(a.field_buttons['radius'].get_visible))
        saved = a.project_store.session.read_bytes()
        self.load(a,'parallel')
        self.settle(a)
        self.assertFalse(a.document.dirty)
        (a.project_store.session.parent/'test-recovery.json').write_bytes(saved)
        a.offer_recovery()
        self.assertIsNotNone(a.project_dialog)
        a.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.settle(a)
        button = a.field_buttons['radius']
        self.assertTrue(button.get_visible())
        button.emit('clicked')
        self.settle(a)
        self.assertEqual(a.inputs['radius'].get_text(),'30.4')
        self.assertTrue(a.export_menu.get_sensitive())

    def test_fix_with_an_independent_invalid_field_keeps_the_entire_draft(self):
        a = self.launch()
        self.load(a, 'cycloidal')
        a.inputs['width'].set_text('60')
        a.inputs['radius'].set_text('5')
        self.settle(a)
        button = a.field_buttons['radius']
        self.assertTrue(button.get_visible())
        token = a.document.token
        button.emit('clicked')
        self.settle(a)
        self.assertEqual(a.document.token, token)
        self.assertEqual((a.inputs['radius'].get_text(), a.inputs['width'].get_text()), ('5','60'))
        self.assertIn('Check the other invalid fields first.', a.field_feedback['radius'].get_text())
        self.assertFalse(a.export_menu.get_sensitive())

        self.load(a, 'parallel')
        a.inputs['bore'].set_text('50')
        a.inputs['wheel'].set_text('7')
        self.settle(a)
        a.language.change('it')
        token = a.document.token
        self.assertTrue(a.field_buttons['wheel'].get_visible())
        a.field_buttons['wheel'].emit('clicked')
        self.settle(a)
        self.assertEqual((a.inputs['wheel'].get_text(), a.inputs['bore'].get_text()), ('7','50'))
        self.assertEqual(a.document.token, token)
        feedback = a.field_feedback['wheel']
        self.assertTrue(wait_until(lambda: 'Nessun valore compatibile trovato per questo campo.' in feedback.get_text()))
        self.assertFalse(a.export_menu.get_sensitive())

    def test_late_correction_cannot_overwrite_a_newer_edit(self):
        from threading import Event
        from unittest.mock import patch
        a = self.launch()
        self.load(a, 'cycloidal')
        a.inputs['radius'].set_text('5')
        self.settle(a)
        started, release = Event(), Event()
        def delayed(**kwargs):
            started.set()
            release.wait(5)
            return '30.4'
        with patch('field_correction_ui.boundary', side_effect=delayed):
            try:
                a.field_buttons['radius'].emit('clicked')
                self.assertTrue(wait_until(started.is_set))
                a.inputs['radius'].set_text('45')
            finally:
                release.set()
            self.assertTrue(wait_until(lambda: a.field_correction.worker.thread is None))
        self.settle(a)
        self.assertEqual(a.design.values['radius'],45)

    def test_real_constraints_all_related_fields_and_valid_recovery(self):
        a = self.launch()
        for family,initial,key,bad,expected in [
            ('spur',{},'bore','80',{'bore','module','teeth'}),
            ('planetary',{},'sun','19',{'sun','planet','planets'}),
            ('planetary',dict(variant='two_stage'),'sun2','19',{'sun2','planet2','planets'}),
            ('cycloidal',{},'eccentric','3',{'eccentric','radius','pins'}),
            ('harmonic',{},'teeth','61',{'teeth'}),
            ('worm',{},'bore','30',{'bore','diameter','module'}),
        ]:
            with self.subTest(family=family,initial=initial):
                self.load(a,family,initial);self.settle(a)
                before=deepcopy(a.config());old=a.inputs[key].get_text();accepted=a.canvas.design
                a.inputs[key].set_text(bad);self.settle(a)
                self.assertFalse(a.export_menu.get_sensitive())
                self.assertIs(a.canvas.design,accepted)
                self.assertTrue(expected <= set(a.error_fields))
                if key=='sun2':self.assertNotIn('sun',a.error_fields)
                for field in expected:
                    self.assertTrue(a.inputs[field].has_css_class('field-error'),field)
                    self.assertTrue(a.field_feedback[field].get_visible(),field)
                identities=a.error_fields
                a.language.change('it');pump(.2)
                self.assertEqual(a.error_fields,identities)
                a.inputs[key].set_text(old);self.settle(a)
                self.assertTrue(a.export_menu.get_sensitive())
                self.assertEqual(a.config(),before)
                self.assertFalse(any(w.get_visible() for w in a.field_feedback.values()))
                a.language.change('en')

    def test_prose_independence_incomplete_draft_history_and_unknown_failure(self):
        a=self.launch();self.load(a,'spur');self.settle(a)
        for text in ('arbitrary message', 'eccentric bore: testo', '任意文字'):
            gui_workflow.show_parameter_error(a,ParameterError('test.rule',('width','module'),text))
            self.assertEqual(set(a.error_fields),{'width','module'})
            self.assertFalse(a.inputs['bore'].has_css_class('field-error'))
        gui_workflow.show_parameter_error(a,ValueError('bore: eccentric equally spaced'))
        self.assertEqual(a.error_fields,())
        self.assertTrue(a.parameter_error.get_visible())
        original=deepcopy(a.config())
        a.inputs['module'].set_text('-');self.settle(a)
        self.assertEqual(a.error_fields,('module',))
        self.assertEqual(a.inputs['module'].get_text(),'-')
        self.assertFalse(a.export_menu.get_sensitive())
        a.undo_project();self.settle(a)
        self.assertEqual(a.config(),original)
        self.assertTrue(a.export_menu.get_sensitive())
        a.redo_project();self.settle(a)
        self.assertEqual(a.inputs['module'].get_text(),'-')
        self.assertFalse(a.export_menu.get_sensitive())
        a.inputs['module'].set_text('2');self.settle(a)
        self.assertTrue(a.export_menu.get_sensitive())
        captured=[];a.canvas.capture_png(lambda data,error:captured.append((data,error)))
        self.assertTrue(wait_until(lambda:bool(captured)))
        self.assertIsNone(captured[0][1])
        self.assertTrue(captured[0][0].startswith(b'\x89PNG'))

    def test_concise_individual_limits_switch_language_without_editing_values(self):
        a=self.launch();self.load(a,'parallel');self.settle(a)
        a.inputs['pinion'].set_text('80');self.settle(a)
        self.assertEqual(a.field_feedback['pinion'].get_text(),'Too large. Maximum: 59.')
        self.assertEqual(a.field_feedback['wheel'].get_text(),'Too small. Minimum: 81.')
        a.language.change('it');pump(.2)
        self.assertEqual(a.field_feedback['pinion'].get_text(),'Troppo grande. Massimo: 59.')
        self.assertEqual(a.field_feedback['wheel'].get_text(),'Troppo piccolo. Minimo: 81.')
        captions = {'it': 'Correggi', 'es': 'Corregir', 'fr': 'Corriger', 'de': 'Korrigieren',
                    'pt': 'Corrigir', 'ru': 'Исправить', 'zh-CN': '修正', 'ta': 'சரிசெய்', 'en': 'Fix'}
        for language, caption in captions.items():
            with self.subTest(language=language):
                a.language.change(language)
                for key in ('pinion', 'wheel'):
                    self.assertEqual(a.field_buttons[key].get_child().get_last_child().get_text(), caption)
                self.assertEqual(a.inputs['pinion'].get_text(),'80')
        a.inputs['pinion'].set_text('20');self.settle(a)
        self.assertTrue(a.export_menu.get_sensitive())


if __name__=='__main__':unittest.main()
