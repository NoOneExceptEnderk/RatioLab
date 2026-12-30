# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Native GTK lifecycle checks; all network, package and launch operations injected."""
import json
import itertools
import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk, Gdk
import language_ui
import ui_language
import update_ui
import updates
from project_ui import ProjectActions
from project_document import Document
from project_tabs import Tabs
from test_update_ui import pump
from test_updates import release, asset


_app_ids=itertools.count()


class ProjectApp(ProjectActions, Gtk.Application):
    """Real document protection/save/finish logic with a small native window."""
    def __init__(self,folder):
        super().__init__(application_id=f'local.ratiolab.updateflow.p{os.getpid()}.t{next(_app_ids)}',flags=0)
        self.register(None)
        self.win=Gtk.ApplicationWindow(application=self)
        self.win.set_child(Gtk.Label(label='Temporary update-flow test document'))
        self.header=Gtk.HeaderBar();self.win.set_titlebar(self.header)
        self.win.connect('close-request',self.close_project)
        self.project_alive=True;self.project_dialog=None;self.busy=False;self.messages=[]
        self.language=SimpleNamespace(language='en')
        self.document=Document({'edit':0},folder/'project.json')
        self.document.record({'edit':1})
        self.tabs=Tabs(folder)
        self.tabs.add(self.document)
        self.project_store=self.tabs.select(self.document.identity).store
        self.project_store.checkpoint(self.document)
        self.quit_calls=0;self.settled=0;self.close_calls=0
        self.win.present()
        self.win.connect('unrealize',lambda *_:setattr(self,'project_alive',False))
    def settle_project(self):self.settled+=1
    def project_changed(self):pass
    def activate_tab(self,key,**kwargs):
        tab=self.tabs.select(key)
        self.document,self.project_store=tab.document,tab.store
        return True
    def status_text(self,message):self.messages.append(message)
    def config(self):return {'saved':self.document.current}
    def update_document(self):self.project_store.checkpoint(self.document)
    def remember_project(self,path):pass
    def quit(self):self.quit_calls+=1
    def finish_close_project(self,before_close=None):
        self.close_calls+=1
        return super().finish_close_project(before_close=before_close)


class FakeDownload:
    def __init__(self):self.cleaned=0
    def cleanup(self):self.cleaned+=1


class FakePrepared:
    def __init__(self,installation,folder,fail=False):
        self.installation=installation;self.directory=folder;self.package=folder/'package.run'
        self.action_label='Close, install and restart' if installation.requires_exit else 'Open package installer'
        self.command='';self.log_path=folder/'install.log';self.result_path=folder/'result.json'
        self.launched=0;self.cancelled=0;self.fail=fail
        self.helper_status='ready'
    def status(self):return self.helper_status
    def launch(self):
        if self.fail:raise OSError('injected launch failure')
        self.launched+=1
    def cancel(self):self.cancelled+=1


class UpdateLabelTests(unittest.TestCase):
    """Keep arbitrary data out of translation, even when it resembles a UI message."""

    translations = {
        'Update helper stopped: {message0}. Choose Update now to prepare a fresh package. Log: {arg1} Result: {arg2}':
            ('Interrotto: {message0}. Registro: {arg1} Esito: {arg2}', '停止：{message0}。结果：{arg2} 日志：{arg1}'),
        'checksum-mismatch': ('checksum errato', '校验和不匹配'),
        'status unavailable: {arg0}': ('stato non disponibile: {arg0}', '状态未知：{arg0}'),
        'Could not start the update: {message0} Log: {arg1}': ('Avvio: {message0} Registro: {arg1}', '启动：{message0} 日志：{arg1}'),
        'Could not close for update: {message0} Log: {arg1}': ('Chiusura: {message0} Registro: {arg1}', '关闭：{message0} 日志：{arg1}'),
        'Could not open this item: {message0}\nCopy this address:\n{arg1}':
            ('Apertura: {message0}\nCopia:\n{arg1}', '打开：{message0}\n复制：\n{arg1}'),
        'Could not check for updates: {message0}. You can retry with Check now.':
            ('Verifica: {message0}. Riprova.', '检查：{message0}。请重试。'),
        'Update preparation failed: {message0}': ('Preparazione: {message0}', '准备：{message0}'),
        'Could not clean the download cache: {message0}': ('Pulizia: {message0}', '清理：{message0}'),
        'Verified package ready. {arg0}': ('Pronto: «{arg0}»', '已就绪：「{arg0}」'),
    }
    detail = '/tmp/A Log: {arg1} · Gear / Wheel\nWheel\nGear · {message0}  '

    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('A native GTK display is required')
        for clear in (ui_language.translate.cache_clear, ui_language._templates.cache_clear):
            clear()
            cls.addClassCleanup(clear)
        for index, code in enumerate(('it', 'zh-CN')):
            table = ui_language.catalog()['translations'][code]
            fixture = patch.dict(table, {key: pair[index] for key, pair in cls.translations.items()})
            fixture.start()
            cls.addClassCleanup(fixture.stop)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        prefs = SimpleNamespace(automatic=False, state={}, save=lambda: True, visible=lambda *_: False)
        for guard in (patch.object(Path, 'home', return_value=home),
                      patch.object(update_ui.app_paths, 'config_dir', return_value=home),
                      patch.object(update_ui.app_paths, 'save_preferences'),
                      patch.object(update_ui.app_paths, 'resource_path', side_effect=FileNotFoundError),
                      patch.object(updates, 'Preferences', return_value=prefs)):
            guard.start()
            self.addCleanup(guard.stop)
        app = self.app = Gtk.Application(application_id=f'local.ratiolab.labels.p{os.getpid()}.t{next(_app_ids)}')
        app.register(None)
        app.win = Gtk.ApplicationWindow(application=app)
        self.addCleanup(app.win.destroy)
        app.BASE = home
        app.language_popover = Gtk.Popover()
        app.workspace_preferences = {'language': 'en'}
        app.navigation_cube = app.gear_measurement = SimpleNamespace(refresh_language=lambda *_: None)
        app.language = language_ui.Controller(app)
        self.addCleanup(app.language.stop)
        self.controller = update_ui.Controller(app, lambda *_: None, fetch=self.fail, launch=self.fail,
            detect=self.fail, download=self.fail, prepare=self.fail, cache=home)
        self.addCleanup(self.controller.close)
        self.controller.show()
        self.prepared = FakePrepared(SimpleNamespace(requires_exit=False), PurePosixPath('/tmp/fixture'))

    def check_label(self, label, english, italian, chinese, *, job=False):
        self.assertTrue(label.get_selectable())
        self.assertTrue(label.get_visible())
        for code, expected in (('en', english), ('it', italian), ('zh-CN', chinese), ('en', english)):
            self.app.language.choices[code].set_active(True)
            self.app.language.refresh()
            with self.subTest(language=code):
                if job:
                    self.assertEqual(self.controller.job_status, english)
                self.assertEqual(label.get_text(), expected)

    def check_job(self, *expected):
        self.check_label(self.controller.job_box.get_first_child(), *expected, job=True)

    def monitor(self):
        c = self.controller
        c.prepared = self.prepared
        c._monitor(c.prepared, c.job_serial, c.release)
        pump(lambda: c.prepared is None)
        self.assertEqual(c.helper_timer, 0)
        self.assertFalse(c.install_pending)

    def test_helper_result_and_log_paths_are_independent_of_status(self):
        for name in ('ordinary', 'A Result: Wheel', 'Gear · {arg2}\nWheel  '):
            with self.subTest(name=name):
                folder = PurePosixPath('/tmp', name, 'ratiolab/updates/install-handoffs/ratiolab-install-abcdefgh')
                log = self.prepared.log_path = folder/'helper.log'
                result = self.prepared.result_path = folder/'result'
                self.prepared.helper_status = 'checksum-mismatch'
                self.monitor()
                self.check_job(f'Update helper stopped: checksum-mismatch. Choose Update now to prepare a fresh package. Log: {log} Result: {result}',
                               f'Interrotto: checksum errato. Registro: {log} Esito: {result}',
                               f'停止：校验和不匹配。结果：{result} 日志：{log}')

    def test_status_read_error_is_literal_and_does_not_survive_retry(self):
        c = self.controller
        log, result = self.prepared.log_path, self.prepared.result_path
        with patch.object(self.prepared, 'status', side_effect=OSError(self.detail)):
            self.monitor()
        self.check_job(f'Update helper stopped: status unavailable: {self.detail}. Choose Update now to prepare a fresh package. Log: {log} Result: {result}',
                       f'Interrotto: stato non disponibile: {self.detail}. Registro: {log} Esito: {result}',
                       f'停止：状态未知：{self.detail}。结果：{result} 日志：{log}')
        c.cancel_download()
        self.app.language.choices['it'].set_active(True)
        self.assertEqual(c.job_box.get_first_child().get_text(), ui_language.catalog()['translations']['it'][
            'Update cancelled. You can prepare a fresh package.'])
        c.window.destroy()
        c.show()
        self.assertIsNone(c.job_box.get_first_child())
        self.prepared.helper_status = 'opened'
        self.monitor()
        self.app.language.refresh()
        self.assertEqual(c.job_box.get_first_child().get_text(), ui_language.catalog()['translations']['it'][
            'Package opened. Follow the system installer to complete the update.'])

    def test_launch_and_close_errors_do_not_supply_the_log_separator(self):
        self.app.protect_all = lambda accepted, **_: accepted()
        self.app.finish_close_project = lambda before_close: before_close()
        for close, en, it, zh in ((False, 'start the update', 'Avvio', '启动'), (True, 'close for update', 'Chiusura', '关闭')):
            for failure in (FileExistsError(17, 'File exists', '/tmp/ordinary/armed'),
                            FileExistsError(17, 'File exists', '/tmp/A Log: Wheel/armed'),
                            FileExistsError('/tmp/A\nWheel'), OSError(self.detail)):
                with self.subTest(close=close, failure=failure):
                    self.prepared.installation.requires_exit = close
                    self.controller.prepared = self.prepared
                    with patch.object(self.prepared, 'launch', side_effect=failure):
                        self.controller.install()
                    self.assertIsNone(self.controller.prepared)
                    log = self.prepared.log_path
                    self.check_job(f'Could not {en}: {failure} Log: {log}', f'{it}: {failure} Registro: {log}',
                                   f'{zh}：{failure} 日志：{log}')

    def test_missing_close_guard_is_a_local_message(self):
        self.prepared.installation.requires_exit = True
        self.controller.prepared = self.prepared
        self.controller.install()
        message = 'This window cannot safely close the current project.'
        log = self.prepared.log_path
        tables = ui_language.catalog()['translations']
        self.check_job(f'Could not start the update: {message} Log: {log}',
                       f"Avvio: {tables['it'][message]} Registro: {log}", f"启动：{tables['zh-CN'][message]} 日志：{log}")

    def test_inline_open_error_and_copy_address_are_separate(self):
        c = self.controller
        error = c.window.get_child().get_last_child().get_prev_sibling()
        address = 'file:///tmp/Wheel%20Log%3A%20Gear/helper.log'
        self.app.language.refresh()
        for detail in ('No handler', 'Wheel', self.detail + '\nCopy this address:\nWheel'):
            with patch.object(c, 'launch', side_effect=OSError(detail)):
                c._open(address, error)
            self.check_label(error, f'Could not open this item: {detail}\nCopy this address:\n{address}',
                             f'Apertura: {detail}\nCopia:\n{address}', f'打开：{detail}\n复制：\n{address}')

    def test_check_error_does_not_translate_external_lines(self):
        c = self.controller
        with patch.object(updates, 'disabled_reason', return_value=''), \
             patch.object(c, 'detect', side_effect=OSError(self.detail)):
            c.check(manual=True)
            pump(lambda: not c.inflight)
        self.check_label(c.status_label, f'Could not check for updates: {self.detail}. You can retry with Check now.',
                         f'Verifica: {self.detail}. Riprova.', f'检查：{self.detail}。请重试。')
        c._complete(c.serial, None, None, updates.DAY, '', '')
        self.app.language.choices['it'].set_active(True)
        self.assertEqual(c.status_label.get_text(), ui_language.catalog()['translations']['it']['You are up to date.'])

    def prepare_failure(self, failure, *, cleanup=False):
        c = self.controller
        c.release = updates.Release('1.0.0', 'fixture', '', 'fixture', 'fixture.run', 10, 'fixture')
        c.installation = SimpleNamespace(can_install=True, package_format='.run', explanation='Fixture')
        c.show()
        with patch.object(c, 'download', return_value=FakeDownload()), \
             patch.object(c, 'prepare', return_value=None, side_effect=None if cleanup else failure), \
             patch.object(FakeDownload, 'cleanup', side_effect=failure if cleanup else None):
            c.begin_download()
            pump(lambda: not c.worker_running)

    def test_preparation_and_cleanup_errors_keep_external_details(self):
        for cleanup in (False, True):
            with self.subTest(cleanup=cleanup):
                self.prepare_failure(OSError(self.detail), cleanup=cleanup)
                en, it, zh = ('Could not clean the download cache: ', 'Pulizia: ', '清理：') if cleanup else ('', '', '')
                self.check_job(f'Update preparation failed: {en}{self.detail}', f'Preparazione: {it}{self.detail}',
                               f'准备：{zh}{self.detail}')

    def test_updater_diagnostics_still_translate_with_a_literal_log_path(self):
        key = 'The update helper could not become ready; see {arg0}'
        log = '/tmp/A Result: Wheel\nGear · {arg1}  /helper.log'
        detail = key.format(arg0=log)
        self.prepare_failure(RuntimeError(detail))
        tables = ui_language.catalog()['translations']
        self.check_job(f'Update preparation failed: {detail}', 'Preparazione: ' + tables['it'][key].format(arg0=log),
                       '准备：' + tables['zh-CN'][key].format(arg0=log))

    def test_verified_command_is_literal(self):
        self.prepared.command = command = 'run --path ' + self.detail
        self.controller.prepared = self.prepared
        self.controller._job_widgets()
        self.check_label(self.controller.job_box.get_first_child(), f'Verified package ready. {command}',
                         f'Pronto: «{command}»', f'已就绪：「{command}」')


class UpdateFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('A native GTK display is required')

    def setUp(self):
        self.temp=TemporaryDirectory();self.folder=Path(self.temp.name)
        self.config=patch.object(update_ui.app_paths,'config_dir',return_value=self.folder);self.config.start()
        self.env=patch.dict(os.environ,{'RATIOLAB_UPDATE_CHECK':'1'});self.env.start()
        self.app=ProjectApp(self.folder);self.controllers=[];self.opened=[];self.thread_ids=[]
        self.installation=SimpleNamespace(can_install=True,requires_exit=True,package_format='.run',
            explanation='Temporary marked test bundle.',selection_target=lambda:dict(system='linux',machine='x86_64',package_format='.run'))
        major,minor,patch_number=updates.Version(update_ui.RELEASE_VERSION).core
        self.release_version=f'{major}.{minor}.{patch_number+1}'
        tag='v'+self.release_version
        self.record=release(tag,assets=[asset(f'RatioLab-{self.release_version}-linux-x86_64.run',tag),asset('SHA256SUMS',tag)])
        self.record['assets'][0]['size']=10
        self.verified=FakeDownload();self.prepared=FakePrepared(self.installation,self.folder)
        self.main_thread=threading.get_ident()

    def tearDown(self):
        for controller in self.controllers:controller.close()
        if self.app.project_dialog:self.app.project_dialog.destroy();self.app.project_dialog=None
        for window in list(self.app.get_windows()):window.destroy()
        self.config.stop();self.env.stop();self.temp.cleanup()

    def controller(self,fetch=None,download=None,prepare=None,detect=None):
        def do_download(*args,**kwargs):
            self.thread_ids.append(threading.get_ident());kwargs['progress'](5,10);return self.verified
        def do_prepare(*args,**kwargs):
            self.thread_ids.append(threading.get_ident());return self.prepared
        def do_detect():
            self.thread_ids.append(threading.get_ident());return self.installation
        controller=update_ui.Controller(self.app,self.app.header.pack_end,fetch=fetch or (lambda:[self.record]),
            launch=self.opened.append,detect=detect or do_detect,download=download or do_download,
            prepare=prepare or do_prepare,cache=self.folder/'cache')
        self.controllers.append(controller);return controller

    def ready(self,controller):
        controller.show(manual=True);pump(lambda:not controller.inflight)
        self.assertTrue(controller._eligible())
        self.assertEqual(self.opened,[])

    def start_update(self,controller):
        self.ready(controller);controller.begin_download()
        pump(lambda:not controller.worker_running)

    def two_drafts(self):
        second=self.app.tabs.add(Document({'edit':0},self.folder/'second.json'))
        second.document.record({'edit':2})
        second.store.checkpoint(second.document)
        controller=self.controller()
        self.start_update(controller)
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,0)
        self.assertIs(self.app.document,second.document)
        return controller

    def test_cancel_second_document_disarms_update(self):
        controller=self.two_drafts()
        self.app.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertIsNone(controller.prepared)
        self.assertGreater(self.prepared.cancelled,0)
        self.assertEqual(self.prepared.launched,0)
        self.assertEqual(len(self.app.tabs.by_id),2)
        self.assertTrue(all(t.store.session.exists() for t in self.app.tabs.by_id.values()))

    def test_second_save_failure_cancels_all(self):
        self.two_drafts()
        with patch('project_ui.atomic_json',side_effect=OSError('disk full')):
            self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(self.prepared.launched,0)
        self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(all(t.store.session.exists() for t in self.app.tabs.by_id.values()))

    def test_failed_second_unlink_restores_first_recovery(self):
        self.two_drafts()
        first,second=self.app.tabs.by_id.values()
        original=first.store.session.read_bytes()
        second.store.session.unlink()
        second.store.session.mkdir()
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(first.store.session.read_bytes(),original)
        self.assertEqual(self.prepared.launched,0)
        self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(self.app.win.get_visible())

    def test_launch_failure_restores_all_discards(self):
        self.prepared.fail=True
        self.two_drafts()
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertTrue(all(t.store.session.is_file() for t in self.app.tabs.by_id.values()))
        self.assertTrue(self.app.win.get_visible())
        self.assertEqual(self.app.quit_calls,0)

    def test_two_drafts_one_handoff_after_last_answer(self):
        self.two_drafts()
        self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertTrue((self.folder/'second.json').is_file())
        self.assertFalse((self.folder/'project.json').exists())
        self.assertEqual((self.prepared.launched,self.app.quit_calls,self.app.close_calls),(1,1,1))
        self.assertFalse(any(t.store.session.exists() for t in self.app.tabs.by_id.values()))
        self.assertFalse(self.app.get_windows())

    def test_failed_card_setup_disarms_and_allows_retry(self):
        controller=self.controller()
        with patch('project_close_ui.CloseCard.ask',side_effect=RuntimeError('display failure')):
            self.start_update(controller)
        self.assertEqual(self.prepared.launched,0)
        self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(self.app.project_store.session.exists())
        self.app.win.close()
        self.assertIsNotNone(self.app.project_dialog)
        self.app.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertTrue(self.app.win.get_visible())

    def test_manual_checks_with_automatic_off_persist_fresh_skip_and_disabled(self):
        controller=self.controller();controller.set_automatic(False);controller.start()
        self.assertFalse(controller.inflight);self.assertEqual(controller.timer,0)
        self.assertFalse(updates.Preferences(self.folder/'updates.json').automatic)
        self.ready(controller);controller.preferences.skip(controller.release);controller.refresh()
        self.assertFalse(controller.button.get_visible())
        controller.show(manual=True);pump(lambda:not controller.inflight)
        self.assertEqual(controller.displayed_release.version,self.release_version)
        self.assertFalse(controller.button.get_visible());self.assertEqual(controller.timer,0)
        controller.fetch=lambda:[];controller.check_button.emit('clicked');pump(lambda:not controller.inflight)
        self.assertIn('up to date',controller.status_label.get_text())
        self.assertIsNone(controller.displayed_release)
        with patch.dict(os.environ,{'RATIOLAB_UPDATE_CHECK':'0'}):
            called=[];controller.fetch=lambda:called.append(True)
            controller.show(manual=True)
            self.assertIn('disabled by',controller.status_label.get_text());self.assertEqual(called,[])
            self.assertFalse(controller.check_button.get_sensitive())
            self.assertFalse(controller.automatic_button.get_active())
            self.assertFalse(controller.automatic_button.get_sensitive())

    def test_source_manual_checks_and_persistent_automatic_opt_in_need_no_launch_setting(self):
        calls=[]
        def fetch():calls.append(True);return [self.record]
        with patch.dict(os.environ,{'RATIOLAB_UPDATE_CHECK':''}):
            controller=self.controller(fetch=fetch,detect=update_ui.update_install.detect_installation)
            controller.start()
            self.assertEqual(calls,[])
            controller.show(manual=True);pump(lambda:not controller.inflight)
            self.assertEqual(len(calls),1)
            self.assertFalse(controller.automatic_button.get_active())
            self.assertTrue(controller.check_button.get_sensitive())
            self.assertIn('Source or Python',controller.installation_label.get_text())
            self.assertFalse(controller._eligible())
            controller.automatic_button.set_active(True);pump(lambda:not controller.inflight)
            self.assertEqual(len(calls),2)
            self.assertTrue(controller.automatic())
            self.assertTrue(updates.Preferences(self.folder/'updates.json').automatic)
            controller.close()
            other=self.controller(fetch=fetch)
            other.start();pump(lambda:not other.inflight)
            self.assertEqual(len(calls),3)

    def click_primary_update(self):
        calls=[]
        def download(*args,**kwargs):calls.append('download');return self.verified
        def prepare(*args,**kwargs):calls.append('prepare');return self.prepared
        controller=self.controller(download=download,prepare=prepare)
        self.ready(controller)
        child=controller.job_box.get_first_child();buttons=[]
        while child:
            if isinstance(child,Gtk.Button) and child.get_label()=='Update now':buttons.append(child)
            child=child.get_next_sibling()
        self.assertEqual(len(buttons),1)
        buttons[0].emit('clicked')
        pump(lambda:not controller.worker_running)
        self.assertEqual(calls,['download','prepare'])
        self.assertIsNotNone(self.app.project_dialog)
        self.assertEqual(self.prepared.launched,0)
        self.assertEqual(self.app.quit_calls,0)
        return controller,calls

    def test_one_primary_update_click_saves_then_launches_and_quits_once(self):
        controller,calls=self.click_primary_update()
        self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(calls,['download','prepare'])
        self.assertEqual(self.prepared.launched,1)
        self.assertEqual(self.app.close_calls,1);self.assertEqual(self.app.quit_calls,1)
        self.assertFalse(self.app.win.get_visible())
        self.assertTrue(self.app.document.path.is_file())

    def test_one_primary_update_click_discards_then_launches_and_quits_once(self):
        controller,calls=self.click_primary_update()
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(calls,['download','prepare'])
        self.assertEqual(self.prepared.launched,1)
        self.assertEqual(self.app.close_calls,1);self.assertEqual(self.app.quit_calls,1)
        self.assertFalse(self.app.document.path.exists())

    def test_one_primary_update_click_cancel_preserves_open_project_without_handoff(self):
        controller,calls=self.click_primary_update()
        self.app.project_dialog.response(Gtk.ResponseType.CANCEL)
        self.assertEqual(calls,['download','prepare'])
        self.assertEqual(self.prepared.launched,0);self.assertGreater(self.prepared.cancelled,0)
        self.assertEqual(self.app.quit_calls,0);self.assertTrue(self.app.win.get_visible())
        self.assertIsNone(controller.prepared)

    def test_restart_outcome_opens_once_with_safe_log_action_and_no_project_changes(self):
        from update_receipt import Outcome
        controller=self.controller()
        before=self.app.document.current.copy()
        outcome=Outcome(False,'Could not update RatioLab: installer failed.',self.folder/'helper.log')
        controller._receipt_complete(outcome)
        self.assertIs(controller.outcome,outcome)
        self.assertIsNotNone(controller.window)
        self.assertEqual(self.app.document.current,before)
        self.assertEqual(self.prepared.launched,0)
        def children(widget):
            yield widget
            child=widget.get_first_child()
            while child:
                yield from children(child)
                child=child.get_next_sibling()
        log=next(w for w in children(controller.window) if isinstance(w,Gtk.Button) and w.get_label()=='View update log')
        log.emit('clicked')
        self.assertEqual(self.opened,[outcome.log_path.as_uri()])
        controller.close()
        controller._receipt_complete(outcome)
        self.assertIsNone(controller.window)

    def test_network_manual_retry_rate_limit_no_duplicate_checks(self):
        gate=threading.Event();entered=threading.Event();calls=[]
        def failing():entered.set();gate.wait(2);calls.append(True);raise OSError('fixture offline')
        controller=self.controller(fetch=failing);controller.show(manual=True)
        self.assertTrue(entered.wait(2));controller.check(manual=True);self.assertTrue(controller.inflight)
        gate.set();pump(lambda:not controller.inflight)
        self.assertEqual(calls,[True]);self.assertIn('fixture offline',controller.status_label.get_text())
        self.assertEqual(controller.preferences.state['backoff_reason'],'network')
        controller.fetch=lambda:[];controller.check(manual=True);pump(lambda:not controller.inflight)
        self.assertIn('up to date',controller.status)
        def limited():raise updates.RetryAfter(3600)
        controller.fetch=limited;controller.check(manual=True);pump(lambda:not controller.inflight)
        self.assertIn('GitHub has limited',controller.status_label.get_text())
        controller.fetch=lambda:self.fail('Rate-limited manual retry performed network request')
        controller.check(manual=True);self.assertFalse(controller.inflight)
        self.assertIn('temporarily limited',controller.status_label.get_text())

    def test_download_cancel_visible_progress_late_worker_cleanup_no_duplicate(self):
        gate=threading.Event();entered=threading.Event()
        def download(*args,**kwargs):
            kwargs['progress'](5,10);entered.set();gate.wait(2);return self.verified
        controller=self.controller(download=download);self.ready(controller);controller.begin_download()
        self.assertTrue(entered.wait(2));pump(lambda:controller.progress_bar.get_fraction()==.5)
        cancel=controller.job_box.get_last_child();self.assertEqual(cancel.get_label(),'Cancel');cancel.emit('clicked')
        controller.begin_download();self.assertTrue(controller.worker_running)
        gate.set();pump(lambda:not controller.worker_running)
        self.assertEqual(self.verified.cleaned,1);self.assertEqual(self.prepared.launched,0)
        self.assertIsNone(controller.prepared);self.assertEqual(self.app.quit_calls,0)

    def test_closed_window_late_preparation_disarms_and_cleans_download(self):
        gate=threading.Event();entered=threading.Event()
        def prepare(*args,**kwargs):entered.set();gate.wait(2);return self.prepared
        controller=self.controller(prepare=prepare);self.ready(controller);controller.begin_download()
        self.assertTrue(entered.wait(2));controller.window.destroy();gate.set()
        pump(lambda:not controller.worker_running)
        self.assertGreater(self.prepared.cancelled,0);self.assertEqual(self.verified.cleaned,1)
        self.assertEqual(self.prepared.launched,0);self.assertEqual(self.app.quit_calls,0)

    def test_release_replacement_invalidates_late_preparation(self):
        gate=threading.Event();entered=threading.Event()
        def prepare(*args,**kwargs):entered.set();gate.wait(2);return self.prepared
        controller=self.controller(prepare=prepare);self.ready(controller);controller.begin_download()
        major,minor,patch_number=updates.Version(self.release_version).core
        replacement_version=f'{major}.{minor}.{patch_number+1}'
        self.assertTrue(entered.wait(2));controller.fetch=lambda:[release('v'+replacement_version)]
        controller.check(manual=True);pump(lambda:not controller.inflight)
        gate.set();pump(lambda:not controller.worker_running)
        self.assertEqual(controller.release.version,replacement_version);self.assertGreater(self.prepared.cancelled,0)
        self.assertEqual(self.prepared.launched,0)

    def test_document_cancel_and_stale_answer_never_arm(self):
        for stale in (False,True):
            controller=self.controller();self.start_update(controller)
            self.assertIsNotNone(self.app.project_dialog)
            if stale:self.app.document.record({'edit':self.app.document.revision+2})
            self.app.project_dialog.response(Gtk.ResponseType.REJECT if stale else Gtk.ResponseType.CANCEL)
            self.assertEqual(self.prepared.launched,0);self.assertGreater(self.prepared.cancelled,0)
            self.assertTrue(self.app.win.get_visible());self.assertEqual(self.app.quit_calls,0)
            self.assertIsNone(controller.prepared);controller.close()

    def test_failed_save_keeps_app_open_and_disarms(self):
        controller=self.controller();self.start_update(controller)
        with patch('project_ui.atomic_json',side_effect=OSError('fixture save failure')):
            self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(self.prepared.launched,0);self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(self.app.win.get_visible());self.assertEqual(self.app.close_calls,0)
        self.assertIn('fixture save failure',self.app.messages[-1])

    def test_accepted_save_closes_once_and_arms_once_after_save(self):
        controller=self.controller();self.start_update(controller)
        self.assertEqual(self.prepared.launched,0)
        extra=Gtk.ApplicationWindow(application=self.app);extra.present()
        self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        self.assertEqual(self.prepared.launched,1);self.assertEqual(self.prepared.cancelled,0)
        self.assertEqual(self.app.close_calls,1);self.assertEqual(self.app.quit_calls,1)
        self.assertFalse(self.app.win.get_visible());self.assertFalse(extra.get_visible())
        self.assertTrue(self.app.document.path.is_file());self.assertFalse(self.app.project_store.session.exists())
        self.assertTrue(all(thread!=self.main_thread for thread in self.thread_ids))

    def test_accepted_discard_closes_once_without_writing_project(self):
        controller=self.controller();self.start_update(controller)
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,1);self.assertEqual(self.app.close_calls,1)
        self.assertEqual(self.app.quit_calls,1);self.assertFalse(self.app.document.path.exists())

    def test_launch_failure_keeps_app_usable_and_requires_fresh_package(self):
        self.prepared.fail=True;controller=self.controller();self.start_update(controller)
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertTrue(self.app.win.get_visible());self.assertFalse(self.app.closing_project)
        self.assertEqual(self.app.quit_calls,0);self.assertIsNone(controller.prepared)
        self.assertIn('injected launch failure',controller.job_status)

    def test_nonexit_system_package_opens_without_save_prompt(self):
        self.installation.requires_exit=False;self.prepared.command="sudo apt install '/tmp/verified fixture.deb'"
        controller=self.controller();self.start_update(controller)
        self.assertEqual(self.prepared.launched,1);self.assertIsNone(self.app.project_dialog)
        self.assertTrue(self.app.win.get_visible());self.assertEqual(self.app.quit_calls,0)
        self.assertFalse(controller.install_button.get_sensitive())
        labels=[];child=controller.job_box.get_first_child()
        while child:
            if isinstance(child,Gtk.Label):labels.append(child.get_text());self.assertTrue(child.get_selectable())
            child=child.get_next_sibling()
        self.assertIn(self.prepared.command,' '.join(labels))

    def test_manual_installation_never_downloads_or_prepares(self):
        self.installation.can_install=False
        controller=self.controller(download=lambda *a,**k:self.fail('Manual installation downloaded'))
        controller.show(manual=True);pump(lambda:not controller.inflight)
        self.assertFalse(controller._eligible());controller.begin_download()
        self.assertFalse(controller.worker_running);self.assertEqual(self.prepared.launched,0)

    def test_checkbox_save_failure_restores_visible_choice_and_reports_error(self):
        controller=self.controller();controller.show()
        with patch('project_document.atomic_json',side_effect=OSError('read only fixture')):
            controller.automatic_button.set_active(False)
        self.assertTrue(controller.preferences.automatic)
        self.assertTrue(controller.automatic_button.get_active())
        self.assertIn('could not be saved',controller.status_label.get_text())

    def test_missing_guard_or_busy_app_refuses_handoff(self):
        self.app.protect_all=None
        controller=self.controller();self.start_update(controller)
        self.assertEqual(self.prepared.launched,0);self.assertGreater(self.prepared.cancelled,0)
        self.assertIn('safely close',controller.job_status)
        self.assertTrue(self.app.win.get_visible())

    def test_recovery_failure_prevents_arm_and_keeps_project(self):
        controller=self.controller();self.start_update(controller)
        self.app.project_store.session.unlink();self.app.project_store.session.mkdir()
        self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,0);self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(self.app.win.get_visible());self.assertEqual(self.app.quit_calls,0)
        self.assertIn('Could not clear session recovery',self.app.messages[-1])

    def test_cancellation_while_guard_open_invalidates_accepted_reply(self):
        controller=self.controller();self.start_update(controller)
        dialog=self.app.project_dialog;controller.cancel_download()
        dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,0);self.assertEqual(self.app.quit_calls,0)
        self.assertTrue(self.app.win.get_visible())

    def test_helper_expiry_while_guard_open_disarms_and_rejects_late_discard(self):
        controller=self.controller();self.start_update(controller)
        dialog=self.app.project_dialog;self.prepared.helper_status='expired'
        pump(lambda:controller.prepared is None)
        self.assertIn('expired',controller.job_status)
        dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,0);self.assertEqual(self.app.quit_calls,0)

    def test_system_opener_status_waits_for_completion_and_exposes_failure(self):
        self.installation.requires_exit=False
        controller=self.controller();self.start_update(controller)
        self.assertIn('Opening the verified',controller.job_status)
        self.prepared.helper_status='checksum-mismatch'
        pump(lambda:controller.prepared is None)
        self.assertIn('checksum-mismatch',controller.job_status)
        self.assertIn(str(self.prepared.result_path),controller.job_status)
        self.assertTrue(self.app.win.get_visible())

    def test_system_opener_reports_opened_only_after_terminal_status(self):
        self.installation.requires_exit=False
        controller=self.controller();self.start_update(controller)
        self.assertIn('Opening the verified',controller.job_status)
        self.prepared.helper_status='opened';pump(lambda:controller.prepared is None)
        self.assertIn('Package opened.',controller.job_status)
        self.assertIsNone(controller.install_button)

    def test_browser_fallback_uses_external_program_launcher(self):
        controller=self.controller();controller.launch=controller._launch
        with patch.object(update_ui.external_programs,'launch_uri',return_value=True) as launch:
            self.assertTrue(controller._launch(updates.RELEASES_URL))
        self.assertEqual(launch.call_args.args[0],updates.RELEASES_URL)

    def test_clean_document_arms_and_closes_without_save_prompt(self):
        self.app.document.mark_saved(self.folder/'existing.json')
        controller=self.controller();self.start_update(controller)
        self.assertIsNone(self.app.project_dialog);self.assertEqual(self.prepared.launched,1)
        self.assertEqual(self.app.close_calls,1);self.assertEqual(self.app.quit_calls,1)

    def test_failed_window_close_disarms_and_leaves_retry_visible(self):
        controller=self.controller();self.start_update(controller)
        with patch.object(self.app.win,'close',side_effect=OSError('fixture close failure')):
            self.app.project_dialog.response(Gtk.ResponseType.REJECT)
        self.assertEqual(self.prepared.launched,1);self.assertGreater(self.prepared.cancelled,0)
        self.assertTrue(self.app.win.get_visible());self.assertEqual(self.app.quit_calls,0)
        self.assertIn('fixture close failure',controller.job_status)
        self.assertFalse(self.app.closing_project)

    def test_cancelled_save_chooser_disarms_without_closing(self):
        self.app.document.path=None;self.app.family='parallel';self.app.output_dir=self.folder
        controller=self.controller();self.start_update(controller)
        # Keep the native chooser's async desktop portal out of a synthetic
        # response test; the real save/cancel callback and GTK object are used.
        with patch.object(Gtk.FileChooserNative,'show',lambda widget:None):
            self.app.project_dialog.response(Gtk.ResponseType.ACCEPT)
        chooser=self.app.project_dialog
        self.assertIsInstance(chooser,Gtk.FileChooserNative)
        chooser.emit('response',Gtk.ResponseType.CANCEL)
        self.assertGreater(self.prepared.cancelled,0);self.assertEqual(self.prepared.launched,0)
        self.assertEqual(self.app.quit_calls,0);self.assertTrue(self.app.win.get_visible())


if __name__=='__main__':unittest.main()
