# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""User-controlled GTK updates. Network, verification and preparation use workers."""
import logging
from pathlib import Path
import sys
import threading
import time
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib, Gio, Pango
import app_paths
import external_programs
from release_version import RELEASE_VERSION, CHANNEL
import updates
import update_download
import update_install
import update_receipt
import release_notes
from ui_language import catalog, translate


_HELPER_NOT_READY = 'The update helper could not become ready; see {arg0}'


class _Notice(str):
    """Canonical English status with its original fields for the GTK label."""

    def __new__(cls, template, **fields):
        notice = super().__new__(cls, template.format_map(fields) if fields else template)
        notice.template = template
        notice.fields = fields
        return notice

    def localize(self, _app, _source, language):
        return self.render(language)

    def render(self, language):
        if not self.fields:
            # prepare_install already supplies this single-path diagnostic as
            # one message. Its catalog template has one opaque trailing field.
            if self.template.startswith(_HELPER_NOT_READY.removesuffix('{arg0}')):
                return translate(self.template, language)
            # Never translate individual words or lines of an unknown error.
            return catalog()['translations'][language].get(self.template, self.template)
        fields = {name: value.render(language) if isinstance(value, _Notice) else value
                  for name, value in self.fields.items()}
        return translate(self.template, language).format_map(fields)


def _failure_detail(error):
    text = str(error)
    # The updater's validation errors are catalog sentences. System errors,
    # including their filenames, and arbitrary short names stay literal.
    if isinstance(error, str):
        return _Notice(text)
    if isinstance(error, (ValueError, RuntimeError, update_download.DownloadCancelled)) and ' ' in text:
        return _Notice(text)
    if text in ('No application accepted this address', 'Cannot identify the running RatioLab process',
                'Update download deadline exceeded'):
        return _Notice(text)
    return text


def _set_notice(label, text):
    # Set this before notify::label, also clearing it on a retry or success.
    label._ratiolab_label_localizer = text.localize if isinstance(text, _Notice) else None
    label.set_text(str(text))


def _progress_caption_changed(label, _spec):
    # GTK displays the localized child, but reads the bar's text for accessibility
    # on fraction changes. A text-only change also needs a fresh accessible value.
    bar = label.get_parent()
    text = label.get_text()
    if bar.get_text() != text:
        bar.set_text(text)
    bar.update_property([Gtk.AccessibleProperty.VALUE_TEXT], [text])


class Controller:
    def __init__(self, app, add_button, fetch=updates.fetch_releases, launch=None,
                 detect=update_install.detect_installation,
                 download=update_download.download_release,
                 prepare=update_install.prepare_install, cache=None):
        self.app=app;self.fetch=fetch;self.launch=launch or self._launch
        self.detect=detect;self.download=download;self.prepare=prepare
        self.cache=Path(cache) if cache else Path(GLib.get_user_cache_dir())/'ratiolab'/'updates'
        self.alive=True;self.serial=0;self.inflight=False;self.timer=0
        self.release=None;self.installation=None;self.window=None;self.displayed_release=None
        self.job_serial=0;self.cancel_event=None;self.downloading=False;self.prepared=None
        self.helper_timer=0;self.worker_running=False;self.install_pending=False
        self.outcome=None
        self.status=updates.disabled_reason() or 'Choose Check now to look for updates.'
        self.job_status='';self.status_label=None;self.check_button=None
        self.preferences=updates.Preferences(app_paths.config_dir()/'updates.json')
        self.button=Gtk.Button(visible=False,valign=Gtk.Align.CENTER,css_classes=['primary', 'update-badge'])
        self.badge_label=Gtk.Label(max_width_chars=27,ellipsize=Pango.EllipsizeMode.END)
        self.button.set_child(self.badge_label)
        self.button.set_tooltip_text('Read release notes and choose an update')
        self.button.connect('clicked',lambda *_:self.show())
        add_button(self.button)
        app.win.connect('unrealize',lambda *_:self.close())
        app.connect('shutdown',lambda *_:self.close())

    def automatic(self):
        return self.preferences.automatic

    def start(self):
        if (sys.platform.startswith('linux') or sys.platform in ('win32','darwin')) and getattr(sys,'frozen',False):
            def receipt_work():
                outcome=update_receipt.consume(self.cache/update_receipt.HANDOFF_DIRECTORY,
                                               current=RELEASE_VERSION,executable=sys.executable)
                GLib.idle_add(self._receipt_complete,outcome)
            threading.Thread(target=receipt_work,name='RatioLab-update-result',daemon=True).start()
        if self.automatic():self.check()

    def _receipt_complete(self,outcome):
        if self.alive and outcome is not None:
            self.outcome=outcome
            self.show()
        return False

    def close(self):
        if not self.alive:return
        self.alive=False;self.serial+=1
        if self.timer:GLib.source_remove(self.timer);self.timer=0
        self._cancel_job()
        if self.window:self.window.destroy();self.window=None

    def _schedule(self,seconds):
        if self.timer:GLib.source_remove(self.timer);self.timer=0
        if not self.alive or not self.automatic():return
        def due():
            self.timer=0;self.check();return False
        self.timer=GLib.timeout_add_seconds(max(1,min(updates.DAY,int(seconds))),due)

    def set_automatic(self,enabled):
        try:self.preferences.set_automatic(enabled)
        except (OSError,ValueError) as error:
            self.status=str(error)
            if self.window:self._build_window()
            return
        if self.timer:GLib.source_remove(self.timer);self.timer=0
        if self.automatic():self.check()
        self._update_status()

    def check(self,manual=False):
        if not self.alive:return
        reason=updates.disabled_reason()
        if reason:
            self.status=reason
            if self.window:self._build_window()
            return
        if not manual and not self.automatic():return
        if self.inflight:
            self.status='Checking for updates…';self._update_status();return
        wait=self.preferences.state.get('next_allowed',0)-time.time()
        if wait>0 and (not manual or self.preferences.state.get('backoff_reason')!='network'):
            self.status=f'Update checks are temporarily limited. Try again in {max(1,int(wait/60)+1)} minutes.'
            self._schedule(wait);self._update_status();return
        self.serial+=1;serial=self.serial;self.inflight=True
        self.status='Checking for updates…';self._update_status()
        def work():
            release=None;installation=None;delay=updates.DAY;error='';kind=''
            try:
                installation=self.detect()
                release=updates.select_release(self.fetch(),**installation.selection_target())
            except updates.RetryAfter as failure:
                delay=failure.seconds;kind='rate_limit'
                error=f'GitHub has limited update checks. Try again in {max(1,int(delay/60))} minutes.'
            except Exception as failure:
                delay=updates.RETRY;kind='network'
                error = _Notice('Could not check for updates: {message0}. You can retry with Check now.',
                                message0=_failure_detail(failure))
            GLib.idle_add(self._complete,serial,release,installation,delay,error,kind)
        threading.Thread(target=work,name='RatioLab-update-check',daemon=True).start()

    def _complete(self,serial,release,installation,delay,error,kind):
        if not self.alive or serial!=self.serial:return False
        self.inflight=False
        self.preferences.state['next_allowed']=time.time()+delay if error else 0
        self.preferences.state['backoff_reason']=kind;self.preferences.save()
        if installation is not None:self.installation=installation
        if not error:
            if release!=self.release:self._cancel_job()
            self.release=release;self.installation=installation
            self.status='Update to '+release.version+' is available.' if release else 'You are up to date.'
        else:self.status=error
        if self.window:self._build_window()
        self.refresh();self._update_status();self._schedule(delay)
        return False

    def refresh(self):
        if (self.prepared or self.cancel_event) and self.release!=self.displayed_release:self._cancel_job()
        visible=bool(self.release and self.preferences.visible(self.release))
        if visible:
            self.badge_label.set_text('Update to v'+self.release.version.lstrip('v'))
        self.button.set_visible(visible)

    def _launch(self,url):
        return external_programs.launch_uri(url,Gio.AppLaunchContext())

    def _open(self,url,error_label):
        try:
            if self.launch(url) is False:raise OSError('No application accepted this address')
        except Exception as error:
            _set_notice(error_label, _Notice('Could not open this item: {message0}\nCopy this address:\n{arg1}',
                                             message0=_failure_detail(error), arg1=url))
            error_label.set_visible(True)

    def _hide(self,action,release=None,window=None):
        release=release or self.release
        if action=='skip':self.preferences.skip(release)
        else:self.preferences.remind(release)
        self.refresh()
        target=window or self.window
        if target:target.destroy()

    def _window_closed(self,window):
        if self.window is window:
            self._cancel_job();self.window=None;self.displayed_release=None
            self.status_label=None;self.check_button=None

    def show(self,manual=False):
        if not self.alive:return
        if self.window and self.displayed_release!=self.release:self.window.destroy()
        if not self.window:
            self.window=Gtk.Window(title='RatioLab · Release notes and updates',transient_for=self.app.win,
                                   application=self.app,default_width=720,default_height=650)
            self.window.add_css_class('reducers')
            self.window.connect('unrealize',self._window_closed)
            self._build_window()
        self.window.present()
        if manual:self.check(manual=True)

    def _update_status(self):
        if self.status_label:
            _set_notice(self.status_label, self.status)
            self.check_button.set_sensitive(not self.inflight and not bool(updates.disabled_reason()))
            self.syncing_automatic=True
            self.automatic_button.set_active(self.automatic())
            self.syncing_automatic=False

    def _eligible(self):
        return bool(self.release and self.installation and self.installation.can_install
                    and self.release.asset_name and self.release.asset_size and self.release.checksums_url)

    def _build_window(self):
        window=self.window;release=self.release
        if self.displayed_release!=release:self._cancel_job()
        self.displayed_release=release
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,
                    margin_top=18,margin_bottom=18,margin_start=18,margin_end=18)
        window.set_child(box)
        title='Update to '+release.version if release else 'RatioLab '+RELEASE_VERSION
        box.append(Gtk.Label(label=title,xalign=0,css_classes=['title-2']))
        box.append(Gtk.Label(label=f'Current version: {RELEASE_VERSION} · {CHANNEL} channel',xalign=0))
        label=(getattr(self.installation,'label','Installed application') if self.installation
               else 'Installed application' if getattr(sys,'frozen',False) else 'Source or Python installation')
        self.installation_label=Gtk.Label(label=label,xalign=0,wrap=True)
        box.append(self.installation_label)
        if self.outcome:
            result=Gtk.Label(label=self.outcome.message,xalign=0,wrap=True,selectable=True)
            box.append(result)
            if self.outcome.log_path:
                log_error=Gtk.Label(xalign=0,wrap=True,selectable=True,visible=False)
                log=Gtk.Button(label='View update log',halign=Gtk.Align.START)
                log.connect('clicked',lambda *_:self._open(self.outcome.log_path.as_uri(),log_error))
                box.append(log);box.append(log_error)
        checks=Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,column_spacing=10,row_spacing=8,
                           min_children_per_line=1,max_children_per_line=2);box.append(checks)
        self.check_button=Gtk.Button(label='Check now')
        self.check_button.connect('clicked',lambda *_:self.check(manual=True));checks.append(self.check_button)
        automatic=Gtk.CheckButton(label='Check for updates automatically',active=self.preferences.automatic)
        automatic.set_sensitive(not bool(updates.disabled_reason()))
        automatic.connect('toggled',lambda widget:None if getattr(self,'syncing_automatic',False) else self.set_automatic(widget.get_active()));checks.append(automatic)
        self.automatic_button=automatic
        self.status_label=Gtk.Label(xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,selectable=True);box.append(self.status_label)
        self._update_status()
        scroll=Gtk.ScrolledWindow(vexpand=True,hexpand=True)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC);box.append(scroll)
        pages=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=16);scroll.set_child(pages)
        if release:
            pages.append(Gtk.Label(label='Published release notes',xalign=0,css_classes=['heading']))
            notes = release_notes.plain_text(release.notes)
            published = Gtk.Label(label=notes or 'No published release notes.', xalign=0,
                                  wrap=True, selectable=True, natural_wrap_mode=Gtk.NaturalWrapMode.WORD)
            published._ratiolab_no_translate = bool(notes)
            pages.append(published)
        pages.append(Gtk.Label(label='Version history',xalign=0,wrap=True,css_classes=['heading']))
        try:local=app_paths.resource_path('CHANGELOG.md').read_text(encoding='utf-8')
        except OSError:local='Local changelog is unavailable. See the project releases.'
        history = release_notes.plain_text(local, history=True)
        history_label = Gtk.Label(label=history or 'Version history is unavailable.',
                                  xalign=0, wrap=True, selectable=True)
        # Release prose is already presentation text, not a UI translation template.
        history_label._ratiolab_no_translate = bool(history)
        pages.append(history_label)
        self.job_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8);box.append(self.job_box)
        self._job_widgets()
        row=Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,column_spacing=8,row_spacing=8,
                        min_children_per_line=1,max_children_per_line=4);box.append(row)
        launch_error=Gtk.Label(xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,selectable=True,visible=False)
        if release:
            download=Gtk.Button(label='Download manually' if release.download!=release.url else 'Open release page')
            download.connect('clicked',lambda *_:self._open(release.download,launch_error));row.append(download)
            notes=Gtk.Button(label='Release page')
            notes.connect('clicked',lambda *_:self._open(release.url,launch_error));row.append(notes)
            for label,action in [('Skip this version','skip'),('Remind me later','remind')]:
                button=Gtk.Button(label=label)
                button.connect('clicked',lambda _,a=action,r=release,w=window:self._hide(a,r,w));row.append(button)
        else:
            button=Gtk.Button(label='Project releases')
            button.connect('clicked',lambda *_:self._open(updates.RELEASES_URL,launch_error));row.append(button)
        box.append(launch_error)
        explanation=self.installation.explanation if self.installation else 'Check now to detect update options for this installation.'
        if release and self.installation and self.installation.can_install and not self._eligible():
            explanation+=' This release has no supported package with SHA256SUMS metadata. Use Download manually for manual installation.'
        box.append(Gtk.Label(label=explanation,xalign=0,wrap=True,css_classes=['muted']))

    def _job_widgets(self):
        if not self.window:return
        child=self.job_box.get_first_child()
        while child:
            following=child.get_next_sibling();self.job_box.remove(child);child=following
        self.progress_bar=None;self.install_button=None
        if self.job_status:
            label = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True)
            _set_notice(label, self.job_status)
            self.job_box.append(label)
        if self.downloading:
            self.progress_bar=Gtk.ProgressBar(show_text=True)
            for child in self.progress_bar:
                if isinstance(child, Gtk.Label):
                    child.connect('notify::label', _progress_caption_changed)
            self.progress_bar.set_text('Downloading and verifying…')
            self.job_box.append(self.progress_bar)
        if self.prepared:
            prepared=self.prepared
            self.job_box.append(Gtk.Label(label='Verified package ready. '+str(prepared.command or ''),xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,selectable=True))
            button=Gtk.Button(label=prepared.action_label,css_classes=['suggested-action'])
            button.connect('clicked',lambda *_:self.install());self.job_box.append(button);self.install_button=button
            button.set_sensitive(not self.install_pending)
        elif not self.downloading and self._eligible():
            action,detail=update_install.update_action(self.installation)
            self.job_box.append(Gtk.Label(label=detail,xalign=0,wrap=True))
            button=Gtk.Button(label=action,css_classes=['suggested-action'])
            button.set_sensitive(not self.worker_running)
            button.connect('clicked',lambda *_:self.begin_download());self.job_box.append(button)
        if self.downloading or self.prepared:
            cancel=Gtk.Button(label='Cancel');cancel.connect('clicked',lambda *_:self.cancel_download());self.job_box.append(cancel)

    @staticmethod
    def _disarm(prepared):
        if prepared:
            try:prepared.cancel()
            except Exception:
                logging.getLogger(__name__).exception('Could not disarm the update helper')

    def _cancel_job(self):
        self.job_serial+=1
        if self.helper_timer:GLib.source_remove(self.helper_timer);self.helper_timer=0
        if self.cancel_event:self.cancel_event.set()
        self._disarm(self.prepared)
        self.prepared=None;self.cancel_event=None;self.downloading=False;self.install_pending=False
        self.job_status=''

    def cancel_download(self):
        self._cancel_job();self.job_status='Update cancelled. You can prepare a fresh package.';self._job_widgets()

    def _current_job(self,serial,release):
        return self.alive and self.window is not None and serial==self.job_serial and release==self.release

    def begin_download(self):
        if self.worker_running or self.downloading or self.prepared or not self.window or not self._eligible():return
        self._cancel_job();self.downloading=True;self.worker_running=True
        serial=self.job_serial;release=self.release;installation=self.installation
        cancel=threading.Event();self.cancel_event=cancel
        self.job_status='Downloading the release package and verifying SHA-256…';self._job_widgets()
        def progress(received,total):GLib.idle_add(self._progress,serial,release,received,total)
        def work():
            verified=None;prepared=None;error=''
            try:
                verified=self.download(release,self.cache,cancel=cancel,progress=progress)
                if not cancel.is_set():prepared=self.prepare(verified,installation,directory=self.cache)
                if cancel.is_set() and prepared:self._disarm(prepared);prepared=None
            except Exception as failure:error=_failure_detail(failure)
            finally:
                if verified:
                    try:verified.cleanup()
                    except Exception as failure:
                        if not error:
                            error = _Notice('Could not clean the download cache: {message0}',
                                            message0=_failure_detail(failure))
            GLib.idle_add(self._download_complete,serial,release,prepared,error)
        threading.Thread(target=work,name='RatioLab-update-download',daemon=True).start()

    def _progress(self,serial,release,received,total):
        if self._current_job(serial,release) and self.progress_bar:
            if total:self.progress_bar.set_fraction(min(1,received/total))
            else:self.progress_bar.pulse()
            self.progress_bar.set_text(f'{received/1048576:.1f} MiB'+(f' / {total/1048576:.1f} MiB' if total else ''))
        return False

    def _download_complete(self,serial,release,prepared,error):
        self.worker_running=False
        if not self._current_job(serial,release):
            if prepared:self._disarm(prepared)
            if self.alive and self.window:self._job_widgets()
            return False
        self.downloading=False;self.cancel_event=None
        if error:
            if prepared:self._disarm(prepared)
            self.job_status = _Notice('Update preparation failed: {message0}', message0=error)
        elif prepared:
            self.prepared=prepared
            self.job_status='Package verified. Preparing the installation handoff.'
            self._monitor(prepared,serial,release)
        else:self.job_status='Update cancelled.'
        self._job_widgets()
        if self.prepared:self.install()
        return False

    def _monitor(self,prepared,serial,release):
        # status() is bounded and read-only; the helper alone performs the I/O.
        def poll():
            if not self._current_job(serial,release) or self.prepared is not prepared:
                self.helper_timer=0;return False
            try:status=_Notice(prepared.status())
            except Exception as error:status=_Notice('status unavailable: {arg0}', arg0=str(error))
            if status in ('ready','running'):return True
            self.helper_timer=0
            self._disarm(prepared);self.prepared=None;self.install_pending=False;self.job_serial+=1
            if status=='opened':
                self.job_status='Package opened. Follow the system installer to complete the update.'
            elif status=='setup-completed':self.job_status='Setup completed. Follow its completion instructions.'
            else:
                self.job_status = _Notice(
                    'Update helper stopped: {message0}. Choose Update now to prepare a fresh package. Log: {arg1} Result: {arg2}',
                    message0=status, arg1=str(prepared.log_path), arg2=str(prepared.result_path))
            self._job_widgets();return False
        self.helper_timer=GLib.timeout_add(250,poll)

    def install(self):
        prepared=self.prepared
        if not prepared or self.install_pending:return
        serial=self.job_serial;release=self.release
        def current():return self._current_job(serial,release) and self.prepared is prepared
        def fail(error):
            self._disarm(prepared)
            if current():
                self.prepared=None;self.install_pending=False;self.job_serial+=1
                self.job_status = _Notice('Could not start the update: {message0} Log: {arg1}',
                                          message0=_failure_detail(error), arg1=str(prepared.log_path))
                self._job_widgets()
        if not prepared.installation.requires_exit:
            try:prepared.launch()
            except Exception as error:fail(error);return
            self.install_pending=True;self.job_status='Opening the verified package through the system installer…'
            self._job_widgets();return
        if not callable(getattr(self.app,'protect_all',None)) or not callable(getattr(self.app,'finish_close_project',None)):
            fail('This window cannot safely close the current project.');return
        if getattr(self.app,'busy',False) or getattr(self.app,'project_dialog',None):
            fail('Finish the current operation before installing.');return
        # All documents must be approved while this exact job is still current.
        def accepted():
            if not current():return
            self.install_pending=True
            def arm():
                if not current():raise RuntimeError('The prepared update is no longer current')
                # Close auxiliary windows while the project remains usable if
                # one refuses to close. The updater closes with the main window.
                auxiliary=[window for window in self.app.get_windows()
                           if window is not self.app.win and window is not self.window]
                prepared.launch()
                # Normal main-window unrealize must not disarm this accepted job.
                self.prepared=None
                for window in auxiliary:
                    window.destroy()
                    if window.get_visible():raise RuntimeError('An application window could not be closed')
            try:
                if not self.app.finish_close_project(before_close=arm):
                    raise RuntimeError('The project could not be closed')
                self.app.quit()
            except Exception as error:
                self._disarm(prepared)
                if self.alive:
                    self.prepared=None;self.install_pending=False;self.job_serial+=1
                    self.job_status = _Notice('Could not close for update: {message0} Log: {arg1}',
                                              message0=_failure_detail(error), arg1=str(prepared.log_path))
                    self._job_widgets()
        self.install_pending=True;self._job_widgets()
        def cancelled():
            self._disarm(prepared)
            if current():
                self._cancel_job()
                self.job_status='Update cancelled. Your project is still open. Choose Update now to retry.'
                self._job_widgets()
        try:self.app.protect_all(accepted,cancelled=cancelled,current=current)
        except Exception as error:fail(error)
