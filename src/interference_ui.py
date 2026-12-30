# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Revision-bound GTK controller. Analysis worker never accesses widgets."""
from copy import deepcopy
from collections import Counter
from math import pi
from pathlib import Path
from threading import Thread, Event
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk, GLib
from project_document import equivalent
from workspace_tools import actions, details, model_text
from interference import analyze, Settings
from gui_workflow import bind_numeric_spin, numeric_snapshot_text, set_numeric_value, choice_dropdown
from mesh_checks import (FIT_CLASSES, FIT_NOTE, FIT_SIGNS, classification, diameter_text, fit_lines,
                         iso_fit, meshing, nominal_contact, pair_key, pair_name, priority,
                         report_content, required_poses)
from mesh_plan_ui import Plan, caption, input_number, reveal


def label(text):
    return caption(text)


class Controller:
    def __init__(self,app,container):
        self.app=app;self.serial=0;self.cancel=None;self.thread=None;self.result=None;self.snapshot=None;self.design_key=None;self.alive=True;self.window=None;self.saved_view=None;self.page=0;self.revision=None
        self.choices = {}
        self.fit_revision = 0
        self.choice_token = None
        self.button=Gtk.Button(label='Check interference…')
        self.button.set_tooltip_text('Discrete 3D surface distance and interference check over the labelled kinematic period or finite working stroke')
        self.button.connect('clicked',lambda _:self.open())
        self.summary=Gtk.Label(label='Not checked',xalign=0,hexpand=True)
        container.register('interference',self)
        self.inspection_bar=Gtk.Box(spacing=8,halign=Gtk.Align.START,valign=Gtk.Align.START,margin_top=3,margin_start=15,css_classes=['playback-bar'])
        self.inspection_label=Gtk.Label()
        self.inspection_bar.append(self.inspection_label)
        restore=Gtk.Button(label='Restore preview');restore.connect('clicked',lambda _:self.restore_view());self.inspection_bar.append(restore)
        app.preview_overlay.add_overlay(self.inspection_bar);self.inspection_bar.set_visible(False)
        def inspection_state(*_):
            phase=app.canvas.inspection_phase
            self.inspection_bar.set_visible(phase is not None)
            if phase is not None:self.inspection_label.set_text(f'Inspection · phase {phase*180/pi:.6g}°')
        app.canvas.connect('inspection-state',inspection_state)
        app.win.connect('unrealize',lambda *_:self.close())

    def key(self,design):
        return (design.family, deepcopy(design.values), deepcopy(design.stages)) if design else None

    def changed(self,snapshot):
        if self.snapshot is not None and not equivalent(snapshot,self.snapshot):self.invalidate('Model changed · run a new check')

    def refreshed(self,design):
        key=self.key(design)
        if self.design_key is not None and (key!=self.design_key or self.revision != self.app.document.token):
            self.invalidate('Geometry changed · run a new check')
        if self.window:
            if self.choice_token != self.app.document.token:
                self.choices.clear()
            self.context.set_text(model_text(design))
            self.run_button.set_sensitive(design is not None and self.cancel is None)
            if not self.result:
                self.initial_plan(design)
            self.forecast_poses()

    def invalidate(self,message='Results out of date · run a new check', *, keep_choices=False):
        self.serial+=1
        if self.cancel:self.cancel.set()
        self.cancel=None;self.result=None;self.snapshot=None;self.design_key=None
        if not keep_choices:
            self.choices.clear()
        self.restore_view();self.summary.set_text(message)
        if self.window:
            self.initial_plan(self.app.design)
            self.forecast_poses()
            self.progress.set_fraction(0)
            self.coverage.set_visible(False)
            self.finding_summary.set_visible(False)
            self.finding_summary.set_text('')
            self.findings.set_visible(False)
            self.mesh_rows = []
            self.mesh_button.set_visible(False)
            self.inspection.set_visible(False)
            self.report_details.set_visible(False)
            self.status.set_text(message);self.report.get_buffer().set_text(message);self.clear_rows()
            self.cancel_button.set_sensitive(False);self.run_button.set_sensitive(self.app.design is not None)
            self.save_button.set_sensitive(False)
            self.save_json_button.set_sensitive(False)

    def close(self):
        self.invalidate('Check closed');self.alive=False
        if self.window:self.window.destroy();self.window=None

    def open(self):
        if self.window:self.window.present();return
        win=self.app.tools.panel('interference')
        self.window=win
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,margin_top=14,margin_bottom=14,
                    margin_start=14,margin_end=14,width_request=352)
        win.set_child(box)
        self.plan = Plan()
        win.set_illustration(self.plan)
        self.pair_title = caption(css_classes=['heading'])
        self.detail = caption(selectable=True)
        self.plan.append(self.pair_title)
        self.plan.append(self.detail)
        self.fit_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.plan.append(self.fit_box)
        self.fit_box.append(Gtk.Separator())
        fit_row = Gtk.Box(spacing=8)
        fit_row.append(caption('ISO 286 fit', hexpand=True, css_classes=['heading']))
        self.fit = choice_dropdown(['No class', *FIT_CLASSES])
        fit_row.append(self.fit)
        self.fit_box.append(fit_row)
        self.fit_result = caption(selectable=True)
        self.fit_box.append(self.fit_result)
        self.fit.connect('notify::selected', self.fit_changed)
        self.initial_plan(self.app.design)
        self.context = label(model_text(self.app.design))
        box.append(self.context)
        resolution = Gtk.Box(spacing=8)
        resolution.append(caption('Motion resolution', hexpand=True, css_classes=['heading']))
        self.resolution = choice_dropdown(['Quick · 30°', 'Intermediate · 10°', 'Fine · 2°', 'Manual'])
        resolution.append(self.resolution)
        box.append(resolution)
        def fields(grid, specs):
            for i, (key, title, low, high, increment, initial) in enumerate(specs):
                field = Gtk.SpinButton.new_with_range(low, high, increment)
                field.set_numeric(False)
                field.set_width_chars(5)
                field.set_max_width_chars(7)
                field.set_hexpand(True)
                field.set_tooltip_text(f'{title} · {low:g} – {high:g}')
                field.set_value(initial)
                bind_numeric_spin(field, integer=key in ('poses', 'triangles', 'bodies'), app=self.app)
                set_numeric_value(field, initial)
                name = label(title)
                name.set_mnemonic_widget(field)
                grid.attach(name, i, 0, 1, 1)
                grid.attach(field, i, 1, 1, 1)
                setattr(self, key, field)
        controls = Gtk.Grid(column_spacing=6, row_spacing=4, column_homogeneous=True)
        fields(controls, [('step', 'Max step · °', .1, 180, .5, 30),
                          ('tolerance', 'Tolerance · mm', 1e-6, 1, .001, .01),
                          ('seconds', 'Limit · s', .001, 3600, 10, 120)])
        box.append(controls)
        self.forecast = caption()
        box.append(self.forecast)
        limits = Gtk.Grid(column_spacing=6, row_spacing=4, column_homogeneous=True)
        fields(limits, [('poses', 'Poses', 1, 10000, 100, 721),
                        ('triangles', 'Triangles', 1, 1000000, 10000, 300000),
                        ('bodies', 'Bodies', 1, 128, 1, 128)])
        self.setup = details(box, 'Check limits', limits)
        self.fields = (self.step, self.tolerance, self.seconds, self.poses, self.triangles, self.bodies)
        self.updating_step = False
        if getattr(self, 'draft', None):
            values, selected = self.draft
            for field, text in zip(self.fields, values):
                field.set_text(text)
                field.update()
            self.resolution.set_selected(selected)
        self.resolution.connect('notify::selected', self.resolution_changed)
        for field in self.fields:
            field.connect('changed', self.settings_changed)
            field.connect('activate', lambda *_: self.start())
        buttons=actions(box)
        self.run_button=Gtk.Button(label='Start check');self.run_button.connect('clicked',lambda _:self.start());buttons.append(self.run_button)
        self.cancel_button=Gtk.Button(label='Cancel');self.cancel_button.connect('clicked',lambda _:self.stop());buttons.append(self.cancel_button)
        self.cancel_button.set_sensitive(self.cancel is not None);self.run_button.set_sensitive(self.cancel is None)
        run_actions=buttons
        self.status=label(self.summary.get_text());box.append(self.status)
        self.coverage=label('');self.coverage.set_visible(False);box.append(self.coverage)
        self.progress=Gtk.ProgressBar();box.append(self.progress)
        self.finding_summary=label('');self.finding_summary.set_visible(False);box.append(self.finding_summary)
        self.findings = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, visible=False)
        box.append(self.findings)
        self.inspection = label('')
        self.inspection.set_visible(False)
        self.mesh_button = Gtk.Button()
        self.mesh_label = caption()
        self.mesh_button.set_child(self.mesh_label)
        self.mesh_button.connect('clicked', self.show_mesh)
        self.findings.append(self.mesh_button)
        self.finding_filter=choice_dropdown(['All findings', 'Potential interference', 'Unresolved contacts', 'Separated', 'To review', 'Gear meshes'])
        self.finding_filter.connect('notify::selected',lambda *_:self.filter_changed())
        self.findings.append(self.finding_filter)
        self.filtered_empty=label('No findings match this filter. Full report retains all classes.')
        self.filtered_empty.set_visible(False);self.findings.append(self.filtered_empty)
        self.list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE);self.list.connect('row-selected',self.selected)
        scroll=Gtk.ScrolledWindow(vexpand=True);scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC);scroll.set_min_content_height(145);scroll.set_max_content_height(190);scroll.set_propagate_natural_height(True);scroll.set_child(self.list);self.findings.append(scroll)
        buttons=actions(self.findings)
        self.pages = buttons
        previous=Gtk.Button(label='Previous');previous.connect('clicked',lambda _:self.change_page(-1));buttons.append(previous)
        following=Gtk.Button(label='Next');following.connect('clicked',lambda _:self.change_page(1));buttons.append(following)
        self.page_label=label('');buttons.append(self.page_label)
        restore=Gtk.Button(label='Restore preview');restore.connect('clicked',lambda _:self.restore_view())
        self.restore_button = restore
        self.restore_button.set_visible(False)
        self.findings.append(self.inspection)
        self.findings.append(restore)
        self.save_button=Gtk.Button(label='TXT');self.save_button.connect('clicked',lambda _:self.save());run_actions.append(self.save_button);self.save_button.set_sensitive(self.result is not None)
        self.save_json_button=Gtk.Button(label='JSON', sensitive=False)
        self.save_json_button.connect('clicked', lambda _: self.save('json'))
        run_actions.append(self.save_json_button)
        run_actions.set_max_children_per_line(4)
        self.help = caption('Check all components, including hidden supports and housing. Distances use shared preview/STL facets in mm. Discrete sampling can miss collisions between poses.')
        box.append(self.help)
        self.explanation = caption('Maximum step: 0.1° – 180°. Smaller steps require more poses and time. Distances within the contact threshold need review.')
        box.append(self.explanation)
        self.forecast_poses()
        self.report=Gtk.TextView(editable=False,monospace=True,wrap_mode=Gtk.WrapMode.WORD_CHAR);self.report.set_cursor_visible(False)
        self.report._ratiolab_localize_report = True
        report_scroll=Gtk.ScrolledWindow();report_scroll.set_min_content_height(150);report_scroll.set_child(self.report);self.report_details = details(box,'Full interference report',report_scroll);self.report_details.set_visible(False)
        def close(*_):
            self.draft = ([numeric_snapshot_text(field) for field in self.fields], self.resolution.get_selected())
            self.invalidate('Not checked')
            self.window=None
            return False
        win.connect('close-request',close)
        if self.result:self.present_result()
        from workspace_tools import status_actions
        status_row,self.status_badge=status_actions(self.status,run_actions)
        win.pin(status_row,self.progress)
        win.present()
        self.run_button.set_sensitive(self.app.design is not None and self.cancel is None)
        self.run_button.grab_focus()

    def initial_plan(self, design):
        self.active_contact = None
        self.fit_box.set_visible(False)
        self.plan.present_design(design)
        self.pair_title.set_text(f'{len(design.parts)} bodies in assembly' if design else '')
        self.detail.set_text('Minimum triangle distance differs from tangential backlash. Positions between samples still need checking.')

    def resolution_changed(self, *_):
        if self.updating_step:
            return
        index = self.resolution.get_selected()
        if index < 3:
            self.updating_step = True
            try:
                self.step.set_text(str((30, 10, 2)[index]))
                self.step.update()
            finally:
                self.updating_step = False
        self.settings_changed(None)

    def settings_changed(self, field):
        if self.updating_step:
            return
        if field is self.step:
            self.updating_step = True
            try:
                self.resolution.set_selected(3)
            finally:
                self.updating_step = False
        if self.result or self.cancel:
            self.invalidate('Check settings changed · run a new check', keep_choices=True)
        else:
            self.forecast_poses()

    def forecast_poses(self):
        try:
            step = input_number(self.step)
        except ValueError:
            count = None
            message = 'Allowed step: 0.1° – 180°'
        else:
            plan = self.app.canvas.motion_plan
            if self.app.design and self.app.design.stages is not None and plan and plan.flex:
                plan = None
            count = required_poses(plan, step) if self.app.design else None
            message = ('1 pose required' if count == 1 else f'{count} poses required'
                       if count is not None else 'Pose count unavailable')
        try:
            threshold = f'{1000*input_number(self.tolerance):.12g} µm'
        except ValueError:
            threshold = '—'
        message += f'\nContact threshold: {threshold}'
        try:
            limit = input_number(self.poses, integer=True)
        except ValueError:
            limit = None
        if limit and count and count > limit:
            message += f'\nPartial check: limit of {limit} poses.'
        self.forecast.set_text(message)
        show = self.result is None
        self.forecast.set_visible(show)
        self.help.set_visible(show)
        self.explanation.set_visible(show)

    def clear_rows(self):
        while (child:=self.list.get_first_child()):self.list.remove(child)
        self.page_label.set_text('')

    def start(self,settings=None):
        if not self.alive or self.cancel is not None or not self.window or self.app.busy:return
        if self.thread is not None and self.thread.is_alive():
            self.summary.set_text('Previous check is stopping · try again shortly');return
        app=self.app
        # Settle debounce and normalization BEFORE capturing the actual revision.
        app.project_changed()
        if not app.refresh():
            self.invalidate('Invalid configuration · check blocked');return
        field = None
        try:
            if settings is None:
                values = []
                for field in self.fields:
                    values.append(input_number(field, integer=field in self.fields[3:]))
                settings = Settings(step_degrees=values[0], tolerance_mm=values[1], max_seconds=values[2],
                                    max_poses=values[3], max_triangles=values[4], max_parts=values[5])
            settings.validate()
        except ValueError as error:
            self.invalidate('Invalid check settings: '+str(error), keep_choices=True)
            if field is not None:
                if field in self.fields[3:]:
                    self.setup.set_expanded(True)
                field.grab_focus()
            return
        self.invalidate('Preparing check…', keep_choices=self.choice_token == app.document.token)
        self.snapshot=deepcopy(app.project_snapshot());self.design_key=self.key(app.design)
        design=deepcopy(app.design);revision=app.document.token;self.revision=revision;serial=self.serial
        if self.window:self.setup.set_expanded(False)
        event=Event();self.cancel=event
        self.run_button.set_sensitive(False);self.cancel_button.set_sensitive(True)
        self.cancel_button.grab_focus()
        last=[0.]
        def progress(message,fraction):
            # At most ~10 UI notifications/sec; don't queue one idle per pair.
            from time import monotonic
            now=monotonic()
            if now-last[0]>=.1 or fraction==1:
                last[0]=now;GLib.idle_add(self.progress_update,serial,message,fraction,
                                          priority=GLib.PRIORITY_DEFAULT)
        def worker():
            try:
                result=analyze(design,settings,event,progress);result.revision=revision;error=None
            except Exception as exc:result=None;error=f'Check failed: {type(exc).__name__}: {exc}'
            # A continuously rendering preview can starve idle-priority
            # callbacks even after the cancelled worker has already stopped.
            GLib.idle_add(self.finished,serial,result,error,priority=GLib.PRIORITY_DEFAULT)
        self.thread=Thread(target=worker,name='RatioLab interference',daemon=True);self.thread.start()

    def current(self,serial):
        # A cancelled worker may still return. Neither a reused controller nor
        # identical geometry can substitute for the captured revision and fields.
        return self.alive and serial==self.serial and self.app.document.token==self.revision and self.snapshot is not None and equivalent(self.app.project_snapshot(),self.snapshot) and self.app.design is not None

    def progress_update(self,serial,message,fraction):
        if self.current(serial):
            self.summary.set_text(message)
            if self.window:self.status.set_text(message);self.progress.set_fraction(fraction)
        return False

    def stop(self):
        if self.cancel:
            self.cancel.set();self.summary.set_text('Cancelling…')
            if self.window:self.status.set_text('Cancelling…');self.cancel_button.set_sensitive(False)

    def finished(self,serial,result,error):
        if not self.current(serial):
            if serial == self.serial and self.window:
                self.invalidate()
            return False
        self.cancel=None
        if error:
            self.invalidate(error);return False
        self.result=result
        plan = self.app.canvas.motion_plan
        if result.cancelled:
            message = 'Check cancelled\nINCOMPLETE coverage'
        elif plan is not None and not plan.supported:
            message = 'Motion check unsupported'
        else:
            message = 'Complete sampled coverage' if result.coverage_complete else 'INCOMPLETE coverage'
        if result.issues:
            message += '\n' + '\n'.join(result.issues[:3])
        elif result.coverage_complete and not result.pairs_per_pose:
            message += '\nNo component pairs to check.'
        self.summary.set_text(message)
        if self.window:
            self.run_button.set_sensitive(True);self.cancel_button.set_sensitive(False);self.save_button.set_sensitive(True)
            self.save_json_button.set_sensitive(True)
            self.status.set_text(message);self.progress.set_fraction(1 if result.coverage_complete else result.completed_poses/max(1,result.planned_poses));self.page=0
            index = 4 if any(priority(row) != 4 for row in result.rows) else 0
            if self.finding_filter.get_selected() == index:
                self.present_result()
            else:
                self.finding_filter.set_selected(index)
            reveal(self.status, self.mesh_button if self.mesh_rows else self.coverage)
        return False

    def present_result(self):
        if not self.window or not self.result:return
        result=self.result
        self.forecast_poses()
        poses = f'{result.completed_poses}/{result.planned_poses} poses'
        if not result.coverage_complete and result.completed_poses == result.planned_poses:
            poses = f'Completed poses: {result.completed_poses}'
        tolerance = result.settings['tolerance_mm']
        self.coverage.set_text(f'{poses} · step ≤ {result.settings["step_degrees"]:g}°\n'
                               f'Contact threshold: {tolerance:g} mm ({1000*tolerance:.12g} µm)'
                               f'\nPair checks: {result.completed_pairs}')
        self.coverage.set_visible(result.planned_poses > 0)
        self.findings.set_visible(bool(result.rows))
        self.report_details.set_visible(True)
        self.clear_rows()
        self.report.get_buffer().set_text(self.report_content('txt'))
        self.totals = Counter()
        for row in result.rows:
            self.totals[pair_key(row)] += row['samples']
        self.classes = Counter(map(pair_key, result.rows))
        counts = Counter(map(priority, result.rows))
        self.finding_summary.set_visible(bool(result.rows))
        statistics = f'Unresolved contacts: {counts[2]+counts[3]} · Separated: {counts[4]}'
        if counts[0]+counts[1] or result.coverage_complete:
            statistics = f'Collisions detected: {counts[0]+counts[1]} · ' + statistics
        self.finding_summary.set_text(statistics)
        self.mesh_rows = sorted(filter(meshing, result.rows), key=priority)
        self.mesh_button.set_visible(bool(self.mesh_rows))
        if self.mesh_rows:
            first = self.mesh_rows[0]
            name = ('Gear mesh · ' + pair_name(first) if len(self.mesh_rows) == 1
                    else f'Gear meshes · {len(self.mesh_rows)} outcomes')
            self.mesh_label.set_text(name + '\n' + self.row_info(first))
        rows=self.filtered_rows();start=self.page*100
        self.filtered_empty.set_visible(not rows)
        self.pages.set_visible(len(rows)>100)
        self.page_label.set_text(f'{start+1 if rows else 0}–{min(len(rows),start+100)} / {len(rows)} classes')
        for finding in rows[start:start+100]:
            row=Gtk.ListBoxRow();row.finding=finding
            text = pair_name(finding) + '\n' + self.row_info(finding)
            row.set_child(label(text))
            row.set_tooltip_text(f'{finding["part_a"]} ↔ {finding["part_b"]}\n{finding["expected"]}')
            self.list.append(row)
        # A filter previews the first row locally. Only an explicit selection
        # transfers the inspection pose to the main scene.
        if self.saved_view is not None:
            self.restore_view()
        if rows and start < len(rows):
            self.show_finding(rows[start])
        else:
            self.initial_plan(self.app.design)
            self.detail.set_text('No findings match this filter. Full report retains all classes.'
                                 if result.rows else 'No pairs checked. Check the assembly and limits.')

    def row_info(self, row):
        samples = row['samples']
        if self.classes[pair_key(row)] > 1:
            samples = f'{samples}/{self.totals[pair_key(row)]}'
        return (f'{classification(row)} · {samples} poses · '
                f'{row["distance"]:.7f} mm · {row["phase_degrees"]:.10g}°')

    def show_mesh(self, *_):
        if not self.result or not self.current(self.serial) or not self.mesh_rows:
            return
        if len(self.mesh_rows) == 1:
            self.list.unselect_all()
            self.inspect(self.mesh_rows[0])
        else:
            self.finding_filter.set_selected(5)

    def show_finding(self, row):
        design = self.app.design
        for item in self.list:
            title = item.get_child()
            if item.finding is row:
                title.add_css_class('heading')
            else:
                title.remove_css_class('heading')
        if self.mesh_rows and self.mesh_rows[0] is row:
            self.mesh_label.add_css_class('heading')
        else:
            self.mesh_label.remove_css_class('heading')
        mixed = self.classes[pair_key(row)] > 1
        self.plan.present_design(design, row, mixed=mixed)
        self.pair_title.set_text(pair_name(row))
        diameter = nominal_contact(design, row)
        lines = [self.row_info(row)]
        if not self.result.coverage_complete:
            lines.append('Partial check.')
        if meshing(row):
            lines.append('Minimum triangle distance differs from tangential backlash.')
        if priority(row) == 4:
            lines.append('Check other outcomes for this pair at other poses.' if mixed else
                         'Above the threshold at sampled poses. Positions between samples still need checking.')
        elif priority(row) == 0:
            lines.append('Intersection: a point is inside both bodies. Check the geometry.')
        elif priority(row) == 1:
            lines.append('Containment: one body is inside another, even with positive surface distance.')
        elif diameter is not None:
            movement = ('stationary (0 rpm)' if design.parts[row['index_a']].port['rpm'] == 0
                        else 'rotating together')
            lines.append(f'Bore and shaft: same nominal Ø {diameter_text(diameter)} mm, {movement}.')
            lines.append('Contact remains unresolved: 0 mm proves neither a collision nor a valid fit.')
        elif priority(row) == 3:
            lines.append('Check the fit. Contact on the same member alone does not prove a collision.')
        else:
            lines.append('Check the surfaces. An intersection remains possible.')
        self.detail.set_text('\n'.join(lines))
        self.active_contact = None
        self.fit_box.set_visible(diameter is not None)
        if diameter is not None:
            choice = self.choices.get(pair_key(row))
            self.fit.set_selected(FIT_CLASSES.index(choice)+1 if choice else 0)
            self.active_contact = row
            self.show_fit(diameter, choice)
        reveal(self.pair_title, self.fit_box if diameter is not None else self.detail)

    def show_fit(self, diameter, choice):
        fit = iso_fit(diameter, choice)
        if fit:
            bore, shaft, limits = fit_lines(fit)
            self.fit_result.set_text('\n'.join((bore + ' · ' + shaft, limits, FIT_SIGNS, FIT_NOTE)))
        else:
            self.fit_result.set_text('Optional hypothesis for this pair. Closing the tool clears it.')

    def fit_changed(self, *_):
        row = self.active_contact
        if not row or not self.result or not self.current(self.serial):
            return
        index = self.fit.get_selected()
        choice = FIT_CLASSES[index-1] if 1 <= index <= len(FIT_CLASSES) else None
        diameter = nominal_contact(self.app.design, row)
        if diameter is not None and choice:
            self.choices[pair_key(row)] = choice
            self.choice_token = self.app.document.token
        else:
            self.choices.pop(pair_key(row), None)
        self.fit_revision += 1
        self.show_fit(diameter, choice)
        reveal(self.fit_box)
        self.report.get_buffer().set_text(self.report_content('txt'))

    def filtered_rows(self):
        if not self.result:
            return []
        selected = self.finding_filter.get_selected()
        return sorted([row for row in self.result.rows if selected == 0
                or selected == 1 and row['kind'] in ('Intersection', 'Containment')
                or selected == 2 and row['kind'] == 'Boundary contact / unresolved'
                or selected == 3 and row['kind'] == 'Separated'
                or selected == 4 and priority(row) != 4
                or selected == 5 and meshing(row)], key=priority)

    def filter_changed(self):
        self.page = 0
        if self.result:
            self.present_result()

    def change_page(self,delta):
        if self.result:self.page=max(0,min(max(0,(len(self.filtered_rows())-1)//100),self.page+delta));self.present_result()

    def selected(self,_,row):
        if row is None or not self.result or not self.current(self.serial):return
        self.inspect(row.finding)

    def inspect(self, result):
        app=self.app
        if hasattr(app,'components'):app.components.restore();app.components.clear_points()
        if self.saved_view is None:
            self.saved_view=app.view_state()
        for key in ('exploded','section'):app.view_options[key].set_active(False)
        for key in ('support','housing'):app.view_options[key].set_active(True)
        app.canvas.show_inspection(result['phase_degrees']*pi/180,(result['index_a'],result['index_b']))
        self.show_finding(result)
        self.restore_button.set_visible(True)
        self.inspection.set_visible(True)
        self.inspection.set_text(f'3D inspection at {result["phase_degrees"]:.10g}° · orange / magenta')

    def restore_view(self):
        self.app.canvas.clear_inspection()
        if self.window and hasattr(self, 'inspection'):
            self.inspection.set_visible(False)
            self.restore_button.set_visible(False)
            self.list.unselect_all()
        saved=self.saved_view;self.saved_view=None
        if saved:self.app.restore_view_state(saved)

    def report_content(self, kind):
        return report_content(self.app.design, self.result, self.choices, kind)

    def save(self, kind='txt'):
        if not self.result or not self.current(self.serial):return
        text=self.report_content(kind);serial=self.serial
        fit_revision = self.fit_revision
        dialog=Gtk.FileChooserNative(title='Save interference report',transient_for=self.app.win,action=Gtk.FileChooserAction.SAVE,accept_label='Save',cancel_label='Cancel');dialog.set_current_name('interference.'+kind)
        from ui_language import localize_native_dialog
        localize_native_dialog(dialog, self.app.language.language)
        def response(widget,code):
            file=widget.get_file() if code==Gtk.ResponseType.ACCEPT else None;widget.destroy()
            if file and self.current(serial) and fit_revision == self.fit_revision:
                try:
                    from export_transaction import write_text
                    write_text(Path(file.get_path()),text);self.app.status_text('Interference report saved')
                except (OSError,TypeError,ValueError) as exc:self.app.status_text(f'Report could not be saved: {exc}')
        dialog.connect('response',response);dialog.show()
