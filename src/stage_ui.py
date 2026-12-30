# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Ordered transmission editor. Only validated drafts cross the topology boundary."""
from copy import deepcopy
from decimal import Decimal, localcontext, ROUND_CEILING, ROUND_HALF_UP
from math import atan2, cos, degrees, radians, sin, hypot, tau
from gi.repository import Gtk, Gdk, Pango

from collision_geometry import add, sub, mul, dot, cross
from component_geometry import project, ray
from component_sheets import remap_chain
from geometry import generate
from gui_workflow import CATALOG
from language_ui import accessible_label
from mixed_ui import WheelHandle
from precise_numbers import attach, restore, SOURCE_KEY
from ratio_display import ratio_parts
from stage_navigation import StageNavigation
import stage_chain as chain
import stage_placement

INCREMENT_ERROR = 'Enter an increment greater than 0° and at most 360°.'


def projection(rows):
    """The compatibility fields in history always refer to the first row."""
    first = rows[0]
    return dict(family=first['family'], values={first['family']: first['parameters']},
                raw={}, automatic={}, stages=rows)


def merge_drafts(target, drafts, family):
    """Keep inactive ordinary editors separate from repeated stage families."""
    if drafts:
        for key in ('values', 'raw', 'automatic'):
            target.setdefault(key, {}).update({k: deepcopy(v) for k, v in drafts[key].items() if k != family})


def button(text, callback, *classes):
    widget = Gtk.Button(label=text, css_classes=list(classes))
    widget.connect('clicked', lambda *_: callback())
    return widget


class Controller:
    def __init__(self, app):
        self.app = app
        self.rows = self.arranger = self.baseline = None
        self.sheet_source = None
        self.ordinary_drafts = None
        self.active = 0
        self.overview = False
        self.placing = False
        self.permuting = False
        self.handle = PlacementHandle(app, lambda angle: self.set_angle(str(self.handle.graphical_angle(angle))))
        self.manager = None
        self.manager_view = None
        app.win.connect('unrealize', lambda *_: self.release_manager())
        self.toggle = Gtk.Button(visible=False, css_classes=['chain-toggle'])
        glyph = Gtk.DrawingArea(content_width=20, content_height=20,
                                halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        glyph.set_draw_func(self.draw_icon)
        self.toggle.set_child(glyph)
        accessible_label(app, self.toggle, 'Manage stages')
        self.toggle.set_tooltip_text('Manage stages')
        self.navigation = StageNavigation(self, self.toggle)
        self.neighbours = {}
        for side, label in [('previous', 'Previous stage'), ('next', 'Next stage')]:
            check = Gtk.CheckButton(label=label, active=True)
            check.connect('toggled', self.visibility_changed)
            self.neighbours[side] = check
        self.angle = Gtk.Entry(width_chars=10, max_width_chars=24, hexpand=True,
                               tooltip_text='Stage angle around the input shaft · press Enter to apply')
        self.angle.connect('activate', lambda *_: self.set_angle(self.angle.get_text()))
        self.hint = Gtk.Label(wrap=True, xalign=0, width_chars=1, css_classes=['error'])
        self.hint.connect('notify::label', lambda label, _: label.set_visible(bool(label.get_text())))
        app.canvas.connect('component-click', self.pick)
        self.watch_neighbours(app.canvas)

    def present(self, *_):
        a = self.app
        if not self.multiple or a.busy:
            return
        self.ready()
        a.parameter_help.close()
        if self.manager is None:
            self.build_manager()
        # A project may open the manager before the main window's first allocation.
        self.manager.set_default_size(min(1100, a.win.get_width() or 1100), min(740, a.win.get_height() or 740))
        self.increment.set_text(str(a.workspace_preferences['stage_increment']))
        self.increment.remove_css_class('field-error')
        self.sync_manager()
        self.manager.present()
        a.language.refresh()

    def release_manager(self) -> None:
        """Retire the auxiliary viewer, even if its window is hidden."""
        self.handle.cancel()
        if self.manager is None:
            return
        manager, view = self.manager, self.workbench
        view.finish_slide(bool(view.finish_source))
        if manager.get_visible():
            manager.hide()
        view.dispose()
        self.snap.disconnect(self.snap_handler)
        self.increment.disconnect(self.increment_handler)
        for control in (self.angle, self.hint, *self.neighbours.values()):
            if parent := control.get_parent():
                parent.remove(control)
        manager.destroy()
        self.manager = self.workbench = None
        self.cards = self.number_buttons = self.total_values = []
        self.snap = self.increment = self.apply_angle = self.detail = self.assembly = None
        self.add = self.replace = self.arrange_button = self.remove = None

    def build_manager(self):
        from stage_view_ui import StageView
        from workspace_ui import save_ui_preference
        a = self.app
        self.manager = Gtk.Window(application=a, transient_for=a.win, modal=True, hide_on_close=True,
                                  destroy_with_parent=True, title='Manage stages',
                                  css_classes=['reducers', 'settings-panel', 'stage-manager'])
        header = Gtk.Box(spacing=12, css_classes=['settings-heading'])
        header.append(Gtk.Label(label='Manage stages', xalign=0, css_classes=['step-title']))
        header.append(Gtk.Label(label='3D assembly', xalign=0, hexpand=True, css_classes=['stage-accent']))
        close = button('×', self.manager.close, 'flat')
        close.set_tooltip_text('Close dialog')
        accessible_label(a, close, 'Close dialog')
        header.append(close)
        self.manager.set_titlebar(Gtk.WindowHandle(child=header))
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.manager.set_child(root)
        self.workbench = view = StageView(self)
        root.append(view.body)
        page = view.controls
        totals = Gtk.Box(spacing=24, hexpand=True)
        self.total_values = []
        for title in ('Total ratio', 'Input speed', 'Output speed'):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.append(Gtk.Label(label=title, xalign=0, css_classes=['muted']))
            value = Gtk.Label(xalign=0, css_classes=['step-title'])
            box.append(value)
            self.total_values.append(value)
            totals.append(box)
        strip = Gtk.Box(spacing=8, homogeneous=True)
        self.number_buttons, self.cards = [], []
        for i in range(chain.MAX_STAGES):
            card = button('', lambda i=i: self.select(i, overview=self.overview), 'stage-card')
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            frame = Gtk.Overlay(height_request=44)
            picture = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN)
            frame.add_overlay(picture)
            frame.add_overlay(Gtk.Label(label=f'{i+1:02}', halign=Gtk.Align.START,
                                        valign=Gtk.Align.START, css_classes=['field-label']))
            accessible_label(a, card, f'Stage {i+1}')
            body.append(frame)
            name = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, width_chars=1)
            ratio = Gtk.Label(css_classes=['field-label'])
            body.append(name)
            body.append(ratio)
            card.set_child(body)
            self.number_buttons.append(card)
            self.cards.append((picture, name, ratio))
            strip.append(card)
        actions = Gtk.Box(spacing=8)
        actions.append(Gtk.Label(label='Ordered transmission', hexpand=True, xalign=0, css_classes=['step-title']))
        self.add = button('Add stage', lambda: self.catalog('add'))
        self.replace = button('Replace stage', lambda: self.catalog('replace'))
        self.arrange_button = button('Arrange stages', lambda: Arranger(self))
        self.remove = button('Remove stage', self.remove_active)
        for action in (self.arrange_button, self.add):
            action.get_child().set_wrap(True)
            actions.append(action)
        view.rail.append(actions)
        view.rail.append(strip)
        placement = Gtk.Box(spacing=6)
        placement.append(Gtk.Label(label='Angle (°)', mnemonic_widget=self.angle))
        placement.append(self.angle)
        self.apply_angle = button('Apply angle', lambda: self.set_angle(self.angle.get_text()))
        placement.append(self.apply_angle)
        page.append(placement)
        page.append(view.slider)
        controls = Gtk.Box(spacing=8)
        self.snap = Gtk.CheckButton(label='Snap rotation', active=a.workspace_preferences['stage_snap'])
        def change_snap(widget):
            save_ui_preference(a, stage_snap=widget.get_active())
            view.sync_snap()
        self.snap_handler = self.snap.connect('toggled', change_snap)
        controls.append(self.snap)
        self.increment = Gtk.Entry(width_chars=5, max_width_chars=9, hexpand=True)
        self.increment_handler = self.increment.connect('activate', lambda *_: self.set_increment())
        page.append(controls)
        controls = Gtk.Box(spacing=8)
        controls.append(Gtk.Label(label='Increment (°)', mnemonic_widget=self.increment))
        controls.append(self.increment)
        controls.append(button('Apply', self.set_increment))
        page.append(controls)
        presets = Gtk.Box(spacing=4, homogeneous=True, css_classes=['stage-presets'])
        for step in (1, 5, 10, 15, 30, 45, 90):
            preset = button(f'{step}°', lambda step=step: self.set_increment(step))
            view.presets[step] = preset
            presets.append(preset)
        page.append(presets)
        page.append(Gtk.Label(label='Hold Shift to rotate freely. Press Esc to cancel a drag.',
                              wrap=True, xalign=0, css_classes=['muted']))
        page.append(Gtk.Separator())
        page.append(view.shafts)
        page.append(view.spans)
        edit = Gtk.Box(spacing=8, homogeneous=True, valign=Gtk.Align.END, vexpand=True)
        for action in (self.replace, self.remove):
            action.get_child().set_wrap(True)
            edit.append(action)
        page.append(edit)
        self.hint.set_visible(False)
        page.append(self.hint)
        root.append(Gtk.Separator())
        footer = Gtk.Box(spacing=12, css_classes=['settings-footer'])
        footer.append(totals)
        self.detail = button('Edit selected stage', lambda: self.enter(False), 'primary')
        self.assembly = button('Assembly view', lambda: self.enter(True))
        footer.append(self.assembly)
        footer.append(self.detail)
        root.append(footer)

    def set_increment(self, step=None):
        from workspace_ui import save_ui_preference
        from precise_numbers import canonical
        try:
            exact = Decimal(canonical(self.increment.get_text() if step is None else step))
            if not 0 < exact <= 360 or not float(exact):
                raise ValueError()
        except (ValueError, ArithmeticError):
            self.increment.add_css_class('field-error')
            self.hint.set_text(INCREMENT_ERROR)
            return
        self.increment.remove_css_class('field-error')
        self.hint.set_text(self.angle_error)
        value = int(exact) if exact == int(exact) else float(exact)
        self.increment.set_text(str(value))
        save_ui_preference(self.app, stage_increment=value)
        if step is not None:
            self.snap.set_active(True)
        self.workbench.sync_snap()

    def enter(self, overview):
        if self.ready():
            self.select(self.active, overview=overview)
            self.manager.close()

    def catalog(self, action):
        from model_catalog_ui import show
        show(self.app, action)

    def remove_active(self):
        try:
            self.apply('remove', min(self.active, len(self.rows)-2), index=self.active)
        except ValueError as error:
            self.hint.set_text(str(error))

    def parent_window(self):
        return self.manager if self.manager and self.manager.get_visible() else self.app.win

    def sync_manager(self):
        from model_catalog_ui import catalog_image
        a = self.app
        valid = bool(a.design and a.design.stages and a.canvas.motion_valid and not a.motion_input_invalid)
        analysis = a.design.analysis if valid else None
        self.angle_error = '' if valid else 'Correct the current model before editing stages.'
        self.hint.set_text(self.angle_error or (INCREMENT_ERROR if self.increment.has_css_class('field-error') else ''))
        self.angle.set_text(str(self.rows[self.active]['angle']))
        self.angle.remove_css_class('field-error')
        self.add.set_sensitive(valid and len(self.rows) < chain.MAX_STAGES)
        for w in (self.arrange_button, self.replace, self.angle, self.apply_angle, self.detail, self.assembly):
            w.set_sensitive(valid)
        self.neighbours['previous'].set_sensitive(valid and self.active > 0)
        self.neighbours['next'].set_sensitive(valid and self.active < len(self.rows)-1)
        totals = (''.join(ratio_parts(analysis['signed_ratio'])), f"{analysis['input']['rpm']:+.6g} rpm",
                  f"{analysis['output']['rpm']:+.6g} rpm") if valid else ('—',)*3
        for label, text in zip(self.total_values, totals):
            label.set_text(text)
        for j, card in enumerate(self.number_buttons):
            card.set_visible(j < len(self.rows))
            if j >= len(self.rows):
                continue
            family = self.rows[j]['family']
            picture, name, ratio = self.cards[j]
            picture.set_paintable(catalog_image(a, family))
            name.set_text(CATALOG[family][0])
            card.set_tooltip_text(CATALOG[family][0])
            ratio.set_text(''.join(ratio_parts(analysis['kinematics']['stage_results'][j]['signed_ratio'])) if valid else '—')
            card.set_sensitive(valid)
            if self.active == j:
                card.add_css_class('selected')
            else:
                card.remove_css_class('selected')
        self.workbench.sync(valid)

    @staticmethod
    def draw_icon(area, cr, w, h):
        color = area.get_style_context().get_color()
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.set_line_width(1.7)
        cr.move_to(5, 14); cr.line_to(10, 5); cr.line_to(16, 13); cr.stroke()
        for x, y in ((5, 14), (10, 5), (16, 13)):
            cr.arc(x, y, 3, 0, 6.29); cr.fill()

    @property
    def multiple(self):
        return bool(self.rows and len(self.rows) > 1)

    def current(self):
        if self.rows:
            return self.rows
        a = self.app
        return [dict(family=a.family, parameters=deepcopy(a.read_values()), angle=0)]

    def candidate(self, fields):
        # Only transfer edits. An ordinary form materializes defaults, linked
        # values and hidden controls which were not necessarily in the file.
        rows = deepcopy(self.rows)
        if self.baseline is None:
            return rows
        params = rows[self.active]['parameters']
        for key, value in restore(fields).items():
            if key == SOURCE_KEY:
                continue
            if (value != self.baseline.get(key) or fields.get(SOURCE_KEY, {}).get(key)
                    != self.baseline.get(SOURCE_KEY, {}).get(key)):
                target = rows[0]['parameters'] if key in chain.OPERATING_INPUTS else params
                attach(target, key, value)
        return rows

    def snapshot(self):
        a = self.app
        rows = self.candidate(a.values[a.family])
        out = projection(rows)
        if self.ordinary_drafts:
            out['ordinary_drafts'] = deepcopy(self.ordinary_drafts)
        # Incomplete text belongs to this editor alone. Never key it by family:
        # there may be four instances of that same family.
        try:
            a.read_values()
            if a.motion_rate_editing or a.motion_input_invalid:
                raise ValueError()
        except ValueError:
            out['pending_stage'] = self.active
            out['raw'] = deepcopy(a.raw_edits)
            out['automatic'] = deepcopy(a.automatic_edits)
        if a.design is None:
            # A syntactically complete but impossible geometry also needs its
            # editor on recovery (notably after deleting the last stage).
            out['pending_stage'] = self.active
        if a.motion_input_invalid:
            out['rpm_rejected'] = True
        # History is recorded before the worker validates the edit. The
        # displayed draft need not be the model that owns the sheet keys.
        if (getattr(a, 'component_sheets', None) and self.sheet_source
                and (rows != self.sheet_source or 'pending_stage' in out)):
            out['sheet_source'] = deepcopy(self.sheet_source)
        return out

    def restore(self, snapshot, *, stage=None):
        a = self.app
        self.navigation.picker.popdown()
        rows = snapshot.get('stages')
        self.sheet_source = deepcopy(snapshot.get('sheet_source'))
        self.ordinary_drafts = deepcopy(snapshot.get('ordinary_drafts'))
        self.baseline = None
        if rows:
            index = snapshot.get('pending_stage', min(self.active, len(rows)-1) if stage is None else stage)
            if stage is None and self.rows and len(rows) == len(self.rows) and 'pending_stage' not in snapshot:
                changed = [i for i, row in enumerate(rows) if row != self.rows[i]]
                if len(changed) == 1:
                    # The input belongs to the transmission, not the editor
                    # of the first row in which it happens to be serialized.
                    old = deepcopy(self.rows[0])
                    new = deepcopy(rows[0])
                    for row in (old, new):
                        for key in chain.OPERATING_INPUTS:
                            attach(row['parameters'], key, 0)
                    if changed[0] or old != new:
                        index = changed[0]
            self.bind(rows, index, snapshot.get('raw'), snapshot.get('automatic'))
            # Invalid recovery drafts may never reach accepted().
            self.navigation.sync()
        else:
            self.rows = None
            self.active = 0
            self.overview = False
            self.display()
        if self.multiple and not hasattr(self, 'support_before'):
            self.support_before = a.view_options['support'].get_active()
            a.view_options['support'].set_active(True)
        elif not self.multiple and hasattr(self, 'support_before'):
            a.view_options['support'].set_active(self.support_before)
            del self.support_before
        a.sync_search_available()

    def bind(self, rows, active, raw=None, automatic=None):
        a = self.app
        self.rows, self.active = deepcopy(rows), active
        self.overview = self.overview and self.multiple
        row = rows[active]
        a.family = row['family']
        fields = restore(deepcopy(row['parameters']))
        for key, value in chain.operating_inputs(rows[0]).items():
            attach(fields, key, value)
        a.values = {a.family: fields}
        a.raw_edits, a.automatic_edits = deepcopy(raw or {}), deepcopy(automatic or {})
        self.baseline = None

    def leave_single(self):
        a = self.app
        ordinary = dict(values=a.values, raw=a.raw_edits, automatic=a.automatic_edits)
        merge_drafts(ordinary, self.ordinary_drafts, a.family)
        for family, values in a.values.items():
            a.values[family] = restore(values)
        self.restore({})

    def editor_ready(self):
        if self.rows and self.baseline is None:
            self.baseline = deepcopy(self.app.collect_fields())

    def ready(self):
        a = self.app
        if a.busy:
            return False
        if a.pending:
            a.refresh()
        return bool(a.design and a.canvas.motion_valid and not a.motion_input_invalid
                    and not a.motion_rate_editing)

    def select(self, index, *, overview=False):
        if not self.multiple or not self.ready():
            return
        a = self.app
        fit = not (overview and self.overview)
        self.overview = overview
        a.document.barrier()
        a.tooth_tips.close()
        if a.components.selected:
            a.components.restore()
            a.components.select(())
        if index != self.active:
            a.components.invalidate()
            self.bind(self.rows, index)
            a.building = True
            a.selector.set_selected(list(a.families).index(a.family))
            a.make_fields()
        self.display(fit=fit)
        a.components.display_changed()

    def watch_neighbours(self, canvas):
        motion = Gtk.EventControllerMotion()
        def moved(controller, x, y):
            if canvas.drag_kind or canvas.pan_mode:
                return
            state = controller.get_current_event_state()
            allowed = (not canvas.section and not canvas.tooth_detail and not canvas.stage_preview
                       and canvas.inspection_phase is None and not self.app.busy
                       and not state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)
                       and (canvas is not self.app.canvas or self.app.pick_mode.get_selected() != 2))
            pointer = allowed and canvas.over_neighbour(x, y)
            if pointer or (canvas.get_cursor() and canvas.get_cursor().get_name() == 'pointer'):
                canvas.set_cursor_from_name('pointer' if pointer else 'default')
        motion.connect('motion', moved)
        canvas.add_controller(motion)

    def pick(self, canvas, x, y, multiple):
        if (multiple or not self.multiple or canvas.stage_preview or canvas.section or canvas.tooth_detail
                or canvas.inspection_phase is not None or canvas.pan_mode or canvas.isolated_indices is not None):
            return
        manager = canvas is not self.app.canvas
        mode = 0 if manager else self.app.pick_mode.get_selected()
        if mode == 2 or (self.overview and mode) or not (self.overview or canvas.stage_context):
            return
        if not self.ready() or canvas.design is not self.app.design:
            return
        index = canvas.pick_component(x, y, neighbours=not self.overview)
        if index is None or not self.overview and index not in canvas.stage_context:
            return
        canvas.stop_emission_by_name('component-click')
        target = canvas.design.analysis['stage_chain']['part_to_stage'][index]
        if not manager or target != self.active:
            self.select(target, overview=manager and self.overview)

    def arrange(self, order, new, source):
        if not self.ready():
            raise ValueError('Correct the current model before editing stages.')
        rows = self.current()
        identities = list(range(len(rows)))
        mapping = identities.copy()
        for index, ident in enumerate(order):
            if ident not in identities:
                edit = chain.edit(rows, 'insert', stage=new, index=index)
                identities.insert(index, ident)
            elif identities[index] != ident:
                old = identities.index(ident)
                edit = chain.edit(rows, 'move', source=old, target=index)
                identities.insert(index, identities.pop(old))
            else:
                continue
            mapping = [edit['old_to_new'][i] for i in mapping]
            rows = edit['stages']
        if new or mapping != list(range(len(rows))):
            self.accept_change('arrange', order.index(len(rows)-1 if new else source), rows, mapping)

    def apply(self, operation, active, *, repair=False, **kwargs):
        ready = self.ready()
        if not ready and (self.app.busy or not self.rows or not (repair or operation == 'remove')
                          or self.app.motion_input_invalid or self.app.motion_rate_editing):
            raise ValueError('Correct the current model before editing stages.')
        # A failed solve leaves self.rows at the last accepted geometry. Use
        # the editor snapshot for recovery, including a failed edit in history.
        rows = self.current() if ready else self.app.project_snapshot()['stages']
        change = chain.edit(rows, operation, **kwargs)
        if ready and not change['changed']:
            return
        self.accept_change(operation, active, change['stages'], change['old_to_new'])

    def accept_change(self, operation, active, rows, mapping):
        a = self.app
        design = chain.generate(rows, quality=a.quality)
        snapshot = projection(rows)
        drafts = self.ordinary_drafts
        if not self.rows:
            ordinary = a.project_snapshot()
            inactive = set(ordinary['values']) - {a.family}
            if inactive:
                drafts = {key: {k: v for k, v in ordinary[key].items() if k in inactive}
                          for key in ('values', 'raw', 'automatic')}
                drafts['family'] = next(iter(drafts['values']))
        if getattr(a, 'inactive_planetary', None):
            snapshot['inactive_planetary'] = deepcopy(a.inactive_planetary)
        if len(rows) == 1 and not Decimal(str(rows[0]['angle'])) and design.values['input_rpm'] >= 0:
            # Keep the one-row envelope if ordinary validation would lose a
            # signed input or a placement that standalone models cannot encode.
            design = generate(rows[0]['family'], deepcopy(rows[0]['parameters']), quality=a.quality)
            snapshot.pop('stages')
            merge_drafts(snapshot, drafts, snapshot['family'])
        elif drafts:
            snapshot['ordinary_drafts'] = drafts
        sheets = getattr(a, 'component_sheets', {})
        if sheets:
            snapshot['component_sheets'] = self.mapped_sheets(design, mapping)
        if a.quality:
            snapshot['quality'] = a.quality
        self.active = active
        self.rows = None
        self.overview = self.overview and operation == 'replace'
        self.prepared = design
        self.permuting = operation in ('arrange', 'move') and mapping != list(range(len(mapping)))
        try:
            a.restore_project_snapshot(snapshot)
        finally:
            self.permuting = False
            self.prepared = None
        a.project_changed()
        a.components.refreshed(a.design)
        a.gear_measurement.refreshed(a.design)
        self.display(fit=operation != 'replace')

    def set_angle(self, angle):
        try:
            if isinstance(angle, str):
                angle = angle.strip().replace(',', '.')
            if Decimal(str(angle)) == Decimal(str(self.rows[self.active]['angle'])):
                self.display()
                return
            self.placing = True
            try:
                self.apply('replace', self.active, index=self.active, stage=dict(self.rows[self.active], angle=angle))
            finally:
                self.placing = False
        except (ValueError, ArithmeticError) as error:
            self.angle.add_css_class('field-error')
            self.angle_error = str(error) if isinstance(error, ValueError) else 'Enter a decimal angle.'
            self.hint.set_text(self.angle_error)
            if self.parent_window() is self.app.win:
                self.app.status_text(self.hint.get_text())
            else:
                self.angle.grab_focus()

    def generate(self, fields):
        rows = self.candidate(fields)
        before = getattr(self, 'prepared', None) or self.app.design
        if before and before.stages and before.quality == self.app.quality:
            if before.stages == rows:
                return before, before is self.app.canvas.design
            rpm = restore(rows[0]['parameters']).get('input_rpm')
            if rpm is not None and before.stages[1:] == rows[1:]:
                first = deepcopy(before.stages[0])
                attach(first['parameters'], 'input_rpm', rpm)
                if first == rows[0]:
                    return chain.with_input_rpm(before, rpm), True
        return chain.generate(rows, quality=self.app.quality), False

    def mapped_sheets(self, design, mapping=None):
        a = self.app
        sheets = getattr(a, 'component_sheets', {})
        if not sheets:
            return sheets
        before = a.design
        if mapping is None:
            if self.sheet_source is None or self.sheet_source == design.stages:
                return sheets
            mapping = list(range(len(self.sheet_source)))
        if self.rows:
            if self.sheet_source is None:
                raise ValueError('Restore the last valid model before moving component sheets.')
            if before is None or before.stages != self.sheet_source:
                before = chain.generate(self.sheet_source, quality=a.quality)
        return remap_chain(before, design, mapping, sheets)

    def accepted(self, design, reuse_scene):
        a = self.app
        self.rows = deepcopy(design.stages)
        self.sheet_source = self.rows
        self.baseline = deepcopy(a.collect_fields())
        if a.project_restoring or not reuse_scene:
            self.display()

    def visibility_changed(self, *_):
        c = self.app.canvas
        if self.overview or not self.multiple or not c.design or not c.design.stages:
            return
        stages = c.design.analysis['stage_chain']['stages']
        c.stage_context.clear()
        for side, j in [('previous', self.active-1), ('next', self.active+1)]:
            if 0 <= j < len(stages) and self.neighbours[side].get_active():
                c.stage_context.update(stages[j]['part_indices'])
        c.queue_render()
        if self.manager and self.manager.get_visible():
            self.workbench.sync_neighbours()

    def display(self, fit=False):
        a, c = self.app, self.app.canvas
        multi = self.multiple
        self.navigation.sync()
        if self.manager and self.manager.get_visible() and not multi:
            self.manager.close()
        c.stage_focus = c.stage_highlight = c.stage_bounds = None
        c.stage_context = set()
        self.handle.set_stage(None)
        if not multi or not c.design or not c.design.stages:
            return
        stages = c.design.analysis['stage_chain']['stages']
        index = self.active
        row = stages[index]
        if self.overview:
            c.stage_highlight = set(row['part_indices'])
            self.handle.configure(row, self.rows[index]['angle'])
        else:
            c.stage_focus = set(row['part_indices'])
            c.stage_bounds = chain.stage_bounds(c.design, index)
            self.visibility_changed()
        if fit:
            c.cancel_camera_transition()
            c.zoom, c.pan_offset = 1., (0., 0., 0.)
        c.queue_render()
        a.workspace_plane.queue_draw()
        if a.design is c.design:
            a.update_metrics(c.design)
            if self.manager and self.manager.get_visible():
                self.sync_manager()


class PlacementHandle(WheelHandle):
    """A projected grip in the current input plane, including skew axes."""
    turns = Decimal(0)

    def configure(self, row, angle):
        self.origin = row['input']['origin']
        self.axis = row['input']['direction']
        self.arm = sub(row.get('roll_handle', row['handle']), self.origin)
        if dot(self.arm, self.arm) <= 1e-10:
            low, high = chain.stage_bounds(self.view.design, self.app.stage_ui.active)
            self.arm = mul(row['input']['transverse'], max(sub(high, low)) / 2)
        with localcontext() as context:
            value = Decimal(str(angle))
            context.prec = max(512, value.adjusted()+4)
            self.start_angle = float(value % 360)
            # Whole turns must not inherit hundreds of fractional zeros.
            self.turns = (value - value % 360).to_integral_value() or Decimal(0)
        self.set_tooltip_text('Drag around the input shaft · Esc to cancel')
        self.set_stage(dict(origin_xy=self.origin[:2], z_mm=self.origin[2]) if dot(self.arm, self.arm) > 1e-10 else None)

    def available(self):
        v = self.view
        return bool(self.stage and v.motion_valid and not v.exploded and not v.section and
                    not v.tooth_detail and v.inspection_phase is None and v.isolated_indices is None
                    and not self.app.search_preview.get_visible()
                    and abs(dot(ray(0, 0, *self.camera())[1], self.axis)) > .025)

    def point(self, angle=None, camera=None):
        delta = radians(angle-self.start_angle) if angle is not None else 0.
        radial = add(mul(self.arm, cos(delta)), mul(cross(self.axis, self.arm), sin(delta)))
        return project(add(self.origin, radial), *(camera or self.camera()))

    def snap_angle(self, angle):
        step = Decimal(str(self.app.workspace_preferences['stage_increment']))
        with localcontext() as context:
            context.prec = max(512, self.turns.adjusted() - step.adjusted() + 32)
            absolute = self.turns + Decimal(str(angle))
            mark = (absolute / step).to_integral_value(rounding=ROUND_HALF_UP)
            return float(mark * step - self.turns)

    def absolute(self, angle):
        with localcontext() as context:
            context.prec = max(512, self.turns.adjusted()+32)
            return self.turns + Decimal(str(angle))

    def graphical_angle(self, angle):
        # Snap against the full turn count first. A drag on an exponential
        # source can then exceed the project format's 512-character limit.
        value = self.absolute(angle)
        if len(str(value)) <= 512:
            return value
        with localcontext() as context:
            context.prec = max(512, value.adjusted()+32)
            reduced = (value % 360).normalize()
            return reduced if len(str(reduced)) <= 512 else round(reduced, 10).normalize()

    def angle_text(self):
        value = self.graphical_angle(self.angle)
        return f'{value.normalize():f}°' if -8 <= value.adjusted() <= 10 else f'{value:.8g}°'

    def ticks(self):
        step = Decimal(str(self.app.workspace_preferences['stage_increment']))
        # Show at most 72 marks per turn. Centre the interval on the drag so
        # non-divisors of 360 always use the current unwrapped grid.
        with localcontext() as context:
            context.prec = max(512, self.turns.adjusted() - step.adjusted() + 32)
            spacing = step * (Decimal(5) / step).to_integral_value(rounding=ROUND_CEILING)
            center = self.angle if self.angle is not None else self.start_angle
            start = self.absolute(center) - 180
            mark = (start / spacing).to_integral_value(rounding=ROUND_CEILING) * spacing
            return [float(mark + i*spacing - self.turns) for i in range(72)
                    if mark + i*spacing < start + 360]

    def begin(self, gesture, x, y):
        super().begin(gesture, x, y)
        if self.anchor is not None:
            self.view.cancel_camera_transition()
            self.view.set_motion_playing(False)
            self.source = self.view.design
        self.last_angle = self.start_angle
        self.snapping = False

    def draw_path(self, area, cr, width, height):
        if not self.available():
            return
        camera = self.camera()
        # A clearance adjustment can translate even the incoming shaft.
        # Follow it visually, retaining the original drag plane for picking.
        if self.view.stage_preview:
            x, y = project(self.origin, *camera)
            u, v = project(self.placed_origin, *camera)
            cr.translate(u-x, v-y)
        color = self.dial_color or self.view.palette['selection']
        if self.app.workspace_preferences['stage_snap']:
            center = project(self.origin, *camera)
            cr.set_source_rgba(*color, .9)
            cr.set_line_width(1.5)
            for mark in self.ticks():
                x, y = self.point(mark, camera)
                dx, dy = x-center[0], y-center[1]
                k = 6 / max(1, hypot(dx, dy))
                cr.move_to(x, y)
                cr.line_to(x+k*dx, y+k*dy)
            cr.stroke()
            if self.angle is not None and self.snapping:
                cr.arc(*self.point(self.angle, camera), 14, 0, tau)
                cr.set_line_width(3)
                cr.stroke()
        super().draw_path(area, cr, width, height)

    def move(self, gesture, dx, dy):
        if self.anchor is None or not self.available() or self.source is not self.view.design:
            self.cancel()
            return
        p, d = ray(self.anchor[0]+dx, self.anchor[1]+dy, *self.camera())
        t = dot(sub(self.origin, p), self.axis)/dot(d, self.axis)
        radial = sub(add(p, mul(d, t)), self.origin)
        delta = atan2(dot(self.axis, cross(self.arm, radial)), dot(self.arm, radial))
        previous = self.angle
        self.angle = None
        if dot(radial, radial) > 1e-10:
            raw = self.start_angle + degrees(delta)
            self.last_angle = round(raw + 360 * round((self.last_angle - raw) / 360), 10)
            shift = gesture and gesture.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK
            self.snapping = self.app.workspace_preferences['stage_snap'] and not shift
            self.angle = self.snap_angle(self.last_angle) if self.snapping else self.last_angle
        if self.angle != previous:
            self.view.stage_preview = None
            if self.angle is not None:
                try:
                    self.preview_angle(self.source, self.angle)
                    if getattr(self, 'preview_error', False):
                        self.app.status_text('Geometry generated')
                        self.preview_error = False
                except ValueError as error:
                    self.angle = None
                    self.preview_error = True
                    self.app.status_text(str(error))
        self.view.queue_render()
        self.queue_draw()

    def preview_angle(self, design, angle):
        from motion import transform
        active = self.app.stage_ui.active
        packet = stage_placement.preview(design, active, str(self.graphical_angle(angle)))
        index = design.analysis['stage_chain']['stages'][active]['part_indices'][0]
        self.placed_origin = transform(packet['matrices'][index], self.origin)
        self.view.stage_preview = packet

    def end(self, gesture, dx, dy):
        # A stationary modifier change must not change the last displayed mark.
        angle = self.angle
        valid = (self.anchor is not None and self.available() and self.source is self.view.design
                 and self.view.stage_preview and hypot(dx, dy) > 2)
        self.cancel()
        if valid and angle is not None:
            self.commit(angle)

    def cancel(self, *_):
        self.source = None
        if self.view.stage_preview:
            self.view.stage_preview = None
            self.view.queue_render()
        super().cancel()


class Arranger:
    """Transient permutation; the same card widgets survive every gap crossing."""
    def __init__(self, controller, new=None):
        from model_catalog_ui import catalog_image
        self.ui, self.new = controller, new
        a = controller.app
        rows = controller.current() + ([new] if new else [])
        self.order = list(range(len(rows)))
        self.source = len(rows)-1 if new else controller.active
        self.dragging = False
        self.window = Gtk.Window(application=a, transient_for=controller.parent_window(), modal=True,
                                 title='Arrange stages', css_classes=['reducers', 'armonia'])
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16,
                       margin_bottom=16, margin_start=18, margin_end=18)
        self.window.set_child(root)
        header = Gtk.Box(spacing=8)
        header.append(Gtk.Label(label='Input', css_classes=['step-title']))
        header.append(Gtk.Separator(valign=Gtk.Align.CENTER, hexpand=True))
        header.append(Gtk.Label(label='→'))
        header.append(Gtk.Label(label='Output', css_classes=['step-title']))
        root.append(header)
        self.strip = Gtk.Box(spacing=4)
        layer = Gtk.Overlay(child=self.strip)
        self.floating = Gtk.Picture(visible=False, can_target=False, halign=Gtk.Align.START,
                                    valign=Gtk.Align.CENTER, can_shrink=True,
                                    content_fit=Gtk.ContentFit.CONTAIN)
        layer.add_overlay(self.floating)
        layer.set_clip_overlay(self.floating, True)
        root.append(layer)
        self.cards, self.gaps = [], []
        for i, row in enumerate(rows):
            name = CATALOG[row['family']][0]
            card = button('', lambda i=i: self.choose(i), 'stage-card')
            card.set_cursor_from_name('grab')
            label = 'New stage' if new and i == len(rows)-1 else f'Stage {i+1}'
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            box.append(Gtk.Label(label=label, css_classes=['field-label']))
            frame = Gtk.Overlay()
            frame.set_size_request(108, 76)
            frame.add_overlay(Gtk.Picture(paintable=catalog_image(a, row['family']), can_shrink=True,
                                          content_fit=Gtk.ContentFit.CONTAIN))
            box.append(frame)
            box.append(Gtk.Label(label=name, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                                 justify=Gtk.Justification.CENTER, width_chars=1, max_width_chars=12))
            card.set_child(box)
            accessible_label(a, card, label+' · '+name)
            self.cards.append(card)
            self.strip.append(card)
        for i in range(len(rows)+1):
            gap = button('›', lambda i=i: self.place(i), 'stage-gap')
            self.strip.append(gap)
            self.gaps.append(gap)
        self.message = Gtk.Label(xalign=0, wrap=True, width_chars=1, css_classes=['muted'])
        root.append(self.message)
        footer = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        footer.append(button('Cancel', self.window.close))
        self.confirm = button('Add stage' if new else 'Apply order', self.commit, 'primary')
        footer.append(self.confirm)
        root.append(footer)
        self.drag = Gtk.GestureDrag(button=1, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        self.drag.connect('drag-begin', self.begin)
        self.drag.connect('drag-update', self.move)
        self.drag.connect('drag-end', self.end)
        self.drag.connect('cancel', self.cancel_drag)
        self.strip.add_controller(self.drag)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', lambda _, key, *_args: self.window.close() or True if key == Gdk.KEY_Escape else False)
        self.window.add_controller(keys)
        self.window.connect('close-request', self.closed)
        self.refresh()
        controller.arranger = self
        self.window.present()
        a.language.refresh()

    def closed(self, *_):
        self.ui.arranger = None
        return False

    def choose(self, i):
        self.source = i
        self.refresh()

    def refresh(self):
        previous = None
        for i, ident in enumerate(self.order):
            gap, card = self.gaps[i], self.cards[ident]
            self.strip.reorder_child_after(gap, previous)
            self.strip.reorder_child_after(card, gap)
            previous = card
            if ident == self.source:
                card.add_css_class('selected')
            else:
                card.remove_css_class('selected')
        self.strip.reorder_child_after(self.gaps[-1], previous)
        for i, gap in enumerate(self.gaps):
            old = self.order.index(self.source)
            selected = i == old
            title = f'Move to position {i+1-int(i>old)}'
            gap.set_tooltip_text(title)
            accessible_label(self.ui.app, gap, title)
            gap.set_label('▸' if selected else '›')
            if selected:
                gap.add_css_class('selected')
            else:
                gap.remove_css_class('selected')
        self.message.set_text('Drag a stage or select it and click an arrow to place it.')

    def place(self, gap):
        old = self.order.index(self.source)
        target = gap - int(gap > old)
        if target != old:
            self.order.insert(target, self.order.pop(old))
            self.refresh()

    def begin(self, drag, x, y):
        self.dragging = False
        self.origin = x
        self.initial = self.order.copy()
        self.centres = []
        self.grab = None
        for ident in self.order:
            ok, rect = self.cards[ident].compute_bounds(self.strip)
            if not ok:
                return
            self.centres.append(rect.get_x()+rect.get_width()/2)
            if rect.get_x() <= x <= rect.get_x()+rect.get_width():
                self.grab = ident
                self.anchor = rect.get_x()

    def move(self, drag, dx, dy):
        if self.grab is None or abs(dx) < 5 and not self.dragging:
            return
        if not self.dragging:
            drag.set_state(Gtk.EventSequenceState.CLAIMED)
            self.dragging = True
            self.choose(self.grab)
            self.strip.set_cursor_from_name('grabbing')
            card = self.cards[self.grab]
            self.floating.set_size_request(card.get_allocated_width(), card.get_allocated_height())
            self.floating.set_paintable(Gtk.WidgetPaintable.new(card).get_current_image())
            self.floating.set_visible(True)
            card.set_opacity(.16)
        maximum = self.strip.get_width()-self.cards[self.grab].get_allocated_width()
        self.floating.set_margin_start(max(0, min(maximum, round(self.anchor+dx))))
        gap = sum(x < self.origin+dx for x in self.centres)
        target = gap - int(gap > self.initial.index(self.source))
        if self.order.index(self.source) != target:
            self.order.remove(self.source)
            self.order.insert(target, self.source)
            self.refresh()

    def end(self, drag, dx, dy):
        if self.dragging:
            self.move(drag, dx, dy)
            self.finish_drag()

    def finish_drag(self):
        if self.dragging:
            self.cards[self.grab].set_opacity(1)
            self.floating.set_visible(False)
            self.floating.set_paintable(None)
            self.strip.set_cursor(None)
            self.dragging = False

    def cancel_drag(self, *_):
        if self.dragging:
            self.finish_drag()
            self.order = self.initial
            self.refresh()

    def commit(self):
        try:
            self.ui.arrange(self.order, self.new, self.source)
        except ValueError as error:
            self.message.set_text(str(error))
            return
        self.window.close()
