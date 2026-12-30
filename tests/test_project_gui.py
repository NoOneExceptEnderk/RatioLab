# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Real GTK project transitions with temporary user data and no CAD connection."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gdk,Gio,GLib
import app as module
from geometry import generate,VARIANTS
from project_document import Store,Document,atomic_json


def pump(duration=.06):
    until=time.monotonic()+duration
    context=GLib.MainContext.default()
    while time.monotonic()<until:
        while context.pending():context.iteration(False)
        time.sleep(.003)


class ProjectGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('GTK display required')
        cls.temporary=TemporaryDirectory(prefix='ratiolab-project-tests-')
        cls.root=Path(cls.temporary.name)
        cls.environment=patch.dict(os.environ, dict(XDG_CONFIG_HOME=str(cls.root/'config'),XDG_DATA_HOME=str(cls.root/'data'),APPDATA=str(cls.root/'roaming'),LOCALAPPDATA=str(cls.root/'local')))
        cls.environment.start()
        cls.app=module.ReducerApp()
        cls.app.set_application_id(f'local.solidcraft.reducers.projecttests.p{os.getpid()}')
        cls.app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        cls.app.register(None);cls.app.activate();pump(.15)

    @classmethod
    def tearDownClass(cls):
        for win in cls.app.get_windows():win.destroy()
        cls.environment.stop();cls.temporary.cleanup()

    def setUp(self):
        a=self.app
        if a.project_dialog:
            a.project_dialog.emit('response',Gtk.ResponseType.CANCEL)
        a.home.hide()
        # This fixture shares a window but not documents or recovery files.
        for key, tab in list(a.tabs.by_id.items()):
            if tab is not a.tabs.active:
                tab.store.session.unlink(missing_ok=True)
                a.tabs.drop(key)
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=generate('helical').values))
        a.output_dir=self.root
        self.path=self.root/(self._testMethodName+' è con spazi.json')
        a.document.path=self.path
        a.update_document()
        pump(.02)

    def answer(self, code):
        dialog=self.app.project_dialog
        self.assertIsInstance(dialog,Gtk.Dialog)
        dialog.response(code)
        pump(.02)

    def test_home_motion_reentry_and_reduced_motion(self):
        a = self.app
        settings = a.win.get_settings()
        prop = 'gtk-enable-animations'
        self.addCleanup(settings.set_property, prop, settings.get_property(prop))
        self.addCleanup(a.home.hide)
        settings.set_property(prop, True)
        original = a.document.token, a.canvas.camera_state()
        a.home_button.emit('clicked')
        pump(.8)
        a.home.back.emit('clicked')
        self.assertTrue(a.home.page.get_mapped())
        self.assertFalse(a.home.page.get_can_target())
        a.home_button.emit('clicked')
        pump(.8)
        self.assertTrue(a.home.page.get_mapped())
        self.assertTrue(a.home.page.get_can_target())
        self.assertTrue(a.home.key_pressed(None, Gdk.KEY_Escape, 0, 0))
        pump(.5)
        self.assertFalse(a.home.page.get_visible())
        self.assertTrue(a.workspace_paned.is_sensitive())
        settings.set_property(prop, False)
        a.home_button.emit('clicked')
        self.assertEqual(a.home.page.get_opacity(), 1)
        a.home.back.emit('clicked')
        self.assertFalse(a.home.page.get_visible())
        self.assertEqual((a.document.token, a.canvas.camera_state()), original)

    def test_home_icons_do_not_require_the_desktop_icon_theme(self):
        a = self.app
        a.home_button.emit('clicked')
        try:
            pump()
            icons = [a.home_button.get_child()]
            icons.extend(button.get_child().get_first_child() for button in a.home.buttons.values())
            for icon in icons:
                self.assertIsInstance(icon, Gtk.DrawingArea)
                self.assertTrue(icon.get_mapped())
                self.assertEqual(icon.get_width(), icon.get_height())
                self.assertGreaterEqual(icon.get_width(), 14)
        finally:
            a.home.hide()

    def test_home_preserves_draft_while_opening_recent(self):
        a = self.app
        other = self.root/'recent-home.json'
        atomic_json(other, a.config())
        a.project_store.remember(other)
        a.inputs['module'].set_text('2.75')
        a.settle_project()
        document, canvas, token = a.document, a.canvas, a.document.token
        self.assertTrue(document.dirty)
        a.home_button.emit('clicked')
        pump()
        self.assertTrue(a.home.page.get_mapped())
        self.assertLess(a.home.projects[document.identity].get_height(), 180)
        self.assertIs(a.header_brand.get_next_sibling(), a.home_button)
        self.assertIs(a.home_button.get_next_sibling(), a.file_menu)
        a.home.back.emit('clicked')
        # Back plays the closing animation; hiding is not synchronous.
        from test_interference_gui import wait_until
        self.assertTrue(wait_until(lambda: not a.home.page.get_mapped()))
        self.assertFalse(a.home.page.get_mapped())
        self.assertIs(a.canvas, canvas)
        self.assertEqual(a.document.token, token)
        a.home_button.emit('clicked')
        a.home.recent[other].emit('clicked')
        self.assertIsNone(a.project_dialog)
        self.assertEqual(a.document.path, other)
        self.assertFalse(a.home.page.get_visible())
        self.assertIs(a.tabs.owner(other), a.tabs.active)
        self.assertIs(a.tabs.active.document, a.document)
        self.assertIs(a.tabs.active.store, a.project_store)
        self.assertIs(a.tabs.owner(self.path).document, document)
        a.home_button.emit('clicked')
        self.assertNotIn(other, a.home.recent)
        a.home.projects[document.identity].emit('clicked')
        self.assertIs(a.document, document)
        self.assertTrue(document.dirty)
        self.assertEqual(a.inputs['module'].get_text(), '2.75')
        a.home_button.emit('clicked')
        a.activate_action('new', None)
        self.assertFalse(a.home.page.get_visible())
        self.assertIsNone(a.document.path)

    def test_every_family_variant_opens_exactly_without_spontaneous_dirty_history(self):
        a=self.app
        for family in a.families:
            for variant in (list(VARIANTS.get(family,{})) or [None]):
                with self.subTest(family=family,variant=variant):
                    values=generate(family,{'variant':variant} if variant else {}).values
                    obj=dict(format='solidcraft-riduttori/1',family=family,parameters=values)
                    a.load_config_data(obj)
                    self.assertEqual(a.design.values,values)
                    self.assertEqual(a.config()['parameters'],values)
                    a.refresh();a.make_fields();a.project_changed()
                    self.assertFalse(a.document.dirty)
                    self.assertEqual(len(a.document.states),1)
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters={'input_rpm':1234.123456789123}))
        self.assertEqual(a.design.values['input_rpm'],1234.123456789123)
        self.assertEqual(a.config()['parameters']['input_rpm'],1234.123456789123)
        self.assertFalse(a.document.dirty)

    def test_tiny_values_roundtrip_initial_programmatic_and_derived_refresh(self):
        a=self.app
        for mode in ('manual','shaft'):
            with self.subTest(mode=mode):
                values=generate('helical',dict(input_torque=1e-30,bearing_mode=mode,fit='custom',seat_allowance=-1e-30)).values
                a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=values),self.path)
                self.assertEqual(float(a.inputs['input_torque'].get_text()),1e-30)
                self.assertEqual(a.config()['parameters'],values)
                for _ in range(2):a.refresh();a.project_changed()
                self.assertEqual(float(a.inputs['input_torque'].get_text()),1e-30)
                self.assertEqual(a.config()['parameters'],values)
                self.assertFalse(a.document.dirty)
                a.save_project()
                self.assertEqual(json.loads(self.path.read_text())['parameters'],values)

    def test_open_current_file_keeps_draft_until_explicit_save(self):
        a=self.app;a.save_project()
        a.inputs['module'].set_text('2.75')
        a.open_project_path(self.path)
        self.assertIsNone(a.project_dialog)
        self.assertTrue(a.document.dirty)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['module'],2)
        a.activate_action('save',None)
        self.assertEqual(a.config()['parameters']['module'],2.75)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['module'],2.75)
        self.assertFalse(a.document.dirty)

    def test_open_target_changed_while_prompt_open_is_revalidated(self):
        a=self.app;a.inputs['module'].set_text('2.75')
        target=self.root/'queued.json'
        target.write_text(json.dumps(dict(format='solidcraft-riduttori/1',family='spur',parameters={})))
        identity=a.document.identity
        a.activate_action('close',None)
        a.open_project_path(target)
        target.write_text('{corrupt')
        self.answer(Gtk.ResponseType.CANCEL)
        self.assertEqual(a.document.identity,identity)
        self.assertEqual(a.config()['parameters']['module'],2.75)
        self.assertTrue(a.document.dirty)
        pump(.15)
        self.assertIn('could not be loaded',a.status.get_text())

    def test_pending_derived_refresh_does_not_dirty_saved_checkpoint_or_add_history(self):
        a=self.app
        values=generate('helical',dict(bearing_mode='shaft',fit='custom')).values
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=values),self.path)
        a.inputs['shaft_allowance'].set_text('0.01')
        self.assertEqual(len(a.document.states),2)
        a.save_project()
        self.assertFalse(a.document.dirty)
        pump(.15);a.project_changed()
        self.assertFalse(a.document.dirty)
        self.assertEqual(len(a.document.states),2)
        self.assertEqual(float(a.inputs['bore'].get_text()),6.01)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['bore'],6.01)
        a.undo_project()
        self.assertEqual(a.config()['parameters']['bore'],6)
        a.redo_project();self.assertFalse(a.document.dirty)
        self.assertEqual(a.config()['parameters']['bore'],6.01)

    def test_save_normalizes_valid_width_edit_without_extra_undo_step(self):
        a=self.app
        values=generate('helical',dict(bearing_mode='gear')).values
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=values),self.path)
        self.assertEqual(a.config()['parameters']['width'],10)
        a.inputs['width'].set_text('2')
        self.assertTrue(a.save_project())
        self.assertEqual(a.config()['parameters']['width'],8)
        self.assertEqual(float(a.inputs['width'].get_text()),8)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['width'],8)
        self.assertFalse(a.document.dirty)
        pump(.15);a.project_changed();self.assertFalse(a.document.dirty)
        self.assertEqual(len(a.document.states),2)
        a.undo_project();self.assertEqual(a.config()['parameters']['width'],10)
        a.redo_project();self.assertEqual(a.config()['parameters']['width'],8)
        self.assertFalse(a.document.dirty)

    def test_immediate_undo_redo_grouping_invalid_input_and_clean_checkpoint(self):
        a=self.app
        a.inputs['module'].set_text('2.25')
        a.inputs['module'].set_text('2.5')
        self.assertEqual(len(a.document.states),2)
        self.assertTrue(a.document.dirty)
        a.undo_project()
        self.assertFalse(a.document.dirty)
        self.assertEqual(a.config()['parameters']['module'],2)
        a.redo_project()
        self.assertEqual(a.inputs['module'].get_text(),'2.5')
        a.save_project()
        self.assertFalse(a.document.dirty)
        a.inputs['module'].set_text('bad-')
        self.assertTrue(a.document.dirty)
        recovery=json.loads(a.project_store.session.read_text())
        self.assertEqual(recovery['snapshot']['raw']['helical']['module'],'bad-')
        a.save_project()
        self.assertTrue(a.document.dirty)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['module'],2.5)
        a.undo_project();self.assertFalse(a.document.dirty)
        a.redo_project();self.assertEqual(a.inputs['module'].get_text(),'bad-')
        a.undo_project();a.inputs['module'].set_text('2.75');a.redo_project()
        self.assertEqual(a.inputs['module'].get_text(),'2.75')

    def test_close_cancel_discard_save_paths(self):
        a=self.app
        a.new_project()
        a.activate_tab(a.tabs.owner(self.path).document.identity)
        a.inputs['module'].set_text('2.25')
        original=a.document.identity
        a.activate_action('close',None);self.answer(Gtk.ResponseType.CANCEL)
        self.assertEqual(a.document.identity,original)
        self.assertEqual(a.inputs['module'].get_text(),'2.25')
        a.activate_action('close',None);self.answer(Gtk.ResponseType.ACCEPT)
        self.assertEqual(json.loads(self.path.read_text())['parameters']['module'],2.25)
        self.assertEqual(a.family,'parallel');self.assertFalse(a.document.dirty)
        other=a.document
        a.inputs['module'].set_text('3.0')
        a.open_project_path(self.path)
        a.close_tab(other.identity);self.answer(Gtk.ResponseType.REJECT)
        self.assertEqual(a.family,'helical');self.assertFalse(a.document.dirty)
        self.assertEqual(a.document.path,self.path)
        self.assertIn(str(self.path),a.document_label.get_text())

    def test_focused_numeric_edit_settles_before_repeated_close_cancel_and_save(self):
        a=self.app
        for number in (2.25,2.5,2.75):
            with self.subTest(module=number):
                a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',
                                        parameters=generate('helical').values),self.path)
                identity=a.document.identity
                a.new_project()
                self.assertTrue(a.activate_tab(identity))
                a.win.present();a.inputs['module'].grab_focus();pump(.03)
                a.inputs['module'].set_text(str(number))
                a.activate_action('close',None);self.answer(Gtk.ResponseType.CANCEL)
                self.assertEqual(a.document.identity,identity)
                self.assertEqual(a.inputs['module'].get_value(),number)
                a.activate_action('close',None);self.answer(Gtk.ResponseType.ACCEPT)
                self.assertTrue(self.path.is_file(),
                    f'Save did not create {self.path}; status={a.status.get_text()!r}; '
                    f'token={a.document.token!r}; path={a.document.path!r}; '
                    f'dialog={a.project_dialog!r}')
                self.assertEqual(json.loads(self.path.read_text())['parameters']['module'],number)
                self.assertEqual(a.family,'parallel')
                self.assertFalse(a.document.dirty)

    def test_failed_save_during_close_keeps_document_and_old_file(self):
        a=self.app;a.save_project();before=self.path.read_bytes()
        a.inputs['module'].set_text('2.25');identity=a.document.identity
        a.activate_action('close',None)
        with patch('project_document.os.replace',side_effect=OSError('Injected disk failure')):
            self.answer(Gtk.ResponseType.ACCEPT)
        self.assertEqual(a.document.identity,identity)
        self.assertEqual(a.inputs['module'].get_text(),'2.25')
        self.assertTrue(a.document.dirty)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertIn('could not be saved',a.status.get_text())

    def test_load_errors_and_missing_recent_do_not_replace_dirty_document(self):
        a=self.app;a.inputs['module'].set_text('invalid')
        identity=a.document.identity
        target=self.root/'unreadable.json'
        for obj in ({'format':'unknown'}, {'format':'solidcraft-riduttori/1','family':'other','parameters':{}}, [], {'format':'solidcraft-riduttori/1','family':'helical','parameters':{'module':-1}}):
            target.write_text(json.dumps(obj))
            a.open_project_path(target)
            self.assertEqual(a.document.identity,identity)
            self.assertIsNone(a.project_dialog)
            self.assertIn('could not be loaded',a.status.get_text())
        a.project_store.remember(target)
        target.unlink();a.open_project_path(target)
        self.assertIn('could not be loaded',a.status.get_text())
        self.assertEqual(a.document.identity,identity)
        self.assertEqual(a.inputs['module'].get_text(),'invalid')
        self.assertTrue(a.document.dirty)

    def test_precision_legacy_keys_and_equivalent_numeric_formatting_stay_clean(self):
        a=self.app
        obj=dict(format='solidcraft-riduttori/1',family='helical',parameters=dict(module=1.23456789123,material='obsolete',production='old'))
        a.load_config_data(obj,self.path)
        self.assertEqual(a.design.values['module'],1.23456789123)
        self.assertEqual(a.config()['parameters']['module'],1.23456789123)
        a.inputs['teeth'].set_text(str(int(a.config()['parameters']['teeth']))+'.0')
        a.refresh();a.project_changed()
        self.assertFalse(a.document.dirty)
        a.save_project()
        saved=json.loads(self.path.read_text())
        self.assertEqual(saved['parameters']['module'],1.23456789123)
        self.assertNotIn('material',saved['parameters'])
        self.assertFalse(a.document.dirty)

    def test_full_precision_typed_values_survive_spin_update_and_speed_commit(self):
        a=self.app
        module=2.123456789123
        rpm=1234.123456789123
        a.inputs['module'].set_text(repr(module))
        before=len(a.document.states)
        a.inputs['module'].update()
        self.assertEqual(float(a.inputs['module'].get_text()),module)
        self.assertEqual(len(a.document.states),before)
        a.motion_speed_text.set_text(repr(rpm))
        a.motion_speed_text.emit('activate')
        self.assertEqual(float(a.motion_speed_text.get_text()),rpm)
        self.assertEqual(a.config()['parameters']['input_rpm'],rpm)
        a.save_project()
        obj=json.loads(self.path.read_text())
        self.assertEqual(obj['parameters']['module'],module)
        self.assertEqual(obj['parameters']['input_rpm'],rpm)
        a.load_config_data(obj,self.path)
        self.assertEqual(a.design.values['module'],module)
        self.assertEqual(a.config()['parameters']['input_rpm'],rpm)
        self.assertFalse(a.document.dirty)
        a.inputs['module'].spin(Gtk.SpinType.STEP_FORWARD,1)
        self.assertGreater(float(a.inputs['module'].get_text()),module)
        self.assertTrue(a.document.dirty)
        a.undo_project()
        self.assertEqual(a.config()['parameters']['module'],module)
        self.assertFalse(a.document.dirty)

    def test_automatic_decimal_limit_preserves_exact_values_history_and_save(self):
        a=self.app
        values=generate('helical',dict(module=1.23456789123,input_rpm=1234.123456789123,
                                      input_torque=1.234567891234e-20)).values
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=values),self.path)
        self.assertEqual(a.inputs['module'].get_text(),'1.234568')
        self.assertEqual(a.inputs['module'].get_value(),values['module'])
        self.assertEqual(a.motion_speed_text.get_text(),'1234.123457')
        self.assertEqual(a.inputs['input_torque'].get_text(),'1.234568e-20')
        for _ in range(2):
            a.inputs['module'].update()
            a.inputs['module'].emit('activate')
            self.assertEqual(a.inputs['module'].get_value(),values['module'])
            a.inputs['input_torque'].update()
            a.refresh();a.project_changed();a.make_fields()
            self.assertEqual(a.config()['parameters'],values)
            self.assertEqual(a.inputs['module'].get_text(),'1.234568')
            self.assertEqual(a.motion_speed_text.get_text(),'1234.123457')
            self.assertFalse(a.document.dirty)
            self.assertEqual(len(a.document.states),1)
        a.save_project()
        self.assertEqual(json.loads(self.path.read_text())['parameters'],values)
        a.load_config_data(json.loads(self.path.read_text()),self.path)
        self.assertEqual(a.config()['parameters'],values)
        self.assertEqual(a.inputs['module'].get_text(),'1.234568')
        self.assertFalse(a.document.dirty)
        a.inputs['module'].spin(Gtk.SpinType.STEP_FORWARD,.1)
        expected=values['module']+.1
        self.assertEqual(a.inputs['module'].get_value(),expected)
        self.assertEqual(a.config()['parameters']['module'],expected)
        self.assertEqual(a.inputs['module'].get_text(),'1.334568')
        self.assertTrue(a.document.dirty)
        a.undo_project()
        self.assertEqual(a.config()['parameters'],values)
        self.assertFalse(a.document.dirty)

    def test_committed_zeros_leave_all_explicit_significant_digits(self):
        a=self.app
        for key,typed,compact in (
                ('module','0002.34000','2.34'),
                ('module','0002.1234567890123456700','2.12345678901234567'),
                ('module','0002.34000e+000','2.34'),
                ('teeth','00030.000','30'),
                ('input_torque','0000.00000000001000','0.00000000001'),
                ('input_torque','0001.2345678901234500e-0020','1.23456789012345e-20')):
            with self.subTest(key=key,typed=typed):
                widget=a.inputs[key]
                widget.set_text(typed)
                self.assertEqual(widget.get_text(),typed)
                count=len(a.document.states)
                if key=='teeth':
                    widget.emit('activate')
                else:
                    widget.update()
                self.assertEqual(widget.get_text(),compact)
                self.assertEqual(a.config()['parameters'][key],float(typed))
                self.assertEqual(len(a.document.states),count)
                a.refresh()
                self.assertEqual(widget.get_text(),compact)
        typed='001234.12345678901234567000'
        a.motion_speed_text.set_text(typed)
        self.assertEqual(a.motion_speed_text.get_text(),typed)
        count=len(a.document.states)
        a.motion_speed_text.emit('activate')
        self.assertEqual(a.motion_speed_text.get_text(),'1234.12345678901234567')
        self.assertEqual(a.config()['parameters']['input_rpm'],float(typed))
        self.assertEqual(len(a.document.states),count)
        a.refresh();a.make_fields()
        self.assertEqual(a.motion_speed_text.get_text(),'1234.12345678901234567')
        a.save_project()
        self.assertEqual(json.loads(self.path.read_text())['parameters']['input_rpm'],float(typed))

    def test_spin_commit_without_binding_warning(self):
        import warnings
        from gui_workflow import numeric_snapshot_text, set_numeric_value
        a = self.app
        spin = a.inputs['module']
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always')
            spin.grab_focus()
            spin.set_text('2,750000000000000001')
            spin.update()
            self.assertEqual(numeric_snapshot_text(spin), '2.750000000000000001')
            self.assertEqual(spin.get_value(), 2.75)
            spin.set_text('-')
            a.inputs['width'].grab_focus()
            pump()
            self.assertEqual(spin.get_text(), '-')
            spin.set_text('2')
            spin.emit('activate')
            spin.spin(Gtk.SpinType.STEP_FORWARD, 1)
            self.assertGreater(float(numeric_snapshot_text(spin)), 2)
            set_numeric_value(spin, 2.123456789)
            spin.update()
            self.assertEqual(numeric_snapshot_text(spin), '2.123456789')
            teeth = a.inputs['teeth']
            teeth.set_text('30.5')
            teeth.update()
            self.assertEqual(teeth.get_text(), '30.5')
        self.assertFalse(any('g_value_get_double' in str(w.message) for w in seen))

    def test_committing_equivalent_zeros_stays_clean_and_incomplete_input_survives(self):
        a=self.app
        a.inputs['module'].set_text('0002.0000')
        count=len(a.document.states)
        a.inputs['module'].update()
        self.assertEqual(a.inputs['module'].get_text(),'2')
        self.assertFalse(a.document.dirty)
        self.assertEqual(len(a.document.states),count)
        for typed in ('-', '.', '2.', '1e', '1e-', 'bad', '999999', 'nan'):
            with self.subTest(typed=typed):
                a.inputs['module'].set_text(typed)
                a.inputs['module'].update()
                self.assertEqual(a.inputs['module'].get_text(),typed)
        a.inputs['teeth'].set_text('0030.5000')
        a.inputs['teeth'].update()
        self.assertEqual(a.inputs['teeth'].get_text(),'0030.5000')

    def test_focus_leave_compacts_numeric_entry_after_typing(self):
        a=self.app
        a.win.present();a.inputs['module'].grab_focus();pump(.04)
        a.inputs['module'].set_text('0002.50000')
        self.assertEqual(a.inputs['module'].get_text(),'0002.50000')
        a.inputs['width'].grab_focus();pump(.06)
        self.assertEqual(a.inputs['module'].get_text(),'2.5')
        a.motion_speed_text.grab_focus();pump(.04)
        a.motion_speed_text.set_text('001234.50000')
        self.assertEqual(a.motion_speed_text.get_text(),'001234.50000')
        a.inputs['module'].grab_focus();pump(.06)
        self.assertEqual(a.motion_speed_text.get_text(),'1234.5')

    def test_fractional_integer_is_not_rounded_and_failed_rebuild_rolls_back(self):
        a=self.app
        retired=a.inputs['teeth']
        a.inputs['teeth'].set_text('30.5');a.inputs['teeth'].update()
        self.assertEqual(a.inputs['teeth'].get_text(),'30.5')
        self.assertFalse(a.refresh())
        self.assertTrue(a.document.dirty)
        identity=a.document.identity
        snapshot=a.project_snapshot()
        target=self.root/'rebuild.json'
        target.write_text(json.dumps(dict(format='solidcraft-riduttori/1',family='spur',parameters=generate('spur').values)))
        original=a.make_fields
        first=True
        def fail_once():
            nonlocal first
            if first:
                first=False
                raise ValueError('Injected rebuild failure')
            return original()
        with patch.object(a,'make_fields',side_effect=fail_once):
            a.open_project_path(target)
        self.assertIsNone(a.tabs.owner(target))
        self.assertEqual(a.document.identity,identity)
        self.assertEqual(a.project_snapshot(),snapshot)
        self.assertFalse(a.building)
        self.assertFalse(a.project_restoring)
        self.assertTrue(a.document.dirty)
        # A spin can finish its focus transfer after rollback rebuilt the form.
        self.assertIsNot(a.inputs['teeth'],retired)
        retired.emit('value-changed')
        self.assertFalse(a.pending)
        self.assertIn('Injected rebuild failure',a.status.get_text())

    def test_options_family_and_variant_preserve_invalid_text_and_history(self):
        a=self.app
        a.inputs['module'].set_text('unfinished')
        a.rebuild_options({'bearing_mode':'shaft'})
        self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        a.undo_project()
        self.assertEqual(a.option_values['bearing_mode'],'manual')
        self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        a.redo_project()
        self.assertEqual(a.option_values['bearing_mode'],'shaft')
        a.selector.set_selected(list(a.families).index('cycloidal'))
        self.assertEqual(a.family,'cycloidal')
        a.undo_project()
        self.assertEqual(a.family,'helical')
        self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        a.redo_project()
        a.variant_selector.set_selected(list(VARIANTS['cycloidal']).index('dual'))
        self.assertEqual(a.config()['parameters']['variant'],'dual')
        a.undo_project()
        self.assertEqual(a.config()['parameters']['variant'],'single')

    def test_motion_edit_is_recoverable_before_activation_and_animation_does_not_add_history(self):
        from test_interference_gui import wait_until
        a=self.app
        a.motion_speed_text.set_text('incomplete')
        self.assertTrue(a.document.dirty)
        self.assertEqual(json.loads(a.project_store.session.read_text())['snapshot']['raw']['helical']['input_rpm'],'incomplete')
        a.undo_project();self.assertFalse(a.document.dirty)
        count=len(a.document.states)
        serial, phase = a.canvas.render_serial, a.canvas.motion_phase
        start = time.monotonic()
        a.canvas.set_motion_playing(True)
        try:
            # The next frame can already be pending after each software
            # render. Check progress between events instead of waiting for idle.
            self.assertTrue(wait_until(lambda: time.monotonic() - start >= .12
                                       and a.canvas.render_serial >= serial + 3
                                       and a.canvas.motion_phase != phase))
        finally:
            a.canvas.set_motion_playing(False)
        self.assertEqual(len(a.document.states),count)
        self.assertFalse(a.document.dirty)

    def test_history_shortcut_action_from_focused_numeric_entry(self):
        a=self.app
        a.inputs['module'].grab_focus()
        self.assertFalse(a.inputs['module'].get_enable_undo())
        self.assertFalse(a.motion_speed_text.get_enable_undo())
        a.inputs['module'].set_text('2.25')
        self.assertTrue(a.document.dirty)
        action=a.history_shortcuts[0].get_action()
        self.assertTrue(action.activate(Gtk.ShortcutActionFlags.EXCLUSIVE,a.inputs['module'],None))
        self.assertFalse(a.document.dirty)
        action=a.history_shortcuts[1].get_action()
        self.assertTrue(action.activate(Gtk.ShortcutActionFlags.EXCLUSIVE,a.inputs['module'],None))
        self.assertTrue(a.document.dirty)
        self.assertEqual(a.inputs['module'].get_text(),'2.25')

    def test_stale_dialog_answers_and_no_local_paths_do_not_replace_or_save(self):
        a=self.app
        a.document.path=None
        a.inputs['module'].set_text('2.25')
        a.save_as_dialog();pump(.2);dialog=a.project_dialog
        a.inputs['module'].set_text('2.5')
        # A real native chooser can be cancelled without selecting a path.
        dialog.emit('response',Gtk.ResponseType.CANCEL)
        self.assertIsNone(a.document.path)
        self.assertTrue(a.document.dirty)
        a.load_dialog();pump(.2);dialog=a.project_dialog
        dialog.emit('response',Gtk.ResponseType.ACCEPT)
        self.assertEqual(a.inputs['module'].get_text(),'2.5')
        a.activate_action('close',None);a.inputs['module'].set_text('2.75')
        self.answer(Gtk.ResponseType.REJECT)
        self.assertEqual(a.family,'helical')
        self.assertEqual(a.inputs['module'].get_text(),'2.75')

    def test_busy_close_and_shortcuts_keep_the_document(self):
        a=self.app;a.inputs['module'].set_text('2.25')
        a.busy=True
        self.assertTrue(a.close_project())
        a.activate_action('new',None);a.activate_action('close',None);a.activate_action('save',None)
        self.assertIsNone(a.project_dialog)
        self.assertTrue(a.win.get_visible())
        self.assertTrue(a.document.dirty)
        a.busy=False
        a.close_project();self.answer(Gtk.ResponseType.CANCEL)
        self.assertTrue(a.win.get_visible());self.assertTrue(a.document.dirty)

    def test_recovery_choice_restores_invalid_edits_and_retains_corrupt_records(self):
        a=self.app
        old=Store(self.root/'old-session')
        previous=Document(a.project_snapshot(),self.path)
        damaged=previous.current;damaged['raw']['helical']['module']='unfinished'
        previous.record(damaged);old.checkpoint(previous)
        destination=a.project_store.folder/'recovery'/'previous-session.json'
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(old.session.read_bytes())
        a.offer_recovery();self.answer(Gtk.ResponseType.CANCEL)
        self.assertTrue(destination.exists());self.assertFalse(a.document.dirty)
        a.offer_recovery();self.answer(Gtk.ResponseType.ACCEPT)
        self.assertFalse(destination.exists())
        self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        self.assertTrue(a.document.dirty)
        self.assertTrue(a.project_store.session.exists())
        a.undo_project();self.assertFalse(a.document.dirty)
        a.redo_project();self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters=generate('helical').values))
        destination.write_text('{corrupt')
        a.offer_recovery();self.answer(Gtk.ResponseType.CANCEL)
        self.assertTrue(destination.exists())
        a.offer_recovery();self.answer(Gtk.ResponseType.REJECT)
        self.assertFalse(destination.exists())
        self.assertFalse(a.document.dirty)

    def test_recovery_popup_close_controls_preserve_record_and_document(self):
        a=self.app
        previous=Document(a.project_snapshot(),self.path)
        changed=previous.current;changed['raw']['helical']['module']='unfinished'
        previous.record(changed)
        path=a.project_store.folder/'recovery'/'popup-close.json'
        atomic_json(path,previous.recovery())
        source=path.read_bytes();snapshot=a.project_snapshot();token=a.document.token
        for action in ('button','escape','window'):
            with self.subTest(action=action):
                a.offer_recovery();dialog=a.project_dialog;pump(.08)
                self.assertIsInstance(dialog,Gtk.Dialog)
                self.assertNotIsInstance(dialog,Gtk.MessageDialog)
                self.assertTrue(dialog.get_modal())
                self.assertIs(dialog.get_transient_for(),a.win)
                if action=='button':
                    dialog.get_titlebar().get_child().get_last_child().emit('clicked')
                elif action=='escape':
                    controllers=dialog.observe_controllers()
                    keys=next(controllers.get_item(i) for i in range(controllers.get_n_items())
                              if isinstance(controllers.get_item(i),Gtk.EventControllerKey))
                    self.assertTrue(keys.emit('key-pressed',Gdk.KEY_Escape,0,Gdk.ModifierType(0)))
                else:
                    dialog.close()
                pump(.03)
                self.assertIsNone(a.project_dialog)
                self.assertEqual(path.read_bytes(),source)
                self.assertEqual(a.project_snapshot(),snapshot)
                self.assertEqual(a.document.token,token)
        path.unlink()

    def test_recovery_popup_preserves_decimal_sources_through_restore_and_history(self):
        from precise_numbers import SOURCE_KEY, attach, from_text
        a=self.app
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='helical',parameters={
            'module':from_text('2.00000000000000000001'),
            'input_rpm':from_text('1500.00000000000000000001')}),self.path)
        previous=Document(a.project_snapshot(),self.path)
        changed=previous.current
        attach(changed['values']['helical'],'module',from_text('2.00000000000000000002'))
        changed['raw']['helical']['module']='2.00000000000000000002'
        changed['values']['spur']=generate('spur').values
        changed['raw']['spur']={'module':'unfinished'}
        previous.record(changed)
        path=a.project_store.folder/'recovery'/'precise-popup.json'
        atomic_json(path,previous.recovery())
        # Simulate the next launch: the recovered file has no live owner.
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='parallel',parameters={}))
        a.offer_recovery()
        self.assertIsInstance(a.project_dialog,Gtk.Dialog)
        self.assertNotIsInstance(a.project_dialog,Gtk.MessageDialog)
        self.answer(Gtk.ResponseType.ACCEPT)
        self.assertFalse(path.exists())
        self.assertEqual(a.document.path,self.path)
        expected=json.loads(json.dumps(a.config()['parameters']))
        self.assertEqual(expected[SOURCE_KEY]['module'],'2.00000000000000000002')
        self.assertEqual(expected[SOURCE_KEY]['input_rpm'],'1500.00000000000000000001')
        for _ in range(2):
            a.undo_project();pump()
            self.assertEqual(a.config()['parameters'][SOURCE_KEY]['module'],'2.00000000000000000001')
            a.redo_project();pump()
            self.assertEqual(a.config()['parameters'],expected)
            self.assertEqual(a.raw_edits['spur'],{'module':'unfinished'})
        self.assertTrue(a.save_project(path=self.path))
        saved=json.loads(self.path.read_text())
        self.assertEqual(saved['parameters'],expected)
        a.load_config_data(saved,self.path)
        self.assertEqual(a.config()['parameters'],expected)
        self.assertFalse(a.document.dirty)

    def test_recovery_popup_wraps_localized_actions_at_large_text_size(self):
        a=self.app
        def descendants(widget):
            yield widget
            child=widget.get_first_child()
            while child:
                yield from descendants(child);child=child.get_next_sibling()
        try:
            for language,scale in (('en',0),('it',2),('ta',2)):
                a.language.change(language);a.text_size.set_selected(scale)
                popup=a.recovery_popup('Recover an unsaved design',
                    'Untitled project\nIncomplete numeric edits are included.',
                    [('Keep for later',Gtk.ResponseType.CANCEL),
                     ('Discard recovery',Gtk.ResponseType.REJECT),
                     ('Restore',Gtk.ResponseType.ACCEPT)],lambda _:None)
                a.language.refresh();pump(.16)
                from ui_language import translate
                labels=[w.get_label() for w in descendants(popup.get_content_area()) if isinstance(w,Gtk.Label)]
                self.assertIn(translate('\nIncomplete numeric edits are included.',language).lstrip('\n'),labels)
                buttons=[w for w in descendants(popup.get_content_area()) if isinstance(w,Gtk.Button)]
                self.assertEqual(len(buttons),3)
                for button in buttons:
                    ok,bounds=button.compute_bounds(popup)
                    self.assertTrue(ok)
                    self.assertGreater(button.get_width(),0)
                    self.assertGreaterEqual(bounds.get_x(),0)
                    self.assertLessEqual(bounds.get_x()+bounds.get_width(),popup.get_width())
                    self.assertLessEqual(bounds.get_y()+bounds.get_height(),popup.get_height())
                popup.response(Gtk.ResponseType.CANCEL);pump(.02)
        finally:
            if a.project_dialog:a.project_dialog.response(Gtk.ResponseType.CANCEL)
            a.language.change('en');a.text_size.set_selected(0)

    def test_save_as_stale_answer_and_missing_local_path_are_safe(self):
        a=self.app
        a.inputs['module'].set_text('2.25')
        a.save_as_dialog();pump(.15);dialog=a.project_dialog
        a.inputs['module'].set_text('2.5')
        with patch.object(dialog,'get_file',return_value=Gio.File.new_for_path(str(self.path))):
            dialog.emit('response',Gtk.ResponseType.ACCEPT)
        pump(.1)
        self.assertFalse(self.path.exists())
        self.assertTrue(a.document.dirty)
        self.assertEqual(a.inputs['module'].get_text(),'2.5')
        a.save_as_dialog();pump(.15);dialog=a.project_dialog
        with patch.object(dialog,'get_file',return_value=None):
            dialog.emit('response',Gtk.ResponseType.ACCEPT)
        pump(.1)
        self.assertTrue(a.document.dirty)
        self.assertFalse(self.path.exists())

    def test_recovery_filesystem_failure_keeps_visible_edits_and_source_record(self):
        a=self.app
        with patch('project_document.os.replace',side_effect=OSError('Recovery volume full')):
            a.inputs['module'].set_text('unfinished')
        self.assertTrue(a.document.dirty)
        self.assertEqual(a.inputs['module'].get_text(),'unfinished')
        self.assertIn('Recovery unavailable',a.document_label.get_text())
        self.assertEqual(a.recovery_error,'Recovery volume full')
        a.undo_project()
        old=Store(self.root/'restore-failure')
        previous=Document(a.project_snapshot(),self.path)
        damaged=previous.current;damaged['raw']['helical']['module']='invalid'
        previous.record(damaged);old.checkpoint(previous)
        destination=a.project_store.folder/'recovery'/'restore-failure.json'
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(old.session.read_bytes())
        a.offer_recovery()
        with patch('project_document.os.replace',side_effect=OSError('disk full')):
            self.answer(Gtk.ResponseType.ACCEPT)
        self.assertTrue(destination.exists())
        self.assertFalse(a.document.dirty)
        self.assertEqual(a.config()['parameters']['module'],2)
        destination.unlink()

    def test_zz_real_window_close_save_discard_and_cancel(self):
        for index, code in enumerate((Gtk.ResponseType.CANCEL,Gtk.ResponseType.ACCEPT,Gtk.ResponseType.REJECT)):
            other=module.ReducerApp()
            other.set_application_id(f'local.solidcraft.reducers.closetests.p{os.getpid()}.n{index}')
            other.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
            other.register(None);other.activate();pump(.08)
            target=self.root/f'close-{index}.json'
            other.document.path=target
            other.inputs['module'].set_text('2.25')
            other.win.close();pump(.02)
            self.assertTrue(other.win.get_visible())
            self.assertIsInstance(other.project_dialog,Gtk.Dialog)
            self.assertIn(target.name,other.project_dialog.get_title())
            other.project_dialog.response(code);pump(.04)
            if code==Gtk.ResponseType.CANCEL:
                self.assertTrue(other.win.get_visible())
                self.assertTrue(other.document.dirty)
                other.win.close();other.project_dialog.response(Gtk.ResponseType.REJECT);pump(.02)
            else:
                self.assertFalse(other.win.get_visible())
            self.assertEqual(target.exists(),code==Gtk.ResponseType.ACCEPT)
            self.assertFalse(other.project_store.session.exists())
            self.assertFalse(other.project_alive)


if __name__=='__main__':unittest.main()
