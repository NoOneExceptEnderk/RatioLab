# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Revision-bound asynchronous backlash proposals and deliberate document Apply."""
from copy import deepcopy
from datetime import datetime
from threading import Event, Thread
from time import monotonic
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib
from backlash_solver import solve, revalidate, export_proposal, interference_blocker
from interference import Settings
from workspace_tools import actions, heading, model_text
from gui_workflow import bind_numeric_spin, numeric_snapshot_text, set_numeric_value
from mesh_checks import classification, complete, consistent_counts, pair_name, priority
from mesh_plan_ui import Plan, caption, input_number, reveal


class Controller:
    def __init__(self, app, container):
        self.app = app
        self.window = self.snapshot = self.revision = self.source_design = self.result = None
        self.thread = self.cancel = None
        self.serial = 0
        self.alive = True
        self.summary = Gtk.Label(label='Solve working transverse backlash by changing external-pair centre distance')
        self.button = Gtk.Button(label='Solve working backlash…')
        self.button.connect('clicked', lambda _: self.open())
        container.register('backlash', self)
        app.win.connect('unrealize', lambda *_: self.close())

    def supported(self):
        from tool_capabilities import backlash_supported
        return backlash_supported(self.app.design)

    def current(self, serial):
        app = self.app
        # Exact raw text as well as identity/revision: even incomplete edits invalidate.
        return (self.alive and self.window is not None and app.project_alive and
                serial == self.serial and self.snapshot is not None and
                app.document.token == self.revision and app.design is self.source_design and
                not app.pending and not app.busy and app.project_snapshot() == self.snapshot)

    def invalidate(self, message='Document changed · calculate a new proposal'):
        self.serial += 1
        if self.cancel is not None:
            self.cancel.set()
        self.cancel = None
        self.result = self.snapshot = self.revision = self.source_design = None
        self.summary.set_text(message)
        if self.window:
            self.display_pair()
            self.outcome.set_text(message)
            self.preview.set_visible(False)
            self.preview_note.set_visible(False)
            self.preview_details.set_visible(False)
            self.report_details.set_visible(False)
            self.preview.reset_motion()
            self.preview.set_design(None)
            self.report.get_buffer().set_text(message)
            self.apply_button.set_sensitive(False)
            self.save_button.set_sensitive(False)
            self.cancel_button.set_sensitive(False)
            self.run_button.set_sensitive(self.supported() and not self.app.busy)
            self.progress.set_fraction(0)

    def changed(self, snapshot):
        if self.snapshot is not None and snapshot != self.snapshot:
            self.invalidate('Parameters changed · proposal cleared, including incomplete edits')

    def refreshed(self, design):
        if self.source_design is not None and (design is not self.source_design or
                self.revision != self.app.document.token or self.app.project_snapshot() != self.snapshot):
            self.invalidate()
        if self.window:
            self.context.set_text(self.context_text())
            self.run_button.set_sensitive(self.supported() and self.cancel is None and not self.app.busy)
            if not self.result:
                self.display_pair()

    def context_text(self):
        if self.app.design and self.app.design.family == 'stage_chain':
            return model_text(self.app.design) + '\nWorking backlash adjustment requires a standalone parallel pair.'
        if not self.supported():
            return model_text(self.app.design) + '\n' + 'Select a parallel external pair. Internal, planetary and individual gears do not support this adjustment.'
        from backlash_solver import adjustment_limits
        limits = adjustment_limits(self.app.design)
        return (model_text(self.app.design) + '\n'
                + f'Nominal target range: {limits["minimum_mm"]:.9g}–{limits["maximum_mm"]:.9g} mm. Contact checks still apply.')

    def display_pair(self, proposal=None):
        source = self.app.design if self.supported() else None
        active = source is not None and proposal is not None and proposal.applicable
        self.plan.present_design(proposal.design if active else source, original=source if active else None)
        self.table.set_visible(source is not None)
        self.guidance.set_visible(source is not None and not proposal)
        self.check_summary.set_visible(False)
        self.proposed_heading.set_visible(active)
        for value in self.proposed_values:
            value.set_visible(active)
        if not source:
            return
        mesh = source.analysis['meshes'][0]
        current = (mesh['working_pair_backlash_mm'], mesh['center_distance_mm'], mesh['profile_contact_total'])
        for widget, value, digits in zip(self.current_values, current, (6, 6, 5)):
            widget.set_text(f'{value:.{digits}f}')
        self.before.set_visible(active)
        if active:
            values = (proposal.working_backlash_mm, proposal.center_distance_mm, proposal.usable_contact_total)
            for widget, value, digits in zip(self.proposed_values, values, (6, 6, 5)):
                widget.set_text(f'{value:.{digits}f}')
            self.comparison.set_text(f'Centre distance change: {values[1]-current[1]:+.6f} mm\n'
                                     f'Usable contact ratio change: {values[2]-current[2]:+.5f}')
        else:
            self.comparison.set_text('Geometric backlash is measured along the tangent to the working pitch circles. Mounting and thermal variations are excluded.')
        coverage = proposal.interference if proposal else None
        if not coverage:
            return
        if complete(coverage):
            step = coverage['settings']['step_degrees']
            lines = [f'{coverage["completed_poses"]}/{coverage["planned_poses"]} poses at {step:g}°']
            if active:
                lines.append('No collisions detected at the sampled poses.')
        else:
            lines = [f'Incomplete check · completed poses: {coverage["completed_poses"]}']
        lines.append('Positions between samples still need checking.')
        review = sorted((r for r in coverage['rows'] if priority(r) != 4), key=priority)
        if review:
            members = all(priority(row) == 3 for row in review)
            lines.append('Unresolved contacts on the same member' if members else 'Findings to review')
            lines.extend(pair_name(row) + ('' if members else ' · ' + classification(row)) for row in review)
        self.check_summary.set_text('\n'.join(lines))
        self.check_summary.set_visible(True)

    def target_changed(self, *_):
        # Two distinct typed decimals may have the same binary64 value.
        self.invalidate('Target changed · calculate a new proposal')

    def close(self):
        self.invalidate('Backlash tool closed')
        self.alive = False
        if self.window:
            self.window.destroy()
            self.window = None

    def window_closed(self, *_):
        self.draft = dict(key=(self.app.document.token[0], self.app.family, self.app.field_values.get('variant')),
                          target=numeric_snapshot_text(self.target),
                          fields=[numeric_snapshot_text(widget) for widget in (self.step, self.seconds, self.poses)],
                          advanced=self.advanced.get_expanded())
        self.invalidate('Backlash window closed')
        self.window = None
        return False

    def open(self):
        if self.window:
            self.window.present()
            return
        from preview3d import Preview3D
        self.window = self.app.tools.panel('backlash')
        self.window.connect('close-request', self.window_closed)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=14, margin_end=14, margin_top=14, margin_bottom=14, width_request=352)
        self.window.set_child(box)
        self.plan = Plan(backlash=True)
        self.window.set_illustration(self.plan)
        self.before = caption('╌╌  Current profile in detail')
        self.comparison = caption(selectable=True)
        self.plan.append(self.before)
        self.plan.append(self.comparison)
        heading(box, 'Adjust centre distance with unchanged teeth')
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        prompt = caption('Desired working transverse tangential backlash [mm]')
        row.append(prompt)
        self.target = Gtk.Entry(hexpand=True, input_purpose=Gtk.InputPurpose.NUMBER,
                                placeholder_text='Enter the desired backlash')
        prompt.set_mnemonic_widget(self.target)
        self.target.connect('notify::text', self.target_changed)
        self.target.connect('activate', lambda *_: self.start() if not self.apply_button.get_sensitive() else None)
        row.append(self.target)
        box.append(row)
        self.context = caption(self.context_text(), css_classes=['muted'])
        box.append(self.context)
        self.table = Gtk.Grid(row_spacing=9, column_spacing=8, margin_top=6, margin_bottom=6)
        self.table.attach(caption('Parameter', hexpand=True), 0, 0, 1, 1)
        self.table.attach(Gtk.Label(label='Current', xalign=1), 1, 0, 1, 1)
        self.proposed_heading = Gtk.Label(label='Proposed', xalign=1)
        self.table.attach(self.proposed_heading, 2, 0, 1, 1)
        self.current_values, self.proposed_values = [], []
        for i, name in enumerate(('Backlash · mm', 'Centre distance · mm', 'Usable contact ratio'), 1):
            self.table.attach(caption(name), 0, i, 1, 1)
            current = Gtk.Label(xalign=1, selectable=True)
            proposed = Gtk.Label(xalign=1, selectable=True, css_classes=['heading'])
            self.current_values.append(current)
            self.proposed_values.append(proposed)
            self.table.attach(current, 1, i, 1, 1)
            self.table.attach(proposed, 2, i, 1, 1)
        box.append(self.table)
        self.guidance = caption('Fixed centre distance? Adjust Tangential backlash under Advanced tooth geometry to change tooth thickness on the reference profile. Then check working backlash again.')
        box.append(self.guidance)
        self.outcome = caption(selectable=True)
        box.append(self.outcome)
        self.check_summary = caption(selectable=True)
        box.append(self.check_summary)
        advanced = Gtk.Expander(label='Discrete interference settings')
        self.advanced = advanced
        settings = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        advanced.set_child(settings)
        controls = Gtk.Grid(column_spacing=8, row_spacing=6)
        self.step = Gtk.SpinButton.new_with_range(.1, 180, 5)
        self.step.set_value(30)
        self.seconds = Gtk.SpinButton.new_with_range(.001, 3600, 5)
        self.seconds.set_value(120)
        self.poses = Gtk.SpinButton.new_with_range(1, 10000, 100)
        self.poses.set_value(721)
        for field in (self.step, self.seconds, self.poses):
            field.set_numeric(False)
            bind_numeric_spin(field, integer=field is self.poses, app=self.app)
            set_numeric_value(field, field.get_value())
        for index, (title, field) in enumerate([('Step ≤ [deg]', self.step), ('Time limit [s]', self.seconds), ('Pose limit', self.poses)]):
            controls.attach(Gtk.Label(label=title, xalign=0), 0, index, 1, 1)
            controls.attach(field, 1, index, 1, 1)
            field.connect('changed', lambda *_: self.invalidate('Check settings changed · calculate a new proposal'))
        settings.append(controls)
        settings.append(Gtk.Label(label='Boundary tolerance 0.01 mm; limits 128 parts / 300,000 triangles. Stop is cooperative. Same-member boundary contacts remain unresolved; intersections always block Apply. Sparse samples do not prove continuous clearance.', wrap=True, xalign=0))
        box.append(advanced)
        self.preview = Preview3D()
        self.preview.set_size_request(-1, 210)
        self.preview.set_vexpand(True)
        self.preview_details = Gtk.Expander(label='3D preview')
        self.preview_details.set_child(self.preview)
        box.append(self.preview_details)
        self.preview_note = Gtk.Label(label='Proposed geometry only · independent static view; your project view and motion are preserved.', wrap=True, xalign=0)
        box.append(self.preview_note)
        self.report = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.report._ratiolab_localize_report = True
        scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True, min_content_height=170)
        scroll.set_child(self.report)
        self.report_details = Gtk.Expander(label='Full report')
        self.report_details.set_child(scroll)
        box.append(self.report_details)
        self.progress = Gtk.ProgressBar()
        box.append(self.progress)
        buttons = actions(box)
        buttons.set_max_children_per_line(2)
        self.run_button = Gtk.Button(label='Calculate and compare')
        self.run_button.connect('clicked', lambda _: self.start())
        self.cancel_button = Gtk.Button(label='Cancel / clear')
        self.cancel_button.connect('clicked', lambda _: self.stop())
        self.apply_button = Gtk.Button(label='Apply to model', css_classes=['primary'])
        self.apply_button.connect('clicked', lambda _: self.apply())
        self.save_button = Gtk.Button(label='Export TXT + JSON')
        self.save_button.connect('clicked', lambda _: self.export())
        for button in (self.run_button, self.cancel_button, self.apply_button, self.save_button):
            buttons.append(button)
        self.window.pin(buttons, self.progress)
        self.invalidate('Review the target and sampling settings, then calculate and compare.')
        self.window.present()
        draft = getattr(self, 'draft', None)
        if draft and draft['key'] == (self.app.document.token[0], self.app.family, self.app.field_values.get('variant')):
            self.advanced.set_expanded(draft['advanced'])
            self.target.set_text(draft['target'])
            from precise_numbers import from_text
            for widget, value in zip((self.step, self.seconds, self.poses), draft['fields']):
                try:
                    parsed = from_text(value)
                except ValueError:
                    widget.set_text(value)
                else:
                    set_numeric_value(widget, parsed)
        self.target.grab_focus()

    def stop(self):
        self.invalidate('Cancelled · preview cleared; a running geometry operation stops at its next cooperative boundary')

    def start(self, settings=None):
        if not self.alive or not self.window or self.app.busy:
            return False
        if self.thread is not None and self.thread.is_alive():
            self.report.get_buffer().set_text('Previous operation is still stopping · try again shortly')
            return False
        app = self.app
        # Finish raw edits and all generator normalization before taking the snapshot.
        app.project_changed()
        if not app.refresh() or not self.supported():
            self.invalidate('Valid parallel external spur / helical / double-helical pair required')
            return False
        try:
            target = input_number(self.target)
            if settings is None:
                settings = Settings(step_degrees=input_number(self.step), max_seconds=input_number(self.seconds),
                                    max_poses=input_number(self.poses, integer=True))
            settings.validate()
        except ValueError as error:
            self.invalidate('Invalid request: '+str(error))
            return False
        if abs(target - app.design.analysis['meshes'][0]['working_pair_backlash_mm']) < 1e-10:
            self.invalidate('The centre distance already meets this target.')
            return False
        self.invalidate('Generating and checking proposal…')
        self.snapshot = deepcopy(app.project_snapshot())
        self.revision = app.document.token
        self.source_design = app.design
        serial, revision, design = self.serial, self.revision, deepcopy(app.design)
        event = Event()
        self.cancel = event
        self.run_button.set_sensitive(False)
        self.cancel_button.set_sensitive(True)
        self.cancel_button.grab_focus()
        last = [0.]
        def progress(message, fraction):
            now = monotonic()
            if now-last[0] >= .15 or fraction == 1:
                last[0] = now
                GLib.idle_add(self.progress_update, serial, message, fraction,
                              priority=GLib.PRIORITY_DEFAULT)
        def worker():
            try:
                result = solve(design, target, settings, event, progress)
                result.revision = revision
                if result.interference is not None:
                    result.interference['revision'] = revision
                error = None
            except Exception as exc:
                result, error = None, f'Proposal failed: {type(exc).__name__}: {exc}'
            # Continuous rendering can starve default-idle callbacks.
            GLib.idle_add(self.finished, serial, result, error, priority=GLib.PRIORITY_DEFAULT)
        self.thread = Thread(target=worker, name='RatioLab backlash inverse', daemon=True)
        self.thread.start()
        return True

    def progress_update(self, serial, message, fraction):
        if self.current(serial):
            self.summary.set_text(message)
            self.outcome.set_text(message)
            self.progress.set_fraction(fraction)
        return False

    def finished(self, serial, result, error):
        if not self.current(serial):
            if serial == self.serial and self.window and self.alive:
                self.invalidate('Document changed while checking · calculate a new proposal')
            return False
        self.cancel = None
        self.cancel_button.set_sensitive(True)
        self.run_button.set_sensitive(True)
        if error:
            self.invalidate(error)
            reveal(self.outcome)
            return False
        if result.applicable and not self.checked(result):
            self.invalidate('Incomplete or unsupported discrete interference coverage; no applicable proposal.')
            return False
        self.result = result
        self.display_pair(result)
        outcome = result.reason
        if 'contact ratio is below 1' in outcome:
            outcome = 'Proposal rejected. Total contact ratio would fall below 1. Choose less backlash.'
        elif result.applicable:
            outcome = 'Proposal ready for review. Apply to change the model.'
        if result.interference and not result.interference['coverage_complete'] and result.status != 'cancelled':
            issues = result.interference.get('issues', ())
            outcome = 'INCOMPLETE coverage\n' + (issues[0] if issues else outcome)
        self.outcome.set_text(outcome)
        self.summary.set_text(outcome)
        self.report_details.set_visible(True)
        self.preview_details.set_visible(result.applicable)
        self.preview.set_visible(result.applicable)
        self.preview_note.set_visible(result.applicable)
        self.report.get_buffer().set_text(result.text())
        self.progress.set_fraction(1 if result.interference and result.interference['coverage_complete'] else 0)
        if result.applicable:
            self.preview.set_design(result.design)
            self.preview.view('iso')
        changed = result.values.get('center_extra') != result.source_values.get('center_extra')
        self.apply_button.set_sensitive(result.applicable and changed)
        self.save_button.set_sensitive(True)
        reveal(self.table if result.applicable else self.outcome,
               self.check_summary if result.interference else self.outcome)
        reveal(self.comparison)
        return False

    @staticmethod
    def checked(result):
        data = result.interference
        return consistent_counts(data) and interference_blocker(data) is None

    def apply(self):
        app = self.app
        result = self.result
        if (result is None or not self.current(self.serial) or not result.applicable or result.application != 'proposed' or
                result.values == result.source_values or not self.checked(result)):
            return False
        try:
            checked = revalidate(result)
        except Exception as error:
            self.invalidate('Proposal cannot be applied: '+str(error))
            return False
        previous = deepcopy(app.project_snapshot())
        updated = deepcopy(previous)
        updated['values'][app.family].update(deepcopy(checked.values))
        updated['raw'].setdefault(app.family, {}).pop('center_extra', None)
        app.document.barrier()
        try:
            # Standard document restore invalidates every controller before widget mutation.
            app.restore_project_snapshot(updated)
            if app.design is None or app.design.values != checked.values:
                raise ValueError('Rebuilt model differs from the validated proposal.')
        except Exception as error:
            app.restore_project_snapshot(previous)
            message = 'Proposal not applied: '+str(error)
            self.summary.set_text(message)
            self.outcome.set_text(message)
            return False
        app.document.record(app.project_snapshot())
        app.components.refreshed(app.design)
        app.gear_measurement.refreshed(app.design)
        app.document.barrier()
        app.undo_reset.set_visible(False)
        app.update_document()
        # Keep the audit query available against the new applied revision. Another edit
        # invalidates it; it cannot be applied twice. Other-family drafts/path/clean persist.
        result.application = 'applied'
        result.applied_revision = app.document.token
        self.result = result
        self.snapshot = deepcopy(app.project_snapshot())
        self.revision = app.document.token
        self.source_design = app.design
        self.report.get_buffer().set_text(result.text())
        message = 'Centre distance applied · one Undo restores previous parameters'
        self.summary.set_text(message)
        self.outcome.set_text(message)
        self.report_details.set_visible(True)
        self.apply_button.set_sensitive(False)
        self.save_button.set_sensitive(True)
        self.context.set_text(self.context_text())
        self.display_pair()
        return True

    def export(self):
        if self.result is None or not self.current(self.serial):
            self.invalidate('Document changed · calculate again before export')
            return False
        target = self.app.output_dir/f'backlash-proposal-{datetime.now():%Y%m%d-%H%M%S-%f}'
        try:
            export_proposal(self.result, target)
        except (OSError, ValueError) as error:
            self.app.status_text('Backlash export failed: '+str(error))
            return False
        self.app.status_text('Backlash proposal · TXT + JSON · '+str(target))
        return True
