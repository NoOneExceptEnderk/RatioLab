# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK project lifecycle. Delayed answers belong to one activation and revision."""
from collections import deque
from copy import deepcopy
from math import isfinite
from pathlib import Path
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gio, GLib, Gdk, Pango
import app_paths
from language_ui import accessible_label
from geometry import FAMILIES, VARIANTS, editor_defaults, generate
from project_document import Document, atomic_json, equivalent
from project_archive import read_project, write_project
from project_tabs import Tabs
from gui_workflow import (numeric_value, numeric_snapshot_text, numeric_is_automatic,
                          set_numeric_value)


def _project_filter(dialog):
    formats = Gtk.FileFilter()
    formats.set_name('RatioLab (*.rtlb, *.json)')
    for suffix in ('rtlb', 'json'):
        formats.add_suffix(suffix)
    dialog.add_filter(formats)


class ProjectActions:
    _protecting = False
    _close_card = None

    def init_projects(self):
        self.raw_edits = getattr(self, 'raw_edits', {})
        self.automatic_edits = getattr(self, 'automatic_edits', {})
        self.project_restoring = False
        self.project_dialog = None
        self._pending_opens = deque()
        self._open_blocker = None
        self.tabs = Tabs(app_paths.data_dir()/'projects')
        self.document = Document(self.project_snapshot())
        self.tabs.add(self.document)
        self.project_store = self.tabs.select(self.document.identity).store
        self.initial_view = self.view_state()
        self.remember_valid_design()
        self.project_alive = True
        self.win.connect('close-request', self.close_project)
        self.update_document()
        self.recovery_idle = GLib.idle_add(self.offer_recovery)
        def removed(*args):
            self.project_alive = False
            self._pending_opens.clear()
            if self.pending:
                GLib.source_remove(self.pending)
                self.pending = 0
            if self.recovery_idle:
                GLib.source_remove(self.recovery_idle)
                self.recovery_idle = 0
        self.win.connect('unrealize', removed)

    def remember_valid_design(self):
        """Keep reconstruction data, not a second scene or GL context."""
        if self.design is not None and self.canvas.motion_valid:
            from geometry_quality import project
            self.tabs.active.last_valid = deepcopy(project(self.design))

    def _replace_document(self, document):
        tab = self.tabs.replace_active(document)
        self.document, self.project_store = tab.document, tab.store
        self.stage_ui.manager_view = None
        self.remember_valid_design()

    def _leave_tab(self):
        ui, canvas = self.stage_ui, self.canvas
        self.workspace_plane.finish()
        canvas.set_motion_playing(False)
        self.cancel_motion_rate_drag()
        ui.release_manager()
        snapshot = self.project_snapshot()
        if self.document.record(snapshot) or getattr(self, 'motion_document_pending', 0):
            self.flush_motion_document()
        self.document.barrier()
        self._motion_rate_transaction = None
        self.invalidate_geometry_request()
        self.stop_geometry_timer()
        self.empty_fields.discard()
        self.parameter_help.close()
        self.tooth_tips.close()
        self.export_feedback.dismiss()
        for panel in tuple(self.tools.panels.values()):
            panel.close()
        self.components.restore()
        self.interference.restore_view()
        canvas.clear_tooth_detail()
        canvas.drag_end()
        if canvas._returning_from_detail:
            canvas.finish_camera_transition()
        canvas.cancel_camera_transition()
        self.tabs.active.view = dict(
            stage=ui.active, overview=ui.overview, manager=ui.manager_view,
            neighbours={key: check.get_active() for key, check in ui.neighbours.items()},
            mixed=self.mixed_editor.selected if self.mixed_editor else 3,
            before_chain=getattr(ui, 'support_before', None),
            before_mixed=getattr(self, '_support_before_mixed', None),
            differential=getattr(self, '_differential_supports_shown', False),
            filters=self.view_state(), camera=canvas.camera_state(),
            orientation=next((k for k, b in self.view_buttons.items() if b.get_active()), 'custom'),
            phase=canvas.motion_phase, enabled=canvas.motion_enabled,
            raw=deepcopy(self.raw_edits), automatic=deepcopy(self.automatic_edits),
            editing=self.motion_rate_editing, revision=self.document.revision,
            reverse_at_zero=self.motion_direction.get_active())
        # A speed change can leave different angular offsets on every axis.
        # Retain only the continuity inputs, never meshes or cached poses.
        plan = canvas.motion_plan
        if plan and (any(plan.coordinate_offsets.values()) or any(plan.angular_offsets.values())):
            from motion import MotionPlan
            self.tabs.active.view['continuity'] = MotionPlan(
                coordinate_rates=plan.coordinate_rates.copy(), coordinate_offsets=plan.coordinate_offsets.copy(),
                angular_rates=plan.angular_rates.copy(), angular_offsets=plan.angular_offsets.copy())

    def _bind_tab(self, key):
        tab = self.tabs.select(key)
        self.document, self.project_store = tab.document, tab.store
        view, ui, canvas = tab.view, self.stage_ui, self.canvas
        snapshot = self.document.current
        # Equivalent typed text may have been intentionally omitted from history.
        if view.get('revision') == self.document.revision:
            snapshot.update(raw=view['raw'], automatic=view['automatic'])
        self.design = self.last_valid_family = None
        canvas.set_design(None)
        canvas.motion_enabled = False
        self.undo_reset.set_visible(False)
        # A family change normally restores the support filter from the
        # preceding editor. These return values belong to the outgoing tab.
        if hasattr(ui, 'support_before'):
            del ui.support_before
        if hasattr(self, '_support_before_mixed'):
            del self._support_before_mixed
        self._differential_supports_shown = view.get('differential', False)
        if view.get('before_chain') is not None:
            ui.support_before = view['before_chain']
        if view.get('before_mixed') is not None:
            self._support_before_mixed = view['before_mixed']
        ui.manager_view = view.get('manager')
        ui.overview = view.get('overview', False)
        for side, check in ui.neighbours.items():
            check.set_active(view.get('neighbours', {}).get(side, True))
        self.restore_view_state(view.get('filters', self.initial_view))
        previous_model = tab.last_valid
        self.restore_project_snapshot(snapshot, stage=view.get('stage', 0))
        if self.mixed_editor:
            self.mixed_editor.select(min(view.get('mixed', 3), self.mixed_editor.count))
        if 'editing' in view:
            self.motion_rate_editing = view['editing']
        if self.design is None:
            if tab.last_valid:
                # The draft stays in the editor. Only the canvas sees the
                # fallback, so export and analysis cannot use it as current.
                canvas.set_design(self.checked_config(tab.last_valid))
                self.last_valid_family = self.family
                canvas.invalidate_motion()
                self.update_metrics(canvas.design)
                self.warning_context.set_text(
                    '! Export blocked · preview and results show the last valid configuration.')
            else:
                from result_controls import clear
                clear(self.metric_cards)
                self._result_shape = None
            ui.display()
        if view:
            canvas.apply_camera_frame(view['camera'])
            canvas.cancel_camera_transition()
            canvas.emit('view-changed', view['orientation'])
            canvas.motion_phase, canvas.motion_enabled = view['phase'], view['enabled']
            if canvas.design and 'continuity' in view and tab.last_valid == previous_model:
                from motion import build_plan
                canvas.motion_plan = build_plan(canvas.design, view['continuity'], canvas.motion_phase)
        else:
            canvas.view('iso')
            canvas.finish_camera_transition()
        canvas.emit('motion-state')
        canvas.queue_render()

    def _modal_window(self, ignore=None):
        return next((w for w in Gtk.Window.list_toplevels()
                     if w is not ignore and w.get_visible() and w.get_modal() and
                     (w.get_application() is self or w.get_transient_for() is self.win)), None)

    def activate_tab(self, key: str, *, incoming=False, prompt=None) -> bool:
        """Switch the shared editor, committing a first binding only after it succeeds."""
        if (not self.project_alive or self.busy or self.project_dialog or self.project_restoring
                or getattr(self, 'closing_project', False) or key not in self.tabs.by_id
                or self._modal_window(ignore=prompt)):
            return False
        previous = self.document.identity
        if key == previous:
            return True
        try:
            self._leave_tab()
            self._bind_tab(key)
            if incoming:
                self._normalize_incoming()
            self.update_document(require_checkpoint=incoming and self.document.dirty)
        except Exception as error:
            if self.tabs.active.document.identity != previous:
                self._bind_tab(previous)
                self.update_document()
            self.status_text(f'Configuration could not be loaded: {error}')
            return False
        return True

    def _normalize_incoming(self):
        # GTK supplies derived fields and defaults. A file must render;
        # a recovered draft may legitimately have incomplete numbers.
        draft = self.document.dirty
        if not draft and self.design is None:
            raise ValueError('The project could not be displayed.')
        self.document.reconcile(self.project_snapshot())
        if not draft:
            self.document.clean = self.document.current
        elif not self.document.dirty:
            raise ValueError('No unsaved changes in recovery')

    def _admit_document(self, document):
        tab = self.tabs.add(document)
        if self.activate_tab(document.identity, incoming=True):
            return True
        self.tabs.drop(document.identity)
        tab.store.session.unlink(missing_ok=True)
        return False

    def collect_fields(self):
        """Read each entry independently: one incomplete value cannot erase others."""
        values = dict(self.values.get(self.family, editor_defaults(self.family)))
        values.update(getattr(self, 'option_values', {}))
        from precise_numbers import attach
        raw = dict(getattr(self, 'raw_edits', {}).get(self.family, {}))
        automatic = set(getattr(self, 'automatic_edits', {}).get(self.family, []))
        for key, widget in self.inputs.items():
            if not widget.get_sensitive():
                # Derived displays are recomputed, rather than user edits. Keep
                # any earlier manual text separately for a return to manual mode.
                values.pop(key, None)
                continue
            raw[key] = numeric_snapshot_text(widget)
            if numeric_is_automatic(widget):
                automatic.add(key)
            else:
                automatic.discard(key)
            try:
                value = numeric_value(widget)
                if isfinite(value):
                    attach(values,key,value)
            except ValueError:
                pass
        if hasattr(self, 'motion_rpm'):
            attach(values,'input_rpm',self.motion_rpm)
            raw['input_rpm'] = numeric_snapshot_text(self.motion_speed_text)
            if numeric_is_automatic(self.motion_speed_text):
                automatic.add('input_rpm')
            else:
                automatic.discard('input_rpm')
            try:
                number = numeric_value(self.motion_speed_text)
                if isfinite(number):
                    attach(values,'input_rpm',number)
            except ValueError:
                pass
        if self.family in VARIANTS:
            variants = self.parallel_tooth_keys if self.family == 'parallel' else list(VARIANTS[self.family])
            index = self.variant_selector.get_selected()
            if index < len(variants):
                values['variant'] = variants[index]
        self.values[self.family] = values
        if not hasattr(self, 'raw_edits'):
            self.raw_edits = {}
        self.raw_edits[self.family] = raw
        if not hasattr(self, 'automatic_edits'):
            self.automatic_edits = {}
        self.automatic_edits[self.family] = sorted(automatic.intersection(raw))
        return values

    def project_snapshot(self):
        self.collect_fields()
        result=deepcopy(dict(family=self.family, values=self.values, raw=self.raw_edits,
                             automatic=self.automatic_edits))
        if getattr(self, 'stage_ui', None) and self.stage_ui.rows:
            result = self.stage_ui.snapshot()
        if getattr(self, 'inactive_planetary', None):
            result['inactive_planetary'] = deepcopy(self.inactive_planetary)
        if getattr(self,'quality',None):result['quality']=deepcopy(self.quality)
        if getattr(self,'component_sheets',None):result['component_sheets']=deepcopy(self.component_sheets)
        return result

    def project_changed(self, group=None, *, complete_group=False):
        if not hasattr(self, 'document') or not self.project_alive or self.project_restoring or self.building:
            return
        snapshot = self.project_snapshot()
        if snapshot.get('stages') and group is not None:
            group = (self.stage_ui.active, group)
        if hasattr(self, 'interference'):self.interference.changed(snapshot)
        if hasattr(self, 'combination_search'):self.combination_search.changed(snapshot)
        if hasattr(self, 'components'):self.components.changed(snapshot)
        if hasattr(self, 'gear_measurement'):self.gear_measurement.changed(snapshot)
        if hasattr(self, 'backlash'):self.backlash.changed(snapshot)
        if self.document.record(snapshot, group, complete_group=complete_group):
            if self._geometry_waiting:
                self.invalidate_geometry_request()
            self.undo_reset.set_visible(False)
            self.update_document()

    def project_reconcile_token(self):
        if not hasattr(self, 'document') or not self.project_alive or self.project_restoring:
            return None
        return self.document.token if equivalent(self.project_snapshot(), self.document.current) else None

    def reconcile_project(self, token):
        if token is not None and self.document.token == token:
            if self.document.reconcile(self.project_snapshot()):
                self.update_document()

    def settle_project(self):
        # Commit adjustments before a dialog captures its revision token. Later
        # focus loss must not apply the same numeric edit after that snapshot.
        # The numeric binder preserves invalid and incomplete entry text.
        for widget in tuple(self.inputs.values()):
            if widget.get_sensitive():
                widget.update()
        self.project_changed()
        self.refresh()

    def update_document(self, *, require_checkpoint=False):
        if not self.project_alive:
            return
        d = self.document
        for attr, controller in (('reader_window', 'reader'), ('bom_window', 'bom')):
            window = getattr(self, attr, None)
            if window is not None and not getattr(window, controller).valid():
                window.close()
        self.undo_button.set_sensitive(d.index > 0 and not self.busy)
        self.redo_button.set_sensitive(d.index+1 < len(d.states) and not self.busy)
        self.recovery_error = None
        try:
            self.project_store.checkpoint(d)
        except (OSError, ValueError) as error:
            if require_checkpoint:
                raise
            self.recovery_error = str(error)
            self.status_text(f'Session recovery could not be updated: {error}')
        self.update_project_caption()

    def update_project_caption(self, *, title_only=False):
        from ui_language import translate
        d = self.document
        language = self.language.language
        name = self.tabs.active.title(translate('Untitled', language))
        dirty = d.dirty
        self.win.set_title(f'{"• " if dirty else ""}{name} — RatioLab')
        if title_only:
            return
        self.project_title.set_text('RatioLab · '+name)
        label = translate('Unsaved changes' if dirty else 'Saved' if d.path else 'Never saved', language)
        if d.path:
            label += ' · ' + str(d.path)
        if self.recovery_error:
            label += translate(' · Recovery unavailable', language)
        self.document_label.set_text(label)
        self.document_label.set_tooltip_text(self.recovery_error or (str(d.path) if d.path else name))

    def restore_project_snapshot(self, snapshot, *, stage=None, replacing=False):
        if hasattr(self, 'components'):self.components.invalidate()
        if hasattr(self, 'gear_measurement'):self.gear_measurement.invalidate()
        if hasattr(self, 'backlash'):self.backlash.invalidate()
        if hasattr(self, 'interference'):self.interference.invalidate('Document replaced · run a new check')
        if hasattr(self, 'combination_search'):self.combination_search.invalidate('Document replaced · run a new search')
        self.project_restoring = True
        try:
            from geometry_quality import normalize
            from precise_numbers import restore
            self.quality = normalize(snapshot.get('quality'))
            from component_sheets import normalize as normalize_sheets
            self.component_sheets = normalize_sheets(snapshot.get('component_sheets'))
            self.family = snapshot['family']
            # JSON recovery has plain floats plus an exact source map. Rebuild
            # their numeric backing before creating any entry or RPM control.
            self.values = {family: restore(values) for family, values in
                           deepcopy(snapshot['values']).items()}
            self.raw_edits = deepcopy(snapshot['raw'])
            self.automatic_edits = deepcopy(snapshot.get('automatic', {}))
            self.inactive_planetary = deepcopy(snapshot.get('inactive_planetary'))
            if self.inactive_planetary:
                fields = self.inactive_planetary['values']
                fields['planetary'] = restore(fields['planetary'])
            self.building = True
            self._restoring_rpm_rejection = snapshot.get('rpm_rejected', False)
            if hasattr(self, 'stage_ui'):
                self.stage_ui.restore(snapshot, stage=stage)
            self.selector.set_selected(list(FAMILIES).index(self.family))
            self.make_fields()
            if not replacing:
                self.remember_valid_design()
        finally:
            self._restoring_rpm_rejection = False
            self.building = False
            self.project_restoring = False

    def restore_raw_fields(self):
        from precise_numbers import from_text
        def automatic_number(widget, text):
            # Snapshot text is only a representation: expression-backed values
            # may have a rounded float string here. Keep the backing installed
            # from the source map when this is still its automatic display.
            if numeric_is_automatic(widget) and numeric_snapshot_text(widget) == text:
                return numeric_value(widget)
            return from_text(text)

        automatic = set(getattr(self, 'automatic_edits', {}).get(self.family, []))
        for key, value in getattr(self, 'raw_edits', {}).get(self.family, {}).items():
            if key in self.inputs and self.inputs[key].get_sensitive():
                widget = self.inputs[key]
                if key in automatic:
                    try:
                        number = automatic_number(widget, value)
                        if isfinite(number):
                            set_numeric_value(widget, number)
                            continue
                    except ValueError:
                        pass
                widget.set_text(value)
            elif key == 'input_rpm' and hasattr(self, 'motion_rpm'):
                self.motion_rate_editing = key not in automatic
                try:
                    number = (automatic_number(self.motion_speed_text, value) if key in automatic
                              else from_text(value))
                    low, high = self.motion_rate_limits
                    if not isfinite(number) or not low <= number <= high:
                        raise ValueError('Input speed is outside its allowed range.')
                    if key in automatic:
                        set_numeric_value(self.motion_speed_text, number)
                    else:
                        self.motion_speed_text.set_text(value)
                    self.motion_rpm = number
                except ValueError:
                    self.motion_speed_text.set_text(value)
                    self.motion_rate_editing = True
                    if (self.project_restoring and getattr(self, 'stage_ui', None) and self.stage_ui.rows
                            and not self._restoring_rpm_rejection):
                        continue
                    self.motion_input_invalid = True
                    self.motion_rate_error.set_text('Complete a valid input speed.')
                    self.motion_rate_error.set_visible(True)

    def undo_project(self, *args):
        if self.busy:
            return
        self.project_changed()
        self.undo_reset.set_visible(False)
        self.restore_project_snapshot(self.document.undo())
        self.update_document()

    def redo_project(self, *args):
        if self.busy:
            return
        self.project_changed()
        self.undo_reset.set_visible(False)
        self.restore_project_snapshot(self.document.redo())
        self.update_document()

    def config(self):
        # Generation validates finite numbers, enum choices and geometric constraints.
        values = self.read_values()
        from geometry_quality import project,with_quality
        current=getattr(self,'design',None)
        if getattr(self, 'stage_ui', None) and self.stage_ui.rows:
            checked, _ = self.stage_ui.generate(values)
        else:
            checked=with_quality(current,getattr(self,'quality',{})) if current and current.family==self.family and current.values==values else generate(self.family,values,quality=getattr(self,'quality',{}))
        result = project(checked)
        from component_sheets import normalize as normalize_sheets
        metadata = normalize_sheets(self.stage_ui.mapped_sheets(checked) if checked.stages
                                    else getattr(self, 'component_sheets', {}))
        if metadata:result['component_sheets'] = metadata
        return result

    def checked_config(self, obj):
        import stage_chain
        if isinstance(obj, dict) and obj.get('format') == stage_chain.PROJECT_FORMAT:
            return stage_chain.from_project(obj)
        if not isinstance(obj, dict) or obj.get('format') != 'solidcraft-riduttori/1':
            raise ValueError('Unknown configuration format')
        family = obj.get('family')
        if family not in FAMILIES:
            raise ValueError('Unsupported reducer: '+str(family))
        if not isinstance(obj.get('parameters'), dict):
            raise ValueError('Configuration parameters must be an object')
        from component_sheets import normalize as normalize_sheets
        normalize_sheets(obj.get('component_sheets'))
        from kinematics import migrate_saved_parameters
        return generate(family, migrate_saved_parameters(family, obj['parameters']), quality=obj.get('quality'))

    @staticmethod
    def _config_snapshot(obj, checked):
        snapshot = dict(family=checked.family, values={checked.family: checked.values}, raw={})
        if checked.stages is not None:
            from stage_ui import projection
            snapshot = projection(checked.stages)
        if checked.quality:snapshot['quality']=checked.quality
        if obj.get('component_sheets'):snapshot['component_sheets']=deepcopy(obj['component_sheets'])
        return snapshot

    def load_config_data(self, obj, path=None):
        if path:
            owner = self.tabs.owner(path)
            if owner is not None and owner is not self.tabs.active:
                raise ValueError('Project already open')
        checked = self.checked_config(obj)
        old = self.project_snapshot() if hasattr(self, 'document') else None
        snapshot = self._config_snapshot(obj, checked)
        if checked.stages is not None:
            self.stage_ui.rows = None
            self.stage_ui.active, self.stage_ui.overview = 0, False
            self.stage_ui.prepared = checked
        try:
            self.restore_project_snapshot(snapshot, replacing=True)
            if self.design is None:
                raise ValueError('The project could not be displayed.')
        except Exception:
            if hasattr(self, 'stage_ui'):
                self.stage_ui.prepared = None
            if old:
                self.restore_project_snapshot(old)
            raise
        finally:
            if hasattr(self, 'stage_ui'):
                self.stage_ui.prepared = None
        self._replace_document(Document(self.project_snapshot(), path))
        if hasattr(self, 'combination_search') and self.design:
            self.combination_search.refreshed(self.design)
        if hasattr(self,'components') and self.design:self.components.refreshed(self.design)
        if hasattr(self,'gear_measurement') and self.design:self.gear_measurement.refreshed(self.design)
        if hasattr(self,'backlash') and self.design:self.backlash.refreshed(self.design)
        self.update_document()
        if path:
            self.remember_project(path)

    def remember_project(self, path):
        try:
            self.project_store.remember(path)
        except OSError as error:
            self.status_text(f'Project ready; recent files could not be updated: {error}')

    def new_tab(self) -> None:
        obj = dict(format='solidcraft-riduttori/1', family='parallel', parameters=editor_defaults('parallel'))
        try:
            self._open_config(obj)
        except Exception as error:
            self.status_text(f'Configuration could not be loaded: {error}')

    def _open_config(self, obj, path=None):
        checked = self.checked_config(obj)
        document = Document(self._config_snapshot(obj, checked), path)
        if self._admit_document(document) and path:
            self.remember_project(path)

    def request_open(self, path: Path) -> None:
        if self.project_alive and not getattr(self, 'closing_project', False):
            self._pending_opens.append(Path(path).absolute())
            if self.project_restoring:
                GLib.idle_add(self.drain_opens, priority=GLib.PRIORITY_DEFAULT)
            else:
                self.drain_opens()

    def drain_opens(self) -> None:
        """Hold paths, never parsed projects: files can change while a dialog is up."""
        while self._pending_opens and self.project_alive and not getattr(self, 'closing_project', False):
            if self._protecting or self.busy or self.project_restoring or self._open_blocker is not None:
                return
            modal = self.project_dialog or self._modal_window()
            if modal:
                self._open_blocker = modal
                def resume(window, *_):
                    window.disconnect(handler)
                    self._open_blocker = None
                    # Allow the dialog's response to finish or open a successor.
                    GLib.idle_add(self.drain_opens, priority=GLib.PRIORITY_DEFAULT)
                signal = 'response' if isinstance(modal, Gtk.NativeDialog) else 'unmap'
                handler = modal.connect(signal, resume)
                return
            path = self._pending_opens.popleft()
            try:
                owner = self.tabs.owner(path)
                if owner is not None:
                    if self.activate_tab(owner.document.identity):
                        self.remember_project(owner.document.path)
                else:
                    self._open_config(read_project(path), path)
                if self.home.page.get_visible() and self.tabs.owner(path) is self.tabs.active:
                    self.home.hide()
            except Exception as error:
                self.status_text(f'Configuration could not be loaded: {error}')

    def current_answer(self, token):
        if not self.project_alive or self.tabs.stamp() != token:
            return False
        # Record any uncommitted widget edit before comparing a dialog's token.
        # Equal saved parameters cannot make a reply from another revision current.
        self.project_changed()
        if self.tabs.stamp() != token or self.busy:
            self.status_text('The document changed while the dialog was open. Please try again.')
            return False
        return True

    def message_dialog(self, title, detail, choices, callback):
        dialog = Gtk.MessageDialog(transient_for=self.win, modal=True, text=title,
                                   secondary_text=detail)
        for label, code in choices:
            dialog.add_button(label, code)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        self.project_dialog = dialog
        def response(widget, code):
            if self.project_dialog is not widget:
                return
            self.project_dialog = None
            widget.destroy()
            callback(code)
        dialog.connect('response', response)
        dialog.present()
        return dialog

    def recovery_popup(self, title, detail, choices, callback, *, explanation=None, literal_error=False):
        """Present recovery with workspace styling and a non-destructive close."""
        dialog = Gtk.Dialog(title=title, application=self, transient_for=self.win,
                            modal=True, destroy_with_parent=True, use_header_bar=False,
                            default_width=520, resizable=False,
                            css_classes=['reducers', 'recovery-popup'])
        header = Gtk.Box(spacing=12, css_classes=['recovery-heading'])
        header.append(Gtk.Label(label=title, xalign=0, hexpand=True, wrap=True,
                                wrap_mode=Pango.WrapMode.WORD_CHAR,
                                css_classes=['step-title']))
        close = Gtk.Button(label='×', tooltip_text='Close dialog', css_classes=['flat'])
        accessible_label(self, close, 'Close dialog')
        close.connect('clicked', lambda *_: dialog.response(Gtk.ResponseType.CANCEL))
        header.append(close)
        handle = Gtk.WindowHandle()
        handle.set_child(header)
        dialog.set_titlebar(handle)
        body = dialog.get_content_area()
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                          css_classes=['recovery-detail'])
        if explanation is None:
            # Older callers supply a single string with an optional final message.
            lines = detail.rsplit('\n', 1)
            detail = None if lines[0] == 'Untitled project' else lines[0]
            if len(lines) == 2:
                explanation = '\n' + lines[1]

        def detail_row(text):
            label = Gtk.Label(label=text, xalign=0, wrap=True,
                              wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=55)
            details.append(label)
            return label

        # A real path may contain newlines or match a catalog entry.
        name = detail_row(str(detail) if detail is not None else 'Untitled project')
        name._ratiolab_no_translate = detail is not None
        if literal_error:
            # The OS diagnostic can contain the same filename again.
            detail_row(explanation)._ratiolab_no_translate = True
        elif explanation is not None:
            # The catalog stores the recovery explanation with its newline.
            message = detail_row(explanation.lstrip('\n'))
            message._ratiolab_source_label = explanation
            message._ratiolab_label_transform = lambda value: value.lstrip('\n')
        body.append(details)
        body.append(Gtk.Separator())
        actions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                              min_children_per_line=1, max_children_per_line=3,
                              column_spacing=8, row_spacing=8,
                              css_classes=['recovery-actions'])
        body.append(actions)
        initial_focus = close
        for label, code in choices:
            button = Gtk.Button(label=label, hexpand=True,
                                css_classes=['primary'] if code == Gtk.ResponseType.ACCEPT else [])
            button.connect('clicked', lambda _, value=code: dialog.response(value))
            actions.append(button)
            button.get_parent().set_focusable(False)
            if code == Gtk.ResponseType.CANCEL:
                dialog.set_default_widget(button)
                initial_focus = button
        self.project_dialog = dialog
        def response(widget, code):
            if self.project_dialog is not widget:
                return
            self.project_dialog = None
            widget.destroy()
            callback(code)
        dialog.connect('response', response)
        def close_requested(*_):
            dialog.response(Gtk.ResponseType.CANCEL)
            return True
        dialog.connect('close-request', close_requested)
        keys = Gtk.EventControllerKey()
        def key_pressed(_, key, *args):
            if key != Gdk.KEY_Escape:
                return False
            dialog.response(Gtk.ResponseType.CANCEL)
            return True
        keys.connect('key-pressed', key_pressed)
        dialog.add_controller(keys)
        dialog.present()
        initial_focus.grab_focus()
        return dialog

    def protect_document(self, continuation, cancelled=None, *, prompt=None, valid=None):
        if self.busy or self.project_dialog:
            self.status_text('Finish the current operation before replacing or closing the project.')
            if cancelled:cancelled()
            return
        self.settle_project()
        self.document.barrier()
        token = self.tabs.stamp()
        if not self.document.dirty:
            continuation()
            return
        def answer(code):
            if not self.current_answer(token) or (valid and not valid()):
                if cancelled:cancelled()
                return
            if code == Gtk.ResponseType.REJECT:
                continuation()
            elif code == Gtk.ResponseType.ACCEPT:
                self.save_project(after=continuation, cancelled=cancelled, valid=valid)
            elif cancelled:cancelled()
        if prompt:
            prompt(answer)
            return
        self.message_dialog('Save changes to this project?',
            'Save the current configuration, discard its edits, or cancel to keep working.',
            [('Cancel', Gtk.ResponseType.CANCEL), ('Discard', Gtk.ResponseType.REJECT),
             ('Save', Gtk.ResponseType.ACCEPT)], answer)

    def new_project(self, *args):
        if not (self.busy or self.project_dialog or self._protecting or self._modal_window()):
            self.new_tab()

    def close_active_project(self, *args):
        self.close_tab(self.document.identity)

    def close_tab(self, key: str) -> None:
        tabs = self.tabs
        if key not in tabs.by_id or self._protecting:
            return
        if len(tabs.by_id) == 1:
            self.close_project()
            return
        original = self.document.identity
        keys = list(tabs.by_id)
        index = keys.index(key)
        neighbour = keys[index+1] if index+1 < len(keys) else keys[index-1]
        target = tabs.by_id[key]

        def restore():
            if original in tabs.by_id and self.document.identity != original:
                self.activate_tab(original)

        def remove():
            # Keep both the document and its recovery until the next viewer works.
            destination = original if key != original else neighbour
            token = target.document.token
            if self.document.identity != destination and not self.activate_tab(destination):
                return
            if target.document.token != token:
                self.status_text('The document changed while the dialog was open. Please try again.')
                return
            try:
                target.store.session.unlink(missing_ok=True)
            except OSError as error:
                self.status_text(f'Could not clear session recovery: {error}')
                return
            tabs.drop(key)

        self._protect_tabs([key], remove, restore, 'Close project')

    def protect_all(self, continuation, cancelled=None, *, current=None) -> None:
        context = 'Update RatioLab' if current else 'Exit RatioLab'
        self._protect_tabs(list(self.tabs.by_id), continuation, cancelled, context, current)

    def _protect_tabs(self, keys, continuation, cancelled, context, current=None):
        """Only collect decisions here. Cleanup belongs to the accepted continuation."""
        if (self._protecting or not self.project_alive or self.busy or self.project_dialog
                or getattr(self, 'closing_project', False) or self._modal_window()):
            if cancelled:
                cancelled()
            return
        from project_close_ui import CloseCard
        self._protecting = True
        original_keys = tuple(self.tabs.by_id)
        approved = {}

        def finish(accepted):
            if self._close_card:
                if self.project_dialog is self._close_card:
                    self.project_dialog = None
                self._close_card.destroy()
                self._close_card = None
            try:
                if accepted:
                    continuation()
                elif cancelled:
                    cancelled()
            finally:
                self._protecting = False
                if getattr(self, '_pending_opens', None):
                    self.drain_opens()

        def cancel():
            finish(False)

        def valid():
            return (self.project_alive and not self.busy and (current is None or current())
                    and tuple(self.tabs.by_id) == original_keys
                    and all(self.tabs.by_id[k].document.token == token for k, token in approved.items()))

        def advance():
            if not valid():
                cancel()
                return
            if not pending:
                finish(True)
                return
            key = pending.popleft()
            if self.document.identity != key and not self.activate_tab(key, prompt=self._close_card):
                cancel()
                return

            def accepted():
                approved[key] = self.document.token
                run(advance)

            def ask(answer):
                if self._close_card is None:
                    self._close_card = CloseCard(self, context, count)
                self._close_card.ask(self, count-len(pending), lambda code: run(answer, code))

            self.protect_document(accepted, cancel, prompt=ask, valid=valid)

        def run(callback, *args):
            try:
                callback(*args)
            except Exception as error:
                if not self._protecting:
                    raise
                cancel()
                self.status_text(str(error))

        def start():
            nonlocal count
            if getattr(self, 'home', None):
                self.home.hide()
            self.settle_project()
            for key in keys:
                document = self.tabs.by_id[key].document
                if document.dirty:
                    pending.append(key)
                else:
                    approved[key] = document.token
            count = len(pending)
            advance()

        pending = deque()
        count = 0
        run(start)

    def close_project(self, source=None, *_):
        if getattr(self, 'closing_project', False):
            return False
        # GTK ignores a recursive close() during close-request. If accepted
        # synchronously, let the original request close the window. A dialog
        # response or a keyboard action instead needs its own close().
        self._in_close_request = source is self.win
        try:
            self.protect_all(self.finish_close_project)
        finally:
            self._in_close_request = False
        return not getattr(self, 'closing_project', False)

    def finish_close_project(self, before_close=None):
        """Finish an accepted close without asking Save/Discard a second time.

        The updater's fast handoff runs only after recovery can be cleared.
        Its caller must use protect_all before reaching this continuation.
        """
        if not self.project_alive or self.busy or self.project_dialog:
            return False
        cleared = []

        def restore_recoveries():
            for tab in cleared:
                if tab.document.dirty:
                    try:
                        tab.store.checkpoint(tab.document)
                    except (OSError, ValueError) as error:
                        self.status_text(f'Session recovery could not be updated: {error}')

        try:
            for tab in self.tabs.by_id.values():
                tab.store.session.unlink(missing_ok=True)
                cleared.append(tab)
        except OSError as error:
            restore_recoveries()
            self.status_text(f'Could not clear session recovery: {error}')
            return False
        try:
            if before_close is not None:before_close()
            self.closing_project = True
            if getattr(self, '_in_close_request', False):
                return True
            self.win.close()
            if self.win.get_visible():
                raise RuntimeError('The project window could not be closed')
        except Exception:
            self.closing_project = False
            restore_recoveries()
            raise
        return True

    def save_dialog(self, *args):
        self.save_project()

    def save_config(self, *args):
        self.save_project()

    def save_as_dialog(self, *args):
        self.save_project(save_as=True)

    def save_project(self, save_as=False, after=None, path=None, cancelled=None, *, valid=None):
        if self.busy or self.project_dialog:
            if cancelled:cancelled()
            return
        self.settle_project()
        self.document.barrier()
        token = self.tabs.stamp()
        try:
            config = self.config()
        except Exception as error:
            self.status_text(f'Configuration could not be saved: {error}')
            if cancelled:cancelled()
            return
        def write(path):
            if not path or not self.current_answer(token) or (valid and not valid()):
                if cancelled:cancelled()
                return
            try:
                if self.tabs.owner(path, exclude=self.tabs.active):
                    raise ValueError('Project already open')
                if path.suffix.lower() == '.rtlb':
                    from project_thumbnail import render_preview
                    preview = render_preview(self.checked_config(config))
                    write_project(path, config, preview)
                else:
                    atomic_json(path, config)
            except Exception as error:
                self.status_text(f'Configuration could not be saved: {error}')
                if cancelled:cancelled()
                return
            self.document.mark_saved(path)
            self.update_document()
            self.status_text(f'Configuration saved: {path}')
            self.remember_project(path)
            if after:
                after()
            return True
        def destination(path):
            if path.suffix.lower() in ('.rtlb', '.json'):
                return write(path)
            # The chooser only checked the exact name entered by the user.
            target = path.with_name(path.name+'.rtlb')
            if target.exists() or target.is_symlink():
                from ui_language import translate
                tr = lambda label: translate(label, self.language.language)
                choices = [(tr('Cancel'), Gtk.ResponseType.CANCEL), (tr('Save'), Gtk.ResponseType.ACCEPT)]
                self.message_dialog(tr('Replace existing project?'), str(target), choices,
                                    lambda code: write(target if code == Gtk.ResponseType.ACCEPT else None))
                if self._close_card:
                    self.project_dialog.set_transient_for(self._close_card)
                return
            return write(target)
        if path is not None:
            return destination(Path(path).absolute())
        if self.document.path and not save_as:
            return write(self.document.path)
        dialog = Gtk.FileChooserNative(title='Save model configuration', transient_for=self._close_card or self.win,
            action=Gtk.FileChooserAction.SAVE, accept_label='Save', cancel_label='Cancel')
        from ui_language import localize_native_dialog
        localize_native_dialog(dialog, self.language.language)
        path = self.document.path
        _project_filter(dialog)
        dialog.set_current_name(path.with_suffix('.rtlb').name if path else f'{self.family}.rtlb')
        folder = path.parent if path else self.output_dir
        if folder.exists():
            dialog.set_current_folder(Gio.File.new_for_path(str(folder)))
        self.project_dialog = dialog
        def response(widget, code):
            if self.project_dialog is not widget:
                return
            self.project_dialog = None
            selected = widget.get_file() if code == Gtk.ResponseType.ACCEPT else None
            local = selected.get_path() if selected else None
            widget.destroy()
            if code == Gtk.ResponseType.ACCEPT:
                if local:
                    destination(Path(local))
                else:
                    self.status_text('No local project file selected. The document is unchanged.')
                    if cancelled:cancelled()
            elif cancelled:cancelled()
        # drain_opens must see the response before destroy disconnects it.
        dialog.connect_after('response', response)
        dialog.show()

    def open_project_path(self, path, token=None):
        if token is None or self.current_answer(token):
            self.request_open(path)

    def load_dialog(self, *args):
        if self.busy or self.project_dialog:
            return
        self.settle_project()
        token = self.tabs.stamp()
        dialog = Gtk.FileChooserNative(title='Open reducer configuration', transient_for=self.win,
            action=Gtk.FileChooserAction.OPEN, accept_label='Open', cancel_label='Cancel')
        from ui_language import localize_native_dialog
        localize_native_dialog(dialog, self.language.language)
        _project_filter(dialog)
        self.project_dialog = dialog
        def response(widget, code):
            if self.project_dialog is not widget:
                return
            self.project_dialog = None
            selected = widget.get_file() if code == Gtk.ResponseType.ACCEPT else None
            local = selected.get_path() if selected else None
            widget.destroy()
            if code == Gtk.ResponseType.ACCEPT:
                if local:
                    self.open_project_path(local, token)
                else:
                    self.status_text('No local project file selected. The document is unchanged.')
        # As for Save As, release any queued opens before destroying the chooser.
        dialog.connect_after('response', response)
        dialog.show()

    def show_recent(self, *args):
        if self.busy or self.project_dialog:
            return
        paths = self.project_store.recent()
        from ui_language import translate
        popup = Gtk.Window(title='Recent projects', application=self, transient_for=self.win, modal=True,
                           default_width=560, default_height=420)
        popup.add_css_class('reducers')
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        popup.set_child(scroll)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        scroll.set_child(box)
        if self.project_store.recent_error:
            box.append(Gtk.Label(label='Recent files could not be read: '+self.project_store.recent_error, wrap=True))
        elif not paths:
            box.append(Gtk.Label(label='No recent projects'))
        for path in paths:
            button = Gtk.Button()
            button._ratiolab_literal_tooltip = True
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            project = Path(path)
            status = '' if project.is_file() else ' · Missing'
            title = Gtk.Label(label=project.name + translate(status, self.language.language),
                              xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, css_classes=['action-title'])
            # Only the status is a message. The name can itself end in " · Missing".
            title._ratiolab_source_label = status
            title._ratiolab_label_transform = lambda value, name=project.name: name + value
            content.append(title)
            location = Gtk.Label(label=path, xalign=0, max_width_chars=55,
                                 ellipsize=Pango.EllipsizeMode.MIDDLE, css_classes=['muted'])
            location._ratiolab_no_translate = True
            content.append(location)
            button.set_child(content)
            button.set_tooltip_text(path)
            button.connect('clicked', lambda _, p=path: (popup.destroy(), self.open_project_path(p)))
            box.append(button)
        popup.present()

    def recover_tab(self, path: Path) -> bool:
        path = Path(path)
        if path not in self.tabs.recoveries():
            return False
        try:
            recovered = self.project_store.read_recovery(path, FAMILIES)
            if not recovered.dirty:
                raise ValueError('No unsaved changes in recovery')
            if recovered.path and self.tabs.owner(recovered.path):
                recovered.path = None
            if not self._admit_document(recovered):
                return False
        except Exception as error:
            self.status_text(f'Recovery could not be completed: {error}')
            return False
        # The new tab now owns a durable checkpoint. Failure to clear the
        # old record must not undo the restored work.
        try:
            path.unlink()
        except OSError as error:
            self.status_text(f'Could not clear session recovery: {error}')
        else:
            self.status_text('Interrupted session restored. Review the parameters before saving.')
        return True

    def offer_recovery(self):
        self.recovery_idle = 0
        if not self.project_alive or self.project_dialog or self.busy:
            return False
        candidates = self.tabs.recoveries()
        def next_record():
            if not candidates:
                return
            path = candidates.pop(0)
            try:
                recovered = self.project_store.read_recovery(path, FAMILIES)
                # Preflight options/UI construction is transactional during Restore.
                title = 'Recover an unsaved design'
                detail = recovered.path
                explanation = '\nIncomplete numeric edits are included.'
                literal_error = False
                choices = [('Keep for later', Gtk.ResponseType.CANCEL), ('Discard recovery', Gtk.ResponseType.REJECT), ('Restore', Gtk.ResponseType.ACCEPT)]
            except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError) as error:
                recovered = None
                title = 'A session recovery record cannot be read'
                detail = path.name
                explanation = str(error)
                literal_error = isinstance(error, OSError)
                choices = [('Keep for later', Gtk.ResponseType.CANCEL), ('Discard recovery', Gtk.ResponseType.REJECT)]
            token = self.tabs.stamp()
            def answer(code):
                if not self.current_answer(token):
                    return
                try:
                    if code == Gtk.ResponseType.REJECT:
                        path.unlink()
                    elif code == Gtk.ResponseType.ACCEPT and recovered:
                        self.recover_tab(path)
                except Exception as error:
                    self.status_text(f'Recovery could not be completed: {error}')
                next_record()
            self.recovery_popup(title, detail, choices, answer,
                                explanation=explanation, literal_error=literal_error)
        next_record()
        return False
