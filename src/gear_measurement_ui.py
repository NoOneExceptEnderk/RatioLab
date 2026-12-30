# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Revision-bound tooth measurements and explicit transfers to inspection sheets."""
from copy import deepcopy
from datetime import datetime
import json
import re
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Pango
from gear_measurement import default_gauge, measurement_query, measurement_query_text, export_measurement
from measurement_diagram import ContactDiagram
from project_document import equivalent
from workspace_tools import actions, details
from gui_workflow import (choice_dropdown, bind_numeric_entry, numeric_value, numeric_is_automatic,
                          numeric_snapshot_text, set_numeric_value)
from ui_language import translate


GAUGE_LIMITS = {
    'no_solution': 'No contact solution on the useful involute for this gauge diameter.',
    'no_seating': 'The gauge cannot seat symmetrically on both flanks.',
    'reverse_contact': 'The gauge would touch the reverse involute outside the generated profile.',
    'root_or_fillet_contact': 'The gauge touches the root or fillet outside the useful involute.',
    'beyond_tip': 'Gauge contact is beyond the tooth tip.',
    'root_intersection': 'The gauge intersects the root circle and cannot seat on both flanks.',
    'hidden_gauge': 'The gauge may not clear the tip circle for jaw access. This check is conservative.',
    'gauge_overlap': 'The two gauges touch or overlap.',
}


def caption(text='', *, style=None, right=False):
    return Gtk.Label(label=text, xalign=1 if right else 0, wrap=True,
                     wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=[style] if style else [])


def strip(model, labels):
    """Linked choices for a short list; the native selection remains authoritative."""
    box = Gtk.Box(homogeneous=True, css_classes=['linked', 'viewbar'])
    buttons = []
    for i, text in enumerate(labels):
        button = Gtk.ToggleButton(label=text, hexpand=True)
        button.get_child().set_wrap(True)
        button.get_child().set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if buttons:
            button.set_group(buttons[0])
        button.connect('toggled', lambda b, index=i: model.set_selected(index) if b.get_active() else None)
        buttons.append(button)
        box.append(button)

    def update(*_):
        index = model.get_selected()
        if index < len(buttons):
            buttons[index].set_active(True)
    model.connect('notify::selected', update)
    update()
    return box


class Controller:
    def __init__(self, app, container):
        self.app = app
        self.window = self.snapshot = self.revision = self.design = self.result = None
        self.reading = self.sketch = None
        self.previous_selection = None
        self.indices = []
        self.waiting_for_parts = False
        self.syncing = False
        self.alive = True
        self.summary = Gtk.Label(label='Theoretical balls / rollers on external or internal spur profiles')
        self.button = Gtk.Button(label='Gear metrology…')
        self.button.connect('clicked', lambda _: self.open())
        container.register('gear_measurement', self)
        app.win.connect('unrealize', lambda *_: self.close())

    def current(self):
        app = self.app
        return (self.alive and getattr(app, 'project_alive', False) and
                self.revision is not None and app.document.token == self.revision and
                app.design is self.design and not app.pending and not app.busy and
                not getattr(app, '_geometry_waiting', False) and
                equivalent(app.project_snapshot(), self.snapshot))

    def invalidate(self, message='Document changed · run a new measurement'):
        self.result = self.reading = self.sketch = None
        self.snapshot = self.revision = self.design = None
        if self.window:
            self.request_changed(message)
            self.run_button.set_sensitive(False)
            self.component_summary.set_text('No current component')
            self.span_summary.set_text('')
            self.parts.set_sensitive(False)
            self.adjust.set_sensitive(False)

    def changed(self, snapshot):
        if self.snapshot is not None and not equivalent(snapshot, self.snapshot):
            self.invalidate('Parameters changed · measurement cleared, including incomplete edits')

    def refreshed(self, design):
        if not hasattr(self.app, 'document'):
            return
        snapshot = self.app.project_snapshot()
        if self.revision != self.app.document.token or not equivalent(snapshot, self.snapshot):
            self.invalidate()
        self.snapshot = deepcopy(snapshot)
        self.revision = self.app.document.token
        self.design = design
        if self.window:
            self.populate()

    def close(self):
        self.alive = False
        self.invalidate('Measurement closed')
        if self.window:
            self.window.destroy()
            self.window = None

    def window_closed(self, *_):
        self.draft = (dict(key=self.draft_key(), part=self.selected_index(), diameter=numeric_snapshot_text(self.diameter),
                           gauge=self.gauge.get_selected(), span=self.spans.get_selected(), ready=self.reading is not None)
                      if self.current() else None)
        self.result = self.reading = self.sketch = None
        self.window = None
        if self.previous_selection is not None:
            design, identity, selected = self.previous_selection
            self.previous_selection = None
            if (self.current() and design is self.design and identity == self.app.document.token[0]
                    and self.app.components.selected == (self.selected_index(),)):
                self.app.components.select(selected)
        return False

    def draft_key(self):
        return (self.app.document.token[0], self.app.family,
                deepcopy(self.app.design.values) if self.app.design else None,
                deepcopy(self.app.design.stages) if self.app.design else None)

    def open(self):
        selected = getattr(self.app.components, 'selected', ())
        preferred = selected[0] if len(selected) == 1 else None
        if not self.window or self.app.tools.active != 'gear_measurement':
            self.previous_selection = (self.app.design, self.app.document.token[0], selected)
        if self.window:
            if preferred in self.indices:
                self.parts.set_selected(self.indices.index(preferred))
            self.window.present()
            if self.current() and self.selected_index() is not None:
                self.select_component()
                if self.result is None and (self.method == 'span' or numeric_is_automatic(self.diameter)):
                    self.calculate()
            return
        self.window = self.app.tools.panel('gear_measurement')
        self.window.connect('close-request', self.window_closed)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      margin_start=12, margin_end=12, margin_top=9, margin_bottom=12)
        self.window.set_child(box)
        self.illustration = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True, vexpand=True,
                                    margin_top=12, margin_bottom=12, margin_start=10, margin_end=10)
        title = Gtk.Box(spacing=8)
        title.append(caption('Contact diagram', style='step-title'))
        scale = caption('Not to scale', style='muted', right=True)
        scale.set_hexpand(True)
        title.append(scale)
        self.illustration.append(title)
        self.diagram = Gtk.DrawingArea(hexpand=True, vexpand=True, content_width=260, content_height=142)
        self.diagram.set_draw_func(self.draw)
        self.illustration.append(self.diagram)
        self.diagram_note = caption()
        self.diagram_note.set_halign(Gtk.Align.CENTER)
        self.illustration.append(self.diagram_note)
        self.window.set_illustration(self.illustration)
        self.window.form.set_size_request(380, -1)
        self.parts = choice_dropdown([])
        box.append(self.parts)
        self.parts.connect('notify::selected', lambda *_: self.part_changed())
        self.component_summary = caption(style='muted')
        self.component_summary.set_selectable(True)
        box.append(self.component_summary)
        methods = ['Gauge balls', 'Rollers', 'Wildhaber']
        self.gauge = Gtk.SingleSelection.new(Gtk.StringList.new(methods))
        box.append(strip(self.gauge, methods))
        self.gauge.connect('notify::selected', lambda *_: self.method_changed())
        box.append(Gtk.Separator())
        self.result_summary = caption(right=True)
        self.result_summary.set_selectable(True)
        box.append(self.result_summary)
        box.append(Gtk.Separator())
        self.adjust = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(self.adjust)
        self.gauge_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        row = Gtk.Box(spacing=6)
        self.diameter_title = caption('Ball Ø · mm')
        self.diameter_title.set_hexpand(True)
        row.append(self.diameter_title)
        reset = Gtk.Button(label='Theoretical Ø', css_classes=['flat'])
        reset.connect('clicked', lambda _: self.default_diameter())
        row.append(reset)
        self.gauge_row.append(row)
        self.diameter = Gtk.Entry(hexpand=True, width_chars=9, input_purpose=Gtk.InputPurpose.NUMBER)
        bind_numeric_entry(self.diameter, low=0)
        self.diameter.connect('changed', lambda *_: self.request_changed() if self.method != 'span' else None)
        self.diameter.connect('activate', lambda *_: self.calculate())
        self.gauge_row.append(self.diameter)
        self.adjust.append(self.gauge_row)
        self.span_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, visible=False)
        span_title = Gtk.Box(spacing=6)
        teeth = caption('Teeth spanned · k')
        teeth.set_hexpand(True)
        span_title.append(teeth)
        self.recommended = Gtk.Button(css_classes=['flat'])
        self.recommended.connect('clicked', self.recommend_span)
        span_title.append(self.recommended)
        self.span_box.append(span_title)
        self.spans = choice_dropdown([])
        self.spans.connect('notify::selected', lambda *_: self.span_changed())
        self.span_box.append(self.spans)
        self.short_spans = strip(self.spans, [str(i+1) for i in range(6)])
        self.span_buttons = list(self.short_spans)
        self.span_box.append(self.short_spans)
        self.span_summary = caption()
        self.adjust.append(self.span_box)
        self.margins = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False)
        row = Gtk.Box(homogeneous=True, spacing=8)
        self.root_margin, self.tip_margin = caption(style='step-title'), caption(style='step-title')
        for name, value in [('Root margin', self.root_margin), ('Tip margin', self.tip_margin)]:
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['measurement'])
            item.append(caption(name, style='muted'))
            value.set_selectable(True)
            item.append(value)
            row.append(item)
        self.margins.append(row)
        self.contact_radius = caption()
        self.contact_radius.set_selectable(True)
        self.margins.append(self.contact_radius)
        self.interval = caption(style='muted')
        self.margins.append(self.interval)
        self.limits = caption(style='muted')
        details(self.margins, 'Measurement limits', self.limits)
        box.append(self.margins)
        self.report = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.report._ratiolab_localize_report = True
        scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True, min_content_height=170)
        scroll.set_child(self.report)
        self.report_details = Gtk.Expander(label='Full report')
        self.report_details.set_child(scroll)
        self.report_details.set_visible(False)
        box.append(self.report_details)
        buttons = actions(box)
        self.transfer_button = Gtk.Button(label='Add to sheet…', css_classes=['primary'])
        self.transfer_button.connect('clicked', lambda _: self.to_sheet())
        buttons.append(self.transfer_button)
        self.run_button = Gtk.Button(label='Calculate')
        self.run_button.connect('clicked', lambda _: self.calculate())
        buttons.append(self.run_button)
        self.save_button = Gtk.Button(label='TXT + JSON', tooltip_text='Export report · TXT + JSON')
        self.save_button.connect('clicked', lambda _: self.export())
        buttons.append(self.save_button)
        self.window.pin(buttons)
        self.save_button.set_sensitive(False)
        self.transfer_button.set_sensitive(False)
        self.populate()
        if preferred in self.indices:
            self.parts.set_selected(self.indices.index(preferred))
        draft = getattr(self, 'draft', None)
        if draft and draft['key'] == self.draft_key() and draft['part'] in self.indices and preferred in (None, draft['part']):
            self.parts.set_selected(self.indices.index(draft['part']))
            if draft['diameter'] != numeric_snapshot_text(self.diameter):
                self.diameter.set_text(draft['diameter'])
            self.gauge.set_selected(draft['gauge'])
            self.spans.set_selected(draft['span'])
            if draft['ready']:
                self.calculate()
        self.select_component()
        self.window.present()

    def background_finished(self):
        # A first open or a new part needs fresh controls. A span change on
        # the same part instead waits for the user's explicit Calculate.
        if not self.window or not self.waiting_for_parts or not self.current():
            return
        preferred = self.selected_index()
        if preferred is None and len(self.app.components.selected) == 1:
            preferred, = self.app.components.selected
        self.populate(preferred=preferred)
        if self.app.tools.active == 'gear_measurement':
            self.select_component()

    def populate(self, *, preferred=None):
        self.waiting_for_parts = self.app.busy
        self.syncing = True
        previous = self.selected_index() if preferred is None else None
        self.indices = []
        if self.current():
            self.indices = [i for i, p in enumerate(self.design.parts)
                            if 'measurement_geometry' in p.profile_metadata.get('tooth_profile', {})]
        from components_ui import component_title
        self.parts.set_model(Gtk.StringList.new([f'{i+1:03d} · {component_title(self.design.parts[i])}' for i in self.indices]))
        if preferred in self.indices:
            self.parts.set_selected(self.indices.index(preferred))
        elif previous in self.indices:
            self.parts.set_selected(self.indices.index(previous))
        self.parts.set_sensitive(bool(self.indices))
        self.syncing = False
        self.update_component(preserve=previous in self.indices)
        if not self.indices:
            reason = ('Operation in progress… please wait.' if self.waiting_for_parts else
                      'Requires a generated external or internal spur involute component.' if self.current()
                      else 'Generate a valid model first.')
            self.request_changed(reason)
        elif previous not in self.indices:
            self.default_diameter()
        elif self.result is None and numeric_is_automatic(self.diameter):
            # The same source index can now describe a different tooth profile.
            # Refresh only the exact automatic input, leaving the report invalid.
            self.default_diameter(calculate=False)

    def selected_index(self):
        selected = self.parts.get_selected()
        return self.indices[selected] if selected < len(self.indices) else None

    def part_changed(self):
        if self.syncing:
            return
        if self.app.busy:
            self.waiting_for_parts = True
            self.request_changed('Operation in progress… please wait.')
            self.component_summary.set_text('')
            self.adjust.set_sensitive(False)
            self.run_button.set_sensitive(False)
            return
        self.select_component()
        self.update_component()
        self.default_diameter()

    def select_component(self):
        index = self.selected_index()
        if index is not None and self.current() and self.app.components.current():
            if self.app.components.selected != (index,):
                self.app.components.select((index,))
            self.sync_transfer()

    def sync_transfer(self):
        if self.window:
            self.transfer_button.set_sensitive(self.reading is not None and
                                               self.app.components.selected == (self.selected_index(),) and
                                               self.report_current())

    @property
    def method(self):
        return ('ball', 'roller', 'span')[self.gauge.get_selected()]

    def update_component(self, preserve=False):
        index = self.selected_index()
        from tool_capabilities import gauge_components
        supported = self.current() and index in gauge_components(self.design)
        self.run_button.set_sensitive(supported)
        self.adjust.set_sensitive(supported)
        if not supported:
            self.result_summary.set_text('Requires a generated external or internal spur involute component.')
        profile = self.design.parts[index].profile_metadata['tooth_profile'] if index is not None and self.current() else {}
        g = profile.get('measurement_geometry', {})
        self.component_summary.set_text(f"{g['teeth']} teeth · reference Ø {2*g['reference_radius_mm']:.6g} mm" if g else 'No current component')
        span = profile.get('wildhaber_span', {})
        previous = self.spans.get_selected()
        self.syncing = True
        self.span_rows = span.get('usable_spans', []) if supported else []
        self.spans.set_model(Gtk.StringList.new([str(row['k']) for row in self.span_rows]))
        self.recommended_index = next((i for i, row in enumerate(self.span_rows) if row['k'] == span.get('recommended_k')), 0)
        self.recommended.set_label(f"Recommended · {span.get('recommended_k', '—')}")
        self.spans.set_selected(previous if preserve and previous < len(self.span_rows) else self.recommended_index)
        self.spans.set_sensitive(bool(self.span_rows))
        short = len(self.span_rows) <= len(self.span_buttons)
        self.short_spans.set_visible(short)
        self.spans.set_visible(not short)
        for i, button in enumerate(self.span_buttons):
            button.set_visible(i < len(self.span_rows))
            if i < len(self.span_rows):
                button.set_label(str(self.span_rows[i]['k']))
        self.span_box.set_visible(self.method == 'span' and bool(self.span_rows))
        self.syncing = False

    def method_changed(self):
        span = self.method == 'span'
        self.gauge_row.set_visible(not span)
        self.span_box.set_visible(span and bool(self.span_rows))
        self.diameter_title.set_text('Roller Ø · mm' if self.method == 'roller' else 'Ball Ø · mm')
        self.request_changed()
        if self.current() and self.selected_index() is not None:
            if span:
                self.spans.set_selected(self.recommended_index)
                self.span_changed()
            elif numeric_is_automatic(self.diameter):
                self.calculate()

    def recommend_span(self, *_):
        if self.spans.get_selected() == self.recommended_index:
            self.span_changed()
        else:
            self.spans.set_selected(self.recommended_index)

    def span_changed(self):
        if self.syncing or self.method != 'span':
            return
        self.request_changed()
        if not self.current():
            return
        index = self.spans.get_selected()
        if self.selected_index() is None or index >= len(self.span_rows):
            self.request_changed('Wildhaber requires a usable external spur span. Try balls or rollers.')
            return
        part = self.design.parts[self.selected_index()]
        profile = part.profile_metadata['tooth_profile']
        # A span is independent of the last diameter field, even an incomplete
        # one. Use the generated reference query as report context only.
        self.result = dict(format='ratiolab-gauge-measurement/1', family=self.design.family,
                           source_position=self.selected_index()+1, part=part.name, revision=self.revision,
                           parameters=deepcopy(self.design.values), geometry=profile['measurement_geometry'],
                           span=profile['wildhaber_span'], tooth_thickness=profile.get('tooth_thickness', {}),
                           result=profile['over_gauges'])
        self.show_reading(self.span_rows[index])

    def default_diameter(self, *, calculate=True):
        if self.syncing:
            return
        index = self.selected_index()
        self.diameter.set_text('')
        if index is not None and self.current():
            profile = self.design.parts[index].profile_metadata['tooth_profile']
            result = default_gauge(profile['measurement_geometry'])
            if result['status'] == 'ok':
                set_numeric_value(self.diameter, result['gauge_diameter_mm'])
            if result['status'] == 'ok' or self.method == 'span':
                if calculate:
                    self.calculate()
            else:
                self.request_changed(GAUGE_LIMITS.get(result['status'], result['reason']))
        else:
            self.request_changed()

    def request_changed(self, message='Gauge request changed · click Calculate'):
        if self.syncing or not self.window:
            return
        self.result = self.reading = self.sketch = None
        self.symbol = self.value = None
        self.report_text = ''
        self.report.get_buffer().set_text('')
        # A span selected during a background operation needs an explicit
        # retry, even though a completed span normally hides Calculate.
        self.run_button.set_visible(self.method != 'span' or bool(self.span_rows))
        self.save_button.set_sensitive(False)
        self.transfer_button.set_sensitive(False)
        self.margins.set_visible(False)
        self.report_details.set_visible(False)
        self.result_summary.remove_css_class('result-number')
        self.result_summary.set_text(message)
        self.diagram.set_visible(False)
        self.diagram_note.set_text(message)
        self.diagram_note.set_vexpand(True)
        self.span_summary.set_text('')

    def gauge_diameter(self):
        if not re.fullmatch(r'[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+-]?\d+)?', self.diameter.get_text().strip()):
            raise ValueError('Enter a complete positive finite gauge diameter.')
        diameter = numeric_value(self.diameter)
        if diameter <= 0:
            raise ValueError('Enter a complete positive finite gauge diameter.')
        return diameter

    def calculate(self):
        if self.app.busy:
            self.request_changed()
            return
        if not self.current() or self.selected_index() is None:
            self.invalidate('Current parameters are unavailable or changed · regenerate the model first')
            return
        if self.method == 'span':
            self.span_changed()
            return
        self.request_changed()
        try:
            query = measurement_query(self.design, self.selected_index(), self.gauge_diameter(), self.method, self.revision)
        except ValueError as error:
            self.request_changed('Invalid measurement: '+str(error))
            self.report.get_buffer().set_text(str(error))
            return
        self.result = query
        r = query['result']
        if r['status'] != 'ok':
            self.result_summary.set_text(GAUGE_LIMITS.get(r['status'], r['reason']))
            self.diagram_note.set_text('No contact diagram available.')
            self.show_report(measurement_query_text(query))
            return
        self.show_reading(r)

    def show_reading(self, reading):
        # A geometry edit clears the workspace selection. Rebind the visible
        # measurement on a new reading without taking over another tool's part.
        if self.app.tools.active == 'gear_measurement' and not self.app.components.selected:
            self.select_component()
        self.reading = reading
        geometry = self.result['geometry']
        span = self.method == 'span'
        self.run_button.set_visible(not span)
        self.symbol = f"W{reading['k']}" if span else 'M'
        self.value = reading['span_mm' if span else 'dimension_mm']
        self.result_summary.set_text(f'{self.symbol}   {self.value:.6f} mm')
        self.result_summary.add_css_class('result-number')
        self.root_margin.set_text(f"{reading['root_margin_mm']:.6f} mm")
        self.tip_margin.set_text(f"{reading['tip_margin_mm']:.6f} mm")
        self.contact_radius.set_text(f"Contact radius · {reading['contact_radius_mm']:.6f} mm")
        self.interval.set_text(('Internal dimension between gauges.\n' if geometry['internal'] else '') +
            f"Useful involute: R {geometry['involute_start_radius_mm']:.6f} – {geometry['involute_end_radius_mm']:.6f} mm.")
        contact = {'ball': 'Each ball touches each flank at one point.',
                   'roller': 'Each roller touches each flank along an axial line.',
                   'span': 'Symmetric flat jaws touch the two end flanks of the span.'}[self.method]
        self.limits.set_text('\n'.join((contact,
            'Margins are radial distances to the limits of the useful involute.',
            'The recommended span places contact near the reference circle.' if span else
            'The theoretical diameter may differ from stock sizes. The clearance check is conservative.',
            'Check instrument access and usable length on the part. Theoretical dimensions without tolerances.')))
        self.margins.set_visible(True)
        part = self.design.parts[self.selected_index()]
        if part.outer and (not geometry['internal'] or part.holes):
            self.sketch = ContactDiagram(part, geometry, reading, self.method)
        self.diagram.set_visible(self.sketch is not None)
        self.diagram_note.set_vexpand(self.sketch is None)
        self.diagram_note.set_text(('Tooth profile · ' + {'ball': 'Gauge balls', 'roller': 'Rollers', 'span': 'Flat jaws'}[self.method])
                                   if self.sketch else 'No contact diagram available.')
        self.diagram.queue_draw()
        text = measurement_query_text(self.result)
        if span:
            head = (f"Wildhaber · W{reading['k']} = {self.value:.6f} mm\n"
                    f"Contact R {reading['contact_radius_mm']:.6f} mm · symmetric flat jaws\n"
                    f"Useful involute root/tip margins {reading['root_margin_mm']:.6f}/{reading['tip_margin_mm']:.6f} mm")
            self.span_summary.set_text(head)
            text = head + '\n\n' + text
        self.show_report(text)
        self.sync_transfer()

    def show_report(self, text):
        # A completed query can explain a failed contact without yielding a
        # dimension suitable for an inspection sheet.
        self.report_text = text
        self.report.get_buffer().set_text(text)
        self.report_details.set_visible(True)
        self.save_button.set_sensitive(self.report_current())

    def refresh_language(self, code):
        # draw() reads the current application language. A translation can
        # leave the drawing area's allocation unchanged, so invalidate it.
        if self.sketch is not None:
            self.diagram.queue_draw()

    def draw(self, area, cr, width, height):
        if self.sketch and width and height:
            self.sketch.draw(cr, width, height, self.app.language.language)

    def report_current(self):
        """Check the live controls even if GTK has not delivered their notifications."""
        data = self.result
        if not self.window or data is None or not self.current() or data['revision'] != self.revision:
            return False
        index = self.selected_index()
        if index is None or data['source_position'] != index+1 or data['part'] != self.design.parts[index].name:
            return False
        if self.method == 'span':
            position = self.spans.get_selected()
            return position < len(self.span_rows) and self.reading == self.span_rows[position]
        # A span also contains a reference ball query, never a ball reading.
        gauge = data['result']
        expected = gauge if gauge['status'] == 'ok' else None
        if self.reading is not expected or gauge['gauge_type'] != self.method:
            return False
        try:
            return self.gauge_diameter() == gauge['gauge_diameter_mm']
        except ValueError:
            return False

    def check_report(self):
        if self.report_current():
            return True
        if self.result is not None:
            self.request_changed()
        return False

    def to_sheet(self):
        from component_sheets_ui import GAUGE_PREFIX, open_editor
        reading, data, index, method = self.reading, self.result, self.selected_index(), self.method

        def current():
            return (data is self.result and reading is self.reading and self.check_report() and
                    reading is not None and self.app.components.selected == (index,))
        if not current():
            return None
        language = self.app.language.language
        if method == 'span':
            size = reading['k']
            setup = translate(f'Wildhaber · symmetric flat jaws; k = {size}', language)
            name = f'Wildhaber W{size}'
        else:
            size = str(reading['gauge_diameter_mm']).removesuffix('.0')
            name = 'Rollers' if method == 'roller' else 'Balls'
            side = 'between gauges' if data['geometry']['internal'] else 'over gauges'
            setup = translate(f'{name} Ø {size} mm · {side}', language)
            name = f'M · {setup}'
        row = dict(id=f'{GAUGE_PREFIX}{method}:{size}', label=name, nominal=f'{self.value:.6f}', unit='mm',
                   method=setup, lower='', upper='', instrument='', datum='')
        return open_editor(self.app, index, transfer=row, transfer_current=current)

    def export(self):
        if not self.check_report():
            return
        target = self.app.output_dir/f'gear-measurement-{datetime.now():%Y%m%d-%H%M%S-%f}'
        try:
            if self.method == 'span':
                # Preserve the shared JSON query schema with all usable spans.
                # The TXT identifies the selected one and its radial margins.
                from export_transaction import directory
                with directory(target) as staging:
                    (staging/'measurement.json').write_text(json.dumps(self.result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
                    (staging/'measurement.txt').write_text(self.report_text, encoding='utf-8')
            else:
                export_measurement(deepcopy(self.result), target)
        except (OSError, ValueError) as error:
            self.app.status_text('Measurement export failed: '+str(error))
            return
        self.app.status_text('Selected theoretical measurement · TXT + JSON · '+str(target))
