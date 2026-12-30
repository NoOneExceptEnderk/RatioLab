# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Geometry-bound selection and revision-bound measurement; view-only operations."""
from copy import deepcopy
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from math import hypot, pi
import re
from threading import Event
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gdk, GLib, Gtk, Pango
from project_document import equivalent
from motion import SPEED_KEYS, same_geometry
from workspace_tools import actions, details
from measurement_references import fixed_axis_point, nominal_dimensions
import component_geometry as geometry
import selected_export
from export_feedback import ExportResult
from ui_language import translate


def component_title(part):
    """Readable presentation only; source names and indices remain authoritative."""
    name=part.name;stage=re.match(r'^S(\d+)_(.*)$',name)
    if stage:name=stage.group(2)
    qualifier=re.search(r'_(envelope|generated|prescribed)$',name)
    if qualifier:name=name[:qualifier.start()]
    compound=re.fullmatch(r'Compound_(\d+)_(rim(\d+)|hub)',name)
    if compound:
        title=f'Compound planet {compound.group(1)} · '+(f'rim {compound.group(3)}' if compound.group(3) else 'hub')
    else:
        def words(value):
            tokens=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',value.replace('_',' ')).split()
            return ' '.join(token if token.isupper() else token.lower() for token in tokens)
        prefixes={'Generator_wave':'wave generator','Disc_cycloidal':'cycloidal disc',
            'Bearing_eccentric':'eccentric bearing','Bearing_planetcarrier':'planet carrier bearing',
            'Shaft_input':'input shaft','Shaft_output':'output shaft','Flange_output':'output flange',
            'Pin_output':'output pin','Ring_output':'output ring','Ring_fixed':'fixed ring',
            'Sun_input':'input sun','Pinion_input':'input pinion'}
        title=words(name)
        for prefix,replacement in prefixes.items():
            if name==prefix or name.startswith(prefix+'_'):
                title=replacement+(' '+words(name[len(prefix)+1:]) if name!=prefix else '');break
        if title.endswith((' lower',' upper')):
            body,position=title.rsplit(' ',1);title=position+' '+body
        title=title[:1].upper()+title[1:]
    if qualifier:title+=' · '+qualifier.group(1)
    layer=part.port.get('layer')
    if type(layer) is int:title+=f' · layer {layer}'
    return (f'Stage {stage.group(1)} · ' if stage else '')+title


def selection_snapshot(snapshot):
    """Bind selection to geometry; operating edits still invalidate measurements."""
    snapshot=deepcopy(snapshot)
    snapshot.pop('quality',None)
    snapshot.pop('component_sheets',None)
    for section in ('values','raw'):
        fields=snapshot.get(section,{}).get(snapshot.get('family'),{})
        for key in SPEED_KEYS:fields.pop(key,None)
    return snapshot


def label(text=''):
    return Gtk.Label(label=text,xalign=0,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,selectable=False)


def compact(value, precision=6):
    return f'{value:.{precision}f}'.rstrip('0').rstrip('.')


def _set_caption(widget, formatter, *fields):
    """Keep immutable values separate from messages, even after a language change."""
    @lru_cache(maxsize=1)
    def render(language):
        return formatter(language, *fields)

    original = render('en')

    def localize(_app, source, language):
        # A warning or an empty state may have replaced this caption.
        return render(language) if source == original else translate(source, language)

    widget._ratiolab_label_localizer = localize
    widget.set_text(original)


def _role(role, language):
    # English source roles are lowercase, even when a title is capitalized.
    return role if language == 'en' else translate(role, language)


def _row_title(row, name, role):
    # Only labels have a custom localizer. Keep the enclosing row's tooltip in
    # sync with its title without passing the source name to the translator.
    reference = row.weak_ref()
    row._ratiolab_literal_tooltip = True
    row.set_tooltip_text(f'Source name: {name}\nRole: {role}')
    previous = 'en'

    def localize(_app, source, language):
        nonlocal previous
        if previous != language and (owner := reference()) is not None:
            template = translate('Source name: {arg0}\nRole: {message1}', language)
            owner.set_tooltip_text(template.format(arg0=name, message1=_role(role, language)))
            previous = language
        return translate(source, language)

    return localize


def _selection(language, count, titles, isolated):
    names = ' · '.join(f'{number:03d} {translate(title, language)}' for number, title in titles)
    if count > 2:
        names += f' · +{count-2}'
    message = ('Selected components: {value} · {message0} · isolated · Ctrl/Shift adds' if isolated else
               'Selected components: {value} · {message0} · Ctrl/Shift adds')
    return translate(message, language).format(value=count, message0=names)


def _descriptions(language, entries):
    identity = translate('Source name: {arg0} · role: {message1} · BOM code: {arg2}', language)
    bounds = translate('Nominal sampled XYZ bounds: {arg0} mm · min {arg1} · max {arg2}', language)
    lines = []
    for number, title, name, role, code, size, minimum, maximum in entries:
        lines.append(f'{number:03d} {translate(title, language)}')
        lines.append(identity.format(arg0=name, message1=_role(role, language), arg2=code))
        lines.append(bounds.format(arg0=size, arg1=minimum, arg2=maximum))
    return '\n'.join(lines)


def _reading(language, points, axial, distance, delta, pose, phase):
    lines = list(points)
    if distance is not None:
        message = 'Centre distance: {value} mm' if axial else 'A–B straight distance: {arg0} mm'
        lines.append(translate(message, language).format(value=distance, arg0=distance))
        lines.append('B − A · ΔXYZ: ' + delta)
    message = '{message0} · Phase {arg1}°' if axial else '{message0} · Phase {arg1}° · sampled surfaces'
    lines.append(translate(message, language).format(message0=translate(pose, language), arg1=phase))
    return '\n'.join(lines)


class ComponentRow(Gtk.Box):
    """Keep the readable source identity independent of the action buttons."""
    def __init__(self, title, size, visible, toggle, visibility):
        super().__init__(spacing=5)
        self.add = Gtk.Button(icon_name='list-add-symbolic', css_classes=['flat'],
                              tooltip_text='Add to selection')
        self.add.connect('clicked', lambda _: toggle())
        self.append(self.add)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.title = label(title)
        self.title.add_css_class('action-title')
        words.append(self.title)
        if size:
            extent = label(size)
            extent.add_css_class('muted')
            words.append(extent)
        self.append(words)
        eye = Gtk.Button(icon_name='view-reveal-symbolic' if visible else 'view-conceal-symbolic',
                         tooltip_text='Hide component' if visible else 'Show component', css_classes=['flat'])
        eye.connect('clicked', lambda _: visibility())
        self.append(eye)

    def get_text(self):
        return self.title.get_text()

    def selected(self, active):
        self.add.set_icon_name('object-select-symbolic' if active else 'list-add-symbolic')
        self.add.set_tooltip_text('Remove from selection' if active else 'Add to selection')


class Controller:
    def __init__(self,app,container):
        self.app=app;self.window=None;self.snapshot=None;self.revision=None;self.selected=();self.saved_filters=None;self.points=[];self.cache={};self.syncing=False;self.pose=None;self.alive=True
        self.design=None;self.scene=None
        self.nominal_details={};self.list_state=None
        self.bounds = {}
        self.axis_buttons = {}
        self.axis_view = self.cursor = None
        self.follow_isolation = False
        self.button=Gtk.Button(label='Components / measure…');self.button.connect('clicked',lambda _:self.open())
        self.summary=label('Click a visible surface to select · Ctrl/Shift adds');self.summary.set_hexpand(True)
        self.markers=Gtk.DrawingArea(hexpand=True,vexpand=True);self.markers.set_can_target(False);self.markers.set_draw_func(self.draw);app.preview_overlay.add_overlay(self.markers)
        container.register('components', self)
        self.summary.connect('notify::label',lambda w,*_:app.status_text(w.get_text()) if 'unavailable' in w.get_text().lower() else None)
        # Stage navigation may consume a click on an exposed translucent part.
        app.canvas.connect_after('component-click',lambda *args:self.clicked(*args) if app.pick_mode.get_selected()!=0 else None)
        app.canvas.connect('view-changed',lambda *_:self.markers.queue_draw())
        app.canvas.connect('display-state',self.display_changed)
        app.canvas.connect('motion-state',self.display_changed)
        app.canvas.connect('inspection-state',self.inspection_changed)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.cursor_key)
        app.canvas.add_controller(keys)
        app.win.connect('unrealize',lambda *_:self.close())

    def current(self):
        app=self.app
        return self.alive and getattr(app,'project_alive',False) and self.revision is not None and hasattr(app,'document') and self.revision==app.document.token and self.snapshot is not None and equivalent(app.project_snapshot(),self.snapshot) and self.valid_indices(self.selected,app.design)

    def changed(self,snapshot):
        if self.snapshot is not None and not equivalent(snapshot,self.snapshot):
            if self.same_selection_snapshot(snapshot):
                self.clear_points();self.cache={}
            else:self.invalidate('Model changed · selection cleared')

    def same_selection_snapshot(self,snapshot):
        return (self.revision is not None and self.revision[0]==self.app.document.token[0]
                and self.snapshot is not None
                and equivalent(selection_snapshot(self.snapshot),selection_snapshot(snapshot)))

    def valid_indices(self,indices,design):
        return design is not None and all(type(i) is int and 0<=i<len(design.parts) for i in indices)

    def same_components(self,design):
        # Rate updates copy Parts to update their operating ports. The sampled
        # geometry and scene remain shared, retaining the same source indices.
        previous=self.design
        return bool(previous and design and same_geometry(previous,design.family,design.values)
                    and self.scene is not None and (self.scene is self.app.canvas.scene or getattr(previous,'quality',{})!=getattr(design,'quality',{}))
                    and len(previous.parts)==len(design.parts)
                    and all(a.name==b.name and a.role==b.role
                            and all(getattr(a,key) is getattr(b,key) for key in ('outer','holes','mesh','stations','frame'))
                            for a,b in zip(previous.parts,design.parts)))

    def refreshed(self,design):
        app=self.app
        if not hasattr(app,'document'):return
        if not self.same_components(design):
            self.nominal_details.clear()
            self.bounds.clear()
        snapshot=app.project_snapshot()
        changed=self.revision!=app.document.token or (self.snapshot is not None and not equivalent(self.snapshot,snapshot))
        if not (self.same_selection_snapshot(snapshot) and self.same_components(design)
                and self.valid_indices(self.selected,design)):
            self.invalidate('Select components from this revision')
        elif changed:self.clear_points()
        self.revision=app.document.token;self.snapshot=deepcopy(snapshot)
        self.design=design;self.scene=app.canvas.scene
        self.cache={}
        self.populate();self.update()

    def invalidate(self,message='Document replaced · selection cleared'):
        self.nominal_details.clear()
        self.bounds.clear()
        self.selected=();self.points=[];self.cache={};self.revision=None;self.snapshot=None
        self.design=None;self.scene=None
        self.restore()
        self.clear_points()
        self.app.canvas.selected_indices=();self.app.canvas.queue_render();self.markers.queue_draw()
        self.summary.set_text(message)
        if self.window:self.populate();self.update()

    def close(self):
        self.invalidate();self.alive=False
        if self.window:self.window.destroy();self.window=None

    def open(self):
        if self.window:self.window.present();return
        self.list_state=None
        self.axis_state=None
        if hasattr(self.app,'document') and self.app.design and self.revision is None:self.refreshed(self.app.design)
        win=self.app.tools.panel('components')
        self.window=win;body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,margin_start=14,margin_end=14,margin_top=8,margin_bottom=14);win.set_child(body)
        # The controller retains this label after its previous panel is removed.
        # Move it from that retired body before adding it to the new inspector.
        parent=self.summary.get_parent()
        if parent:parent.remove(self.summary)
        self.inspector_stack=Gtk.Stack();self.inspector_stack.set_hhomogeneous(False);self.inspector_stack.set_vhomogeneous(False)
        tabs = Gtk.StackSwitcher(stack=self.inspector_stack, css_classes=['viewbar', 'linked'],
                                 margin_start=14, margin_end=14, margin_top=8)
        win.form.prepend(tabs)
        self.summary.set_visible(True)
        body.append(self.summary)
        body.append(self.inspector_stack)
        parts_body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=7)
        measure_body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=7)
        self.inspector_stack.add_titled(measure_body,'measure','Measure')
        self.inspector_stack.add_titled(parts_body,'parts','Components')
        self.inspector_stack.set_visible_child_name('parts')
        body=parts_body
        self.list=Gtk.ListBox(selection_mode=Gtk.SelectionMode.MULTIPLE);self.list.connect('selected-rows-changed',self.rows_changed)
        scroll=Gtk.ScrolledWindow(vexpand=True, min_content_height=146, max_content_height=245,
                                  propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.list);body.append(scroll)
        self.nominals = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.preview_size = label()
        self.preview_size.set_selectable(True)
        self.nominals.append(self.preview_size)
        self.nominal_title = label('Nominal dimensions · mm')
        self.nominal_title.add_css_class('heading')
        self.nominals.append(self.nominal_title)
        self.nominal_values = {}
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=8, row_spacing=4)
        for i, (key, title) in enumerate([('tip', 'Tip Ø'), ('pitch', 'Pitch Ø'), ('bore', 'Bore Ø'),
                                          ('shaft', 'Shaft Ø'), ('width', 'Width'), ('spacing', 'Centre distance')]):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            name = label(title)
            name.add_css_class('muted')
            column.append(name)
            value = label()
            value.add_css_class('action-title')
            value.set_selectable(True)
            self.nominal_values[key] = value
            column.append(value)
            grid.attach(column, i%3, i//3, 1, 1)
        self.nominals.append(grid)
        body.append(self.nominals)
        buttons=actions(body)
        self.isolate_button=Gtk.Button(label='Isolate');self.isolate_button.connect('clicked',lambda _:self.isolate());buttons.append(self.isolate_button)
        self.restore_button=Gtk.Button(label='Restore view');self.restore_button.connect('clicked',lambda _:self.restore());buttons.append(self.restore_button)
        self.teeth_button=Gtk.Button(label='View teeth',tooltip_text='Select one supported gear to view its teeth.')
        self.teeth_button.connect('clicked',lambda _:self.view_teeth());buttons.append(self.teeth_button)
        self.metrology_button=Gtk.Button(label='Gear metrology…')
        self.metrology_button.connect('clicked',lambda _:self.app.gear_measurement.open())
        buttons.append(self.metrology_button)
        clear=Gtk.Button(label='Clear selection');clear.connect('clicked',lambda _:self.select(()));buttons.append(clear)
        self.detail=label();self.detail.set_selectable(True);detail_scroll=Gtk.ScrolledWindow(min_content_height=45,max_content_height=115,propagate_natural_height=True);detail_scroll.set_child(self.detail);details(body,'Component details',detail_scroll)
        self.measure=Gtk.CheckButton(label='Measure surfaces')
        self.measure.connect('toggled',self.measure_mode_changed)
        self.inspector_stack.connect('notify::visible-child-name',lambda stack,*_:self.measure.set_active(stack.get_visible_child_name()=='measure'))
        self.build_measure(measure_body)
        body.append(Gtk.Separator());self.export_text=label();body.append(self.export_text)
        exports=actions(body);self.export_buttons=[]
        for kind,title in [('step','STEP'),('stl','STL'),('profiles','DXF / SVG'),('package','Package')]:
            b=Gtk.Button(label=title);b.connect('clicked',lambda _,k=kind:self.app.open_export(k, selected=True));exports.append(b);self.export_buttons.append(b)
        self.sheets_button=Gtk.Button(label='PDF sheets…',tooltip_text='Production / inspection sheets…')
        self.sheets_button.connect('clicked',lambda _:self.open_sheets())
        exports.append(self.sheets_button)
        win.connect('close-request',self.window_closed)
        self.populate();self.update();win.present();tabs.grab_focus()

    def measure_mode_changed(self, widget):
        self.clear_points()
        self.leave_axes()
        self.summary.set_visible(not widget.get_active())
        self.inspector_stack.set_visible_child_name('measure' if widget.get_active() else 'parts')
        self.window.scroll.get_vadjustment().set_value(0)
        if widget.get_active():self.app.pick_mode.set_selected(2)
        elif self.app.pick_mode.get_selected()==2:self.app.pick_mode.set_selected(1)

    def window_closed(self,*_):
        self.restore();self.clear_points();self.window=None
        if self.app.pick_mode.get_selected()==2:self.app.pick_mode.set_selected(1)
        return False

    def populate(self):
        if not self.window:return
        visible=self.visible_indices()
        rows=tuple((p.name,p.role,component_title(p)) for p in self.app.design.parts) if self.app.design and self.revision is not None else ()
        self.populate_axes(rows)
        state=(id(self.app.canvas.scene),visible,rows)
        if state==self.list_state:
            # Rate-only revisions retain component identity and the same
            # visible rows. Synchronize selection without replacing widgets.
            selected=tuple(row.source_index for row in self.list.get_selected_rows())
            if selected!=self.selected:
                self.syncing=True
                try:
                    self.list.unselect_all()
                    for index in self.selected:self.list.select_row(self.list.get_row_at_index(index))
                finally:self.syncing=False
            return
        self.list_state=state
        self.syncing=True
        while (child:=self.list.get_first_child()):self.list.remove(child)
        if self.app.design and self.revision is not None:
            for i,p in enumerate(self.app.design.parts):
                row=Gtk.ListBoxRow();row.source_index=i
                title = f'{i+1:03d} · {component_title(p)}'+(' · hidden' if i not in visible else '')
                # Large trains only need bounds for selected bodies; avoid a
                # whole scene traversal for the inspector's first frame.
                size = self.preview_extent(i, brief=True) if len(rows) <= 10 else ''
                row.set_child(ComponentRow(title, size, i in visible,
                    lambda index=i: self.select(set(self.selected) ^ {index}),
                    lambda index=i: self.toggle_visibility(index)))
                row.get_child().title._ratiolab_label_localizer = _row_title(row, p.name, p.role)
                self.list.append(row)
                if i in self.selected:self.list.select_row(row)
        self.syncing=False

    def rows_changed(self,*_):
        if not self.syncing:self.select(tuple(row.source_index for row in self.list.get_selected_rows()),False)

    def preview_extent(self, index, brief=False):
        if index not in self.bounds:
            self.bounds[index] = geometry.dimensions(self.app.design.parts[index])
        extent = ' × '.join(compact(q, 2) for q in self.bounds[index]['size_mm'])
        return f'Bounds · {extent} mm' if brief else f'Preview size · {extent} mm'

    def select(self,indices,sync=True):
        if not self.current():return
        indices=tuple(indices)
        if not self.valid_indices(indices,self.app.design):
            self.invalidate('Component unavailable · selection cleared');return
        self.selected=tuple(sorted(set(indices)));self.app.canvas.selected_indices=self.selected
        if hasattr(self.app, 'gear_measurement'):
            self.app.gear_measurement.sync_transfer()
        if self.follow_isolation:
            if self.selected:self.app.canvas.isolated_indices=self.selected
            else:self.restore()
        self.app.canvas.queue_render()
        if sync:self.populate()
        self.update()

    def update(self):
        if hasattr(self.app,'update_export_scope'):self.app.update_export_scope()
        current=self.current();n=len(self.selected)
        if self.revision is not None:
            if current and n:
                titles = tuple((i+1, component_title(self.app.design.parts[i])) for i in self.selected[:2])
                _set_caption(self.summary, _selection, n, titles, self.follow_isolation)
            else:
                self.summary._ratiolab_label_localizer = None
                message = ('Selected components: {value} · isolated · Ctrl/Shift adds' if self.follow_isolation else
                           'Selected components: {value} · Ctrl/Shift adds')
                self.summary.set_text(message.format(value=n))
        if not self.window:return
        if self.list_state:
            for i in range(len(self.list_state[-1])):
                self.list.get_row_at_index(i).get_child().selected(i in self.selected)
        self.isolate_button.set_sensitive(current and n>0);self.restore_button.set_sensitive(self.saved_filters is not None)
        for button in self.export_buttons:button.set_sensitive(current and n>0 and not self.app.busy)
        self.sheets_button.set_sensitive(current and n==1 and not self.app.busy)
        from tooth_tip_preview import supported
        self.teeth_button.set_sensitive(current and n==1 and not self.app.busy
            and supported(self.app.design.parts[self.selected[0]]))
        from tool_capabilities import gauge_components
        self.metrology_button.set_sensitive(current and n==1 and self.selected[0] in gauge_components(self.app.design) and not self.app.busy)
        self.sheets_button.set_tooltip_text('Production / inspection sheets…' if current and n==1 else 'Sheets require exactly one selected component.')
        self.nominals.set_visible(current and n == 1)
        if current and n == 1:
            i = self.selected[0]
            self.preview_size.set_text(self.preview_extent(i))
            dims = nominal_dimensions(self.app.design, self.app.design.parts[i])
            self.nominal_title.set_visible(bool(dims))
            for key, value in self.nominal_values.items():
                value.set_visible(key in dims)
                value.get_parent().set_visible(key in dims)
                value.set_text(compact(dims[key]) if key in dims else '')
        descriptions=[]
        if current:
            import bom
            for i in self.selected:
                # Bounds/BOM identity describe nominal geometry, not RPM or
                # display pose. Keep at most one entry per current component;
                # refreshed()/invalidate() clear it when that geometry changes.
                if i not in self.nominal_details:
                    p=self.app.design.parts[i]
                    self.preview_extent(i)
                    dims=self.bounds[i]
                    size = ' × '.join(f'{q:.6g}' for q in dims['size_mm'])
                    self.nominal_details[i] = (i+1, component_title(p), p.name, p.role, bom.part_info(p)['code'],
                                               size, self.xyz(dims['min_mm']), self.xyz(dims['max_mm']))
                descriptions.append(self.nominal_details[i])
        self.export_text.set_text('Export 1 selected component · nominal pose · includes hidden selections' if n == 1 else
                                  f'Export {n} selected components · nominal pose · includes hidden selections')
        if descriptions:
            _set_caption(self.detail, _descriptions, tuple(descriptions))
        else:
            self.detail._ratiolab_label_localizer = None
            self.detail.set_text('No current selection')
        if not self.points:self.empty_reading()

    @staticmethod
    def xyz(q):return '('+', '.join(f'{v:.6f}' for v in q)+') mm'

    def open_sheets(self):
        if not self.current() or len(self.selected)!=1 or self.app.busy:return None
        from component_sheets_ui import open_editor
        return open_editor(self.app,self.selected[0])

    def visible_indices(self):
        c=self.app.canvas
        return tuple(p.source_index for p in c.scene.parts
                     if (c.isolated_indices is None or p.source_index in c.isolated_indices)
                     and (c.stage_focus is None or p.source_index in c.stage_focus)) if c.scene else ()

    def isolate(self):
        if not self.current() or not self.selected:return
        app=self.app
        app.interference.restore_view()
        if self.saved_filters is None:self.saved_filters=app.view_state()
        self.follow_isolation = True
        app.canvas.isolated_indices=self.selected
        for key in ('support','housing'):app.view_options[key].set_active(True)
        self.populate();self.update();app.canvas.queue_render()

    def toggle_visibility(self, index):
        if not self.current() or self.app.busy:
            return
        app = self.app
        app.interference.restore_view()
        if self.saved_filters is None:
            self.saved_filters = app.view_state()
        self.follow_isolation = False
        visible = set(self.visible_indices())
        if index in visible:
            visible.remove(index)
        else:
            role = app.design.parts[index].role
            if role in ('support', 'housing'):
                app.view_options[role].set_active(True)
            visible.add(index)
        app.canvas.isolated_indices = tuple(sorted(visible))
        app.canvas.queue_render()
        self.display_changed()

    def restore(self):
        self.leave_axes()
        self.follow_isolation = False
        saved=self.saved_filters;self.saved_filters=None;self.app.canvas.isolated_indices=None
        if saved:self.app.restore_view_state(saved)
        self.app.canvas.queue_render()
        if self.window:self.populate();self.update()

    def nominal(self):
        self.app.interference.restore_view();self.app.canvas.reset_motion();self.clear_points()
        for key in ('exploded','section'):self.app.view_options[key].set_active(False)

    def build_measure(self, body):
        self.targets = Gtk.Box(homogeneous=True, css_classes=['linked', 'viewbar'])
        self.surface_button = Gtk.ToggleButton(label='Surfaces', active=True)
        self.axes_button = Gtk.ToggleButton(label='Axes and bores')
        self.axes_button.set_group(self.surface_button)
        self.targets.append(self.surface_button)
        self.targets.append(self.axes_button)
        body.append(self.targets)
        body.append(Gtk.Separator())
        self.pick_warning = label()
        self.pick_warning.add_css_class('error')
        body.append(self.pick_warning)
        self.distance_label = label()
        self.distance_label.set_selectable(True)
        self.distance_label.set_xalign(1)
        body.append(self.distance_label)
        body.append(Gtk.Separator())
        self.endpoints = []
        for letter in 'AB':
            row = Gtk.Box(spacing=10)
            key = label(letter)
            key.add_css_class('heading')
            name = label()
            name.set_hexpand(True)
            row.append(key)
            row.append(name)
            self.endpoints.append(name)
            body.append(row)
        controls = Gtk.Box(spacing=8, css_classes=['viewbar'])
        self.xyz_button = Gtk.ToggleButton(label='XYZ coordinates')
        self.xyz_button.connect('toggled', lambda *_: self.xyz_grid.set_visible(self.xyz_button.get_active() and bool(self.points)))
        controls.append(self.xyz_button)
        self.reset = Gtk.Button(label='Reset points', css_classes=['flat'])
        self.reset.connect('clicked', lambda _: self.clear_points())
        controls.append(self.reset)
        body.append(controls)
        self.xyz_grid = Gtk.Grid(column_spacing=5, row_spacing=6)
        for column, header in enumerate(('mm', 'A', 'B', 'Δ')):
            for row, axis in enumerate(('', 'X', 'Y', 'Z')):
                cell = label(header if row == 0 else axis if column == 0 else '')
                if column:
                    cell.set_xalign(1)
                    cell.set_hexpand(True)
                if column == 3:
                    cell.add_css_class('heading')
                if column and row:
                    cell.set_selectable(True)
                self.xyz_grid.attach(cell, column, row, 1, 1)
        self.pose_text = label()
        self.pose_text.add_css_class('muted')
        self.xyz_grid.attach(self.pose_text, 0, 4, 4, 1)
        body.append(self.xyz_grid)
        self.axis_list = Gtk.Grid(row_spacing=5, column_spacing=6, column_homogeneous=True)
        body.append(self.axis_list)
        self.pick_hint = label()
        self.pick_hint.add_css_class('muted')
        body.append(self.pick_hint)
        self.measure_text = label()
        self.measure_text.set_selectable(True)
        self.measure_text.add_css_class('measurement')
        details(body, 'Measurement details', self.measure_text)
        nominal = Gtk.Button(label='Use nominal pose')
        nominal.connect('clicked', lambda _: self.nominal())
        body.append(nominal)
        details(body, 'Measurement accuracy & pose',
                'Surface points lie on preview facets. Six decimals indicate display precision. '
                'Use the nominal pose for flexible parts. On the canvas, press Enter to show the crosshair, '
                'move it with the arrow keys (Shift for one pixel) and press Enter to pick.')
        self.axes_button.connect('toggled', self.target_changed)
        self.clear_points()

    def populate_axes(self, rows):
        # The axis buttons remain in place when a hidden shaft is revealed.
        state = (self.revision, rows)
        if self.axis_state == state:
            return
        self.axis_state = state
        while (child := self.axis_list.get_first_child()):
            self.axis_list.remove(child)
        self.axis_buttons = {}
        self.axis_names = {}
        for i, (_, _, name) in enumerate(rows):
            part = self.app.design.parts[i]
            axis = nominal_dimensions(self.app.design, part).get('axis')
            if axis is None:
                continue
            title = ('Shaft axis' if axis == 'shaft' else 'Bore centre') + ' · ' + name
            self.axis_names[i] = title
            button = Gtk.Button(label=title, hexpand=True)
            button.get_child().set_wrap(True)
            button.get_child().set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            button.connect('clicked', lambda _, index=i: self.take_axis(index))
            position = len(self.axis_buttons)
            self.axis_list.attach(button, position % 2, position // 2, 1, 1)
            self.axis_buttons[i] = button
        self.targets.set_visible(bool(self.axis_buttons))
        if not self.axis_buttons:
            self.surface_button.set_active(True)

    def target_changed(self, *_):
        self.clear_points()
        if not self.axes_button.get_active():
            self.leave_axes()

    def leave_axes(self):
        if self.axis_view is None:
            return
        support, isolated = self.axis_view
        self.axis_view = None
        self.app.canvas.isolated_indices = isolated
        self.app.view_options['support'].set_active(support)
        self.app.canvas.queue_render()
        self.display_changed()

    def warning(self, message):
        self.pick_warning.set_text(message)
        self.pick_warning.set_visible(True)

    def take_axis(self, index):
        if (not self.current() or self.app.busy or not self.window or not self.measure.get_active()
                or not self.axes_button.get_active()):
            return
        c = self.app.canvas
        if c.motion_playing:
            c.motion_phase = c.rendered_phase
            c.set_motion_playing(False)
        if c.section or c.exploded or c.tooth_detail is not None:
            self.clear_points()
            self.warning('Use the assembled view without section or explosion to measure axes.')
            return
        if index not in self.axis_buttons or (q := fixed_axis_point(c, index)) is None:
            self.warning('Choose a listed shaft or circular bore.')
            return
        if index not in self.visible_indices():
            if self.axis_view is None:
                self.axis_view = (c.show_support, c.isolated_indices)
            if c.isolated_indices is not None:
                c.isolated_indices = tuple(sorted(set(c.isolated_indices) | {index}))
            if self.app.design.parts[index].role == 'support':
                self.app.view_options['support'].set_active(True)
            c.queue_render()
            self.display_changed()
        if index in self.visible_indices():
            self.record(index, q)

    def empty_bore(self, x, y):
        """Snap through empty space only near one visible bore opening."""
        c = self.app.canvas
        candidates = []
        for index in self.visible_indices():
            if index not in self.axis_buttons:
                continue
            part = self.app.design.parts[index]
            if nominal_dimensions(self.app.design, part).get('axis') != 'bore' or fixed_axis_point(c, index) is None:
                continue
            for z in (part.z, part.z + part.width):
                u, v = geometry.project((*part.center, z), c.camera_center, c.camera_radius, c.zoom,
                                        c.yaw, c.tilt, c.get_width(), c.get_height(), c.roll)
                if hypot(x-u, y-v) <= 9:
                    candidates.append(index)
                    break
        return candidates[0] if len(candidates) == 1 else None

    def clear_points(self):
        self.points=[];self.pose=None;self.cursor=None;self.markers.queue_draw()
        if self.window:
            self.empty_reading()
            self.xyz_button.set_active(False)
            self.update_reading()

    def empty_reading(self):
        self.measure_text._ratiolab_label_localizer = None
        self.measure_text.set_text('No measurement · choose two axes or bore centres' if self.axes_button.get_active()
                                   else 'No measurement · click two visible surface points in Measure mode')

    def record(self, index, q):
        if len(self.points) == 2:
            self.points = []
        self.points.append((index, tuple(q)))
        self.pose = self.pose_key()
        self.update_reading()
        self.markers.queue_draw()

    def update_reading(self):
        count = len(self.points)
        self.pick_warning.set_visible(False)
        axial = self.axes_button.get_active()
        self.axis_list.set_visible(axial)
        self.pick_hint.set_text(
            'Choose a body or bore centre on the model or in the list. Parallel axes are measured at Z = 0. Hidden shafts are shown temporarily.'
            if axial else 'Pick two points on visible surfaces. You can rotate and zoom between picks. The first pick pauses motion.')
        self.reset.set_sensitive(bool(count))
        self.xyz_button.set_sensitive(bool(count))
        self.xyz_grid.set_visible(bool(count) and self.xyz_button.get_active())
        if count < 2:
            self.distance_label.remove_css_class('result-small')
            self.distance_label.set_text((('Choose the first axis', 'Choose the second axis') if axial else
                                          ('Pick the first point on the model', 'Pick the second point'))[count])
        names = ('First axis', 'Second axis') if axial else ('First point', 'Second point')
        for j, field in enumerate(self.endpoints):
            if j < count:
                index = self.points[j][0]
                field.set_text(self.axis_names[index] if axial else component_title(self.app.design.parts[index]))
                field.remove_css_class('muted')
            else:
                field.set_text(names[j])
                field.add_css_class('muted')
        for index, button in self.axis_buttons.items():
            if any(index == i for i, _ in self.points):
                button.add_css_class('suggested-action')
            else:
                button.remove_css_class('suggested-action')
        if not count:
            return
        points = tuple(f'{"AB"[j]} · {i+1:03d} {self.app.design.parts[i].name} · XYZ {self.xyz(p)}'
                       for j, (i, p) in enumerate(self.points))
        columns = [q for _, q in self.points]
        distance = delta_xyz = None
        if count == 2:
            a, b = columns
            distance = f'{geometry.distance(a, b):.6f}'
            self.distance_label.set_text(('Centre distance' if axial else 'A–B') + f' · {distance} mm')
            self.distance_label.add_css_class('result-small')
            delta = tuple(y-x for x, y in zip(a, b))
            columns.append(delta)
            delta_xyz = self.xyz(delta)
        for column in range(1, 4):
            for row in range(1, 4):
                value = f'{columns[column-1][row-1]:.6f}' if column <= len(columns) else ''
                self.xyz_grid.get_child_at(column, row).set_text(value)
        c = self.app.canvas
        phase = c.inspection_phase if c.inspection_phase is not None else c.motion_phase
        pose = ('Parallel axes · Z = 0' if axial else 'Displayed exploded pose' if c.exploded else
                'Displayed motion / inspection pose' if c.display_motion_plan else 'Nominal assembly pose')
        degrees = f'{phase*180/pi:.6g}'
        self.pose_text.set_text(f'Phase {degrees}°' + (' · Δ = B − A' if count == 2 else ''))
        _set_caption(self.measure_text, _reading, points, axial, distance, delta_xyz, pose, degrees)

    def cursor_key(self, controller, keyval, keycode, state):
        if not self.window or not self.window.get_mapped() or not self.measure.get_active():
            return False
        c = self.app.canvas
        width = max(1, c.get_width() - getattr(c, 'inspector_inset', 0))
        height = max(1, c.get_height())
        arrows = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.cursor:
                xy = self.cursor
                self.clicked(c, *xy)
                self.cursor = xy
            else:
                self.cursor = width/2, height/2
        elif self.cursor and keyval in arrows:
            step = 1 if state & Gdk.ModifierType.SHIFT_MASK else 7
            self.cursor = tuple(max(1, min(size-1, position + direction*step))
                                for position, direction, size in zip(self.cursor, arrows[keyval], (width, height)))
        elif self.cursor and keyval == Gdk.KEY_Escape:
            self.cursor = None
        else:
            return False
        self.markers.queue_draw()
        return True

    def pose_key(self):
        c=self.app.canvas
        return (c.motion_enabled,c.inspection_phase if c.inspection_phase is not None else c.motion_phase,c.exploded,c.section,c.motion_playing)

    def display_changed(self,*_):
        # View filters may legitimately rebuild the scene without replacing the
        # bound design. A set_design handoff must be checked by refreshed().
        if self.design is not None and self.app.canvas.design is self.design:self.scene=self.app.canvas.scene
        # Only retain surfaces for the current continuous placement, rather
        # than accumulating a full mesh for each slider stop.
        if self.cache and next(iter(self.cache))[1]!=self.app.canvas.exploded:self.cache={}
        visible=self.visible_indices()
        if self.points and (self.pose_key()!=self.pose or any(index not in visible for index,_ in self.points)):self.clear_points()
        # Explosion and phase do not change the nominal bounds or list labels.
        # Rebuilding those surfaces for every slider event defeats the cached
        # GPU scene, especially with several large components selected.
        state=(visible,self.selected,self.saved_filters is not None,self.revision)
        if state!=getattr(self,'display_list_state',None):
            self.display_list_state=state;self.populate();self.update()
        self.markers.queue_draw()

    def inspection_changed(self,*_):
        if self.app.canvas.inspection_phase is not None:self.restore()
        self.display_changed()

    def clicked(self,canvas,x,y,multiple=False):
        if not self.current() or self.app.busy or canvas.tooth_detail is not None:return
        self.cursor = None
        self.markers.queue_draw()
        if canvas.motion_playing:
            canvas.motion_phase=canvas.rendered_phase;canvas.set_motion_playing(False)
        plan=canvas.display_motion_plan
        if plan and (plan.flex or plan.warps):
            self.summary.set_text('Animated flex/warp surface picking unavailable · Components → Use nominal pose')
            if self.window:
                self.measure_text.set_text(self.summary.get_text())
                self.warning(self.summary.get_text())
            return
        if not canvas.scene:return
        phase=canvas.inspection_phase if canvas.inspection_phase is not None else canvas.motion_phase
        surfaces=[]
        try:
            from rust_surfaces import surface
            offsets = {part.source_index: part.explosion for part in canvas.scene.parts}
            scale = canvas.explosion_scale
            for index in self.visible_indices():
                key=(index,canvas.exploded)
                if key not in self.cache:
                    shift = tuple(v*scale for v in offsets[index])
                    shown = geometry.displayed_part(self.app.design, index, shift=shift)
                    self.cache[key] = surface(shown)
                matrix = plan.matrix(index,phase) if plan else None
                surfaces.append((index,self.cache[key],matrix))
            s=canvas.scene
            origin,direction=geometry.ray(x,y,canvas.camera_center,canvas.camera_radius,canvas.zoom,canvas.yaw,canvas.tilt,canvas.get_width(),canvas.get_height(),canvas.roll)
            hit=geometry.pick_displayed(origin,direction,surfaces,s.center[1] if canvas.section else None,max_distance=8*s.radius)
        except (ValueError,ArithmeticError) as error:
            self.summary.set_text(f'Surface inspection unavailable: {error}');return
        measuring=self.window and self.measure.get_active()
        if measuring and self.axes_button.get_active():
            self.take_axis(hit[0] if hit else self.empty_bore(x, y))
            return
        if not hit:
            if measuring:self.warning('No surface at this point. Try a visible component face.')
            elif not multiple:self.select(())
            return
        index,q,t=hit
        ui = getattr(self.app, 'stage_ui', None)
        if ui and ui.overview and not measuring and not multiple:
            ui.select(canvas.design.analysis['stage_chain']['part_to_stage'][index])
            return
        if measuring:
            self.record(index, q)
        else:
            indices=set(self.selected) if multiple else set()
            if multiple and index in indices:indices.remove(index)
            else:indices.add(index)
            self.select(indices)

    def draw(self,area,cr,width,height):
        c=self.app.canvas
        if not c.scene or c.tooth_detail is not None:return
        coords=[geometry.project(q,c.camera_center,c.camera_radius,c.zoom,c.yaw,c.tilt,width,height,c.roll) for _,q in self.points]
        def stroke():
            cr.set_source_rgb(.035,.045,.06);cr.set_line_width(6);cr.stroke_preserve()
            cr.set_source_rgb(1,.92,.22);cr.set_line_width(2);cr.stroke()
        if self.cursor and self.window and self.window.get_mapped():
            x, y = self.cursor
            cr.move_to(x-12, y);cr.line_to(x+12, y)
            cr.move_to(x, y-12);cr.line_to(x, y+12);stroke()
        if len(coords)==2:cr.move_to(*coords[0]);cr.line_to(*coords[1]);stroke()
        for j,(x,y) in enumerate(coords):
            cr.arc(x,y,5,0,2*pi);stroke()
            cr.move_to(x+9,y-9);cr.set_font_size(16);cr.text_path('AB'[j])
            cr.set_source_rgb(.035,.045,.06);cr.set_line_width(4);cr.stroke_preserve()
            cr.set_source_rgb(1,.96,.5);cr.fill()

    def capture_export_preview(self, indices=None):
        """Capture exactly the export scope without changing the user's view state."""
        from preview3d import build_scene
        canvas=self.app.canvas
        # Do not emit view/motion signals: temporary export state must not clear
        # measurements, selection, tooth detail or the current camera session.
        keys=('scene','isolated_indices','motion_enabled','motion_phase','inspection_phase',
              'inspection_indices','exploded','section','tooth_detail','selected_indices','phase_marks',
              'stage_focus','stage_highlight','stage_bounds','stage_preview')
        saved={key:getattr(canvas,key) for key in keys}
        try:
            canvas.scene=build_scene(self.app.design,True,True,frame_explosion=True)
            canvas.stage_focus = canvas.stage_highlight = canvas.stage_bounds = canvas.stage_preview = None
            canvas.isolated_indices=indices
            canvas.motion_enabled=False;canvas.motion_phase=0.;canvas.inspection_phase=None
            canvas.inspection_indices=();canvas.selected_indices=();canvas.exploded=0.;canvas.section=False
            canvas.tooth_detail=None;canvas.dirty=True
            canvas.phase_marks='none'
            captured=[]
            canvas.capture_png(lambda data,error:captured.append((data,error)))
            if not captured:
                canvas.capture_callback=None
                raise RuntimeError('Preview is not ready. Try exporting again.')
            if captured[0][1]:raise RuntimeError(str(captured[0][1]))
            return captured[0][0]
        finally:
            for key,value in saved.items():setattr(canvas,key,value)
            canvas.dirty=True;canvas.queue_render()

    def export_with_preview(self, work, indices=None):
        """Capture on GTK's thread once the viewport has an allocation."""
        app = self.app
        canvas = app.canvas
        if canvas.get_width() > 0 and canvas.get_height() > 0:
            png = self.capture_export_preview(indices)
            app.background(lambda: work(png), export_job=True)
            return

        token = app.document.token
        design = app.design
        captured = Event()
        png = error = None

        def capture_when_allocated():
            nonlocal png, error
            if captured.is_set():
                return GLib.SOURCE_REMOVE
            try:
                if not self.alive or not app.project_alive or app.document.token != token or app.design is not design:
                    raise RuntimeError('The model changed before the preview could be captured.')
                if canvas.failure:
                    raise RuntimeError('3D preview unavailable')
                if canvas.get_width() <= 0 or canvas.get_height() <= 0:
                    return GLib.SOURCE_CONTINUE
                png = self.capture_export_preview(indices)
            except Exception as failure:
                error = failure
            captured.set()
            return GLib.SOURCE_REMOVE

        def wait_for_preview():
            if not captured.wait(30):
                captured.set()
                raise RuntimeError('Preview capture timed out. Try exporting again.')
            if error is not None:
                raise error
            return work(png)

        canvas.queue_render()
        GLib.timeout_add(16, capture_when_allocated)
        app.background(wait_for_preview, export_job=True)

    def export(self,kind,*,phase_marks='none'):
        app=self.app
        if app.busy or not self.current() or not self.selected:return
        token=self.revision;snapshot=deepcopy(self.snapshot);indices=self.selected
        # Refresh is allowed to reconcile normalization, but cannot substitute a
        # new document or silently reuse old indices after an edit.
        if not app.refresh() or not self.current() or self.revision!=token or not equivalent(snapshot,app.project_snapshot()):
            app.export_feedback.failed('The selected components changed. Select current components before exporting.');return
        if not self.current() or self.revision!=token:return
        design=deepcopy(app.design);config=deepcopy(app.config())
        target=Path(app.output_dir).absolute()/f'{design.family}-{datetime.now():%Y%m%d-%H%M%S-%f}.selected-{kind}'
        def work(png=None):
            folder=selected_export.export(design,indices,kind,target,config,png,token,phase_marks=phase_marks)
            message = (f'Selected components only · 1 source position · nominal mm · {folder}' if len(indices) == 1 else
                       f'Selected components only · {len(indices)} source positions · nominal mm · {folder}')
            return ExportResult('Selected '+{'step':'STEP','stl':'STL','profiles':'SVG / DXF profiles','package':'package'}[kind],
                                (folder,),message)
        if kind=='package':
            try:self.export_with_preview(work,indices)
            except Exception as error:
                app.status_text(str(error));app.export_feedback.failed(str(error))
        else:app.background(work,export_job=True)
    def view_teeth(self):
        if not self.current() or len(self.selected)!=1 or self.app.busy:return
        self.app.tooth_tips.focus_component(self.selected[0])
