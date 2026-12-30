# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Indexed nominal results and model notes, with one verbatim export."""
from dataclasses import dataclass
from math import isfinite
import re

import bom
import engineering
from tool_capabilities import capabilities
from tool_documents import DocumentStatus, mounting, save_text, update_label
from ui_language import translate


@dataclass(frozen=True)
class Row:
    title: str
    value: str = ''
    detail: str = ''
    link: str = ''


@dataclass(frozen=True)
class Hit:
    chapter: int
    row: int
    field: str
    start: int
    end: int
    line: int
    occurrence: int
    line_total: int

    @property
    def location(self):
        # An extra match in the translation makes the ordinal ambiguous.
        return self.chapter, self.row, self.field, self.line, self.occurrence, self.line_total


CHAPTERS = ('Summary', 'Motion and torque', 'Toothing', 'Assumptions and limits', 'Full text')
LINKS = {'backlash': 'Open working backlash', 'gear_measurement': 'Open metrology',
         'interference': 'Open interference check', 'bom': 'Open bill of materials'}


def _chapter_data(design):
    return bom.presentation(design)['rows'], capabilities(design), engineering.geometry_warnings(design)


def chapters(design, language, original, *, data=None):
    results = design.analysis
    meshes = results.get('meshes', [])
    construction, available, warnings = data or _chapter_data(design)
    summary, motion, teeth, notes = [], [], [], []

    def tr(text):
        return translate(text, language)

    def number(x, places=6):
        value = f'{x:.{places}f}'.rstrip('0').rstrip('.')
        return value.replace('.', ',') if language == 'it' else value

    def add(rows, name, value, unit='', detail='', link='', precision=6):
        if isinstance(value, (int, float)) and isfinite(value):
            rows.append(Row(name, (number(value, precision) + ' ' + unit).rstrip(), detail, link))

    ratio = results.get('signed_ratio')
    if ratio is not None:
        detail = ('Opposite rotation about the reference axes.' if ratio < 0 else
                  'Same rotation direction about the reference axes.')
        if design.stages:
            detail = 'Signs refer to the local axes of each stage.'
        add(summary, tr('Actual ratio'), ratio, ': 1', tr(detail), precision=9)
    gauge = 'gear_measurement' if available['metrology']['available'] else ''
    contact_note = Row(tr('Inspection dimensions'), detail=tr(
        'Theoretical dimensions without tolerances. Check instrument access on the part.'), link=gauge)
    for i, mesh in enumerate(meshes, start=1):
        tag = f' · {i}' if len(meshes) > 1 else ''
        add(summary, tr('Centre distance') + tag, mesh.get('center_distance_mm'), 'mm',
            tr('Nominal distance between the two axes.'))
        add(summary, tr('Working backlash') + tag, mesh.get('working_pair_backlash_mm'), 'mm',
            tr('Geometric tangential backlash at the working centre distance. Mounting and temperature can change it.'),
            'backlash' if available['backlash']['available'] else '')
        add(summary, tr('Usable contact ratio') + tag, mesh.get('profile_contact_total'),
            detail=tr('Contact ratio over the usable profile.'), precision=5)
        add(teeth, tr('Normal module') + tag, (mesh.get('gear1') or {}).get('mn'), 'mm')
        add(teeth, tr('Working pressure angle') + tag, mesh.get('working_pressure_deg'), '°')
        for side, key in enumerate(('gear1', 'gear2')):
            gear = mesh.get(key)
            if not gear:
                continue
            name = (tr(('Pinion', 'Wheel')[side]) if design.family == 'parallel'
                    else tr('Gear') + f' {side+1}') + tag
            if gear.get('teeth'):
                teeth.append(Row(name, tr(f"{gear['teeth']} teeth"),
                                 tr('Internal teeth' if gear['internal'] else 'External teeth')))
            spans = gear.get('wildhaber_span') or {}
            span = next((s for s in spans.get('usable_spans', ()) if s['k'] == spans.get('recommended_k')), None)
            over = gear.get('over_gauges') or {}
            if (span or over.get('status') == 'ok') and contact_note not in teeth:
                teeth.append(contact_note)
            if span:
                add(teeth, f"Wildhaber W{span['k']} · {name}", span.get('span_mm'), 'mm',
                    tr('Contact radius') + ' ' + number(span['contact_radius_mm']) + ' mm')
            if over.get('status') == 'ok':
                add(teeth, tr('Dimension M') + ' · ' + name, over.get('dimension_mm'), 'mm',
                    tr('Theoretical diameter') + ' ' + number(over['gauge_diameter_mm']) + ' mm')
    if not meshes:
        summary.extend(Row(tr(metric)) for metric in design.metrics[:5])
    if design.stages:
        summary.append(Row(tr('Stages'), str(len(design.stages)), tr('See the full text for each stage.')))
    if warnings:
        summary.append(Row(tr('Geometry warnings'), detail='\n'.join(map(tr, warnings))))
    if not teeth:
        count = len(design.parts)
        teeth.append(Row(tr('Geometry'), tr('1 body' if count == 1 else f'{count} bodies'),
                         tr('The complete report includes profile information.')))
    if gauge and contact_note not in teeth:
        teeth.append(contact_note)

    inp, out = results.get('input', {}), results.get('output', {})
    kin = results.get('kinematics', {})
    rates = kin.get('rates_rpm', {})
    rpm = 'giri/min' if language == 'it' else tr('rpm')
    for name, value in [('Input speed', inp.get('rpm')), ('Input A', inp.get('input_a_rpm')),
                        ('Input B', inp.get('input_b_rpm')), ('Carrier input speed', inp.get('carrier_rpm')),
                        ('Prescribed difference B − A', inp.get('prescribed_side_difference_rpm'))]:
        add(motion, tr(name), value, rpm, precision=2)
    if 'input_a_rpm' in inp or 'carrier_rpm' in inp:
        motion.append(Row(tr('Motion limits'), detail=tr(
            'Speeds about global +X. Relative spin is about carrier +Z. No load sharing, combined power or output torque estimate.')))
        for name, key in [('Carrier speed', 'carrier'), ('Output A', 'side_a'), ('Output B', 'side_b'),
                          ('Relative output spin', 'output_spin'), ('Relative planet spin', 'spider_spin')]:
            add(motion, tr(name), rates.get(key), rpm, precision=2)
    for i, stage in enumerate(kin.get('stage_results', ()), 1):
        # Single mechanisms describe member rates. The explicit local speeds
        # are supplied for successive stages in an ordered transmission.
        if stage.get('output_rpm') is None:
            continue
        details = []
        if stage.get('input_rpm') is not None:
            details.append(tr('Input speed') + ': ' + number(stage['input_rpm'], 2) + ' ' + rpm)
        if stage.get('signed_ratio') is not None:
            details.append(tr('Local ratio') + ': ' + number(stage['signed_ratio'], 9) + ' : 1')
        add(motion, f"{tr('Stage')} {stage.get('stage', i)} · {tr('Output')}", stage['output_rpm'],
            rpm, ' · '.join(details), precision=2)
    add(motion, tr('Output speed'), out.get('rpm'), rpm, precision=2)
    linear = results.get('linear_output', {})
    add(motion, tr('Rack speed'), linear.get('velocity_mm_s'), 'mm/s', tr('Direction relative to global +X.'))
    add(motion, tr('Nominal force'), linear.get('nominal_force_magnitude_N'), 'N',
        tr('Estimate using the assumed efficiency. Excludes guide friction and allowable load verification.'))
    for name, value, unit in [('Input torque', inp.get('torque_Nm'), 'N·m'),
                              ('Output torque magnitude', out.get('torque_magnitude_Nm'), 'N·m'),
                              ('Input power', inp.get('power_W'), 'W'), ('Output power', out.get('power_W'), 'W')]:
        add(motion, tr(name), value, unit, precision=3)
    if results.get('assumed_efficiency') is not None:
        add(motion, tr('Assumed efficiency'), results['assumed_efficiency'] * 100, '%', precision=2)
    if not motion:
        motion.append(Row(tr('Motion'), detail=tr('See the full text for the selected inputs and outputs.')))

    categories = [('backlash|tooth profiles?|fillet|profile shift', 'Profile and backlash'),
                  ('kinematic|backdriv|connection', 'Motion and connections'),
                  ('nominal forces', 'Nominal forces'),
                  ('nominal statics|strength|manufactur|elastic|tolerance', 'Verification limits')]
    topics = {}
    for i, text in enumerate(design.notes, 1):
        # Group by source, so translations cannot merge or renumber the open topics.
        title = next((name for pattern, name in categories if re.search(pattern, text, re.I)), None)
        translated = tr(text)
        if language == 'it' and design.family == 'parallel' and len(meshes) == 1:
            if text.startswith('Total nominal pair backlash is shared'):
                translated = ('Il gioco nominale è ripartito tra i due profili. La correzione è bilanciata '
                              '(x₁ = −x₂). Aumentare l’interasse aumenta il gioco. Il raccordo al piede '
                              'dipende dal tipo di dentatura.')
            elif text.startswith('The kinematic arrangement is independent'):
                translated = ('Lo schema cinematico è indipendente dalla variante costruttiva. La distinta '
                              'conserva i ruoli dei componenti. Non vengono creati vincoli di moto CAD. '
                              'La relazione cinematica inversa non garantisce la reversibilità.')
            elif text.startswith('Mesh 1, nominal forces:') and (forces := meshes[0].get('forces')):
                translated = (f"Tangenziale {number(forces['tangential_N'], 2)} N · "
                              f"radiale {number(forces['radial_N'], 2)} N · assiale {number(forces['axial_N'], 2)} N. "
                              'Valori statici nominali. Il segno della componente assiale dipende dall’elica del pignone.')
            elif text.startswith('Torque, speed and efficiency are assumed'):
                translated = ('Coppia, velocità e rendimento sono dati assunti. Il calcolo statico nominale esclude '
                              'urti, fattori dinamici, ripartizione elastica, verifiche di resistenza ISO/AGMA, '
                              'carichi ammissibili e durata dei cuscinetti.')
            elif text.startswith('External cylindrical roots use'):
                translated = ('Le radici esterne derivano dall’inviluppo di una cremagliera raccordata. Le radici '
                              'interne usano una costruzione circolare tangente. Resistenza, lubrificazione e '
                              'tolleranze di fabbricazione restano da verificare.')
        topics.setdefault(title or i, []).append(translated)
    notes.extend(Row(tr(title) if isinstance(title, str) else tr('Note') + f' {title}',
                     detail='\n\n'.join(lines)) for title, lines in topics.items())
    if design.requirements:
        notes.append(Row(tr('Assembly requirements'), detail=mounting(design, construction, language)))
    if warnings:
        notes.append(Row(tr('Geometry warnings'), detail='\n'.join(map(tr, warnings))))
    if not notes:
        notes.append(Row(tr('Model notes'), detail=tr('No additional notes for this configuration.')))
    pending = []
    selections = sum(r['status'] == 'define' for r in construction)
    interfaces = sum(r['status'] == 'interface' for r in construction)
    if selections:
        pending.append(tr('1 catalogue selection.' if selections == 1 else f'{selections} catalogue selections.'))
    if interfaces:
        pending.append(tr('1 interface to define in CAD.' if interfaces == 1 else
                          f'{interfaces} interfaces to define in CAD.'))
    choices = ('' if language == 'zh-CN' else ' ').join(pending)
    for rows in (summary, notes):
        if available['interference']['available']:
            rows.append(Row(tr('Geometric checks'), detail=tr(
                'Only sampled poses are checked. Intermediate positions still require verification.'), link='interference'))
        rows.append(Row(tr('Construction choices'), detail=choices or
                        tr('Check fits and mounting details in CAD.'), link='bom'))
    return [summary, motion, teeth, notes, [Row(original)]]


class Reader:
    def __init__(self, app, notes):
        from gi.repository import Gdk, Gtk
        self.app = app
        self.token = app.document.token
        self.design = app.design
        self.original = engineering.report_text(self.design)
        self.chapter_data = _chapter_data(self.design)
        self._localize_pages()
        self.chapter = self.before = 3 if notes else 0
        self.hits, self.cursor = [], 0
        self.window = win = Gtk.Window(title='Model notes' if notes else 'Calculation report',
                                       application=app, transient_for=app.win, modal=True,
                                       destroy_with_parent=True, css_classes=['reducers', 'calculation-reader'])
        win.reader = self
        win.set_default_size(1020, 620)
        win.connect('unrealize', self._closed)
        root = Gtk.Box()
        win.set_child(root)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['report-index'])
        root.append(side)
        side.append(Gtk.Label(label='Report contents', xalign=0, css_classes=['heading']))
        # Keep the document actions in view even with enlarged text. Only
        # the list of chapters needs to scroll when the window is short.
        rail = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                  min_content_height=88)
        chapters_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        # The reader owns searchable text. Standard language bindings own the controls.
        chapters_box._ratiolab_no_translate = True
        rail.set_child(chapters_box)
        side.append(rail)
        self.index = []
        for i, title in enumerate(self.titles):
            button = Gtk.ToggleButton()
            button.set_child(Gtk.Label(label=f'{i+1:02d}   {title}', xalign=0, wrap=True, width_chars=14))
            button.connect('clicked', lambda _, i=i: self.go(i))
            self.index.append(button)
            chapters_box.append(button)
        side.append(Gtk.Label(label='Full original calculation report in English', xalign=0,
                              wrap=True, max_width_chars=24, css_classes=['muted']))
        self.status = Gtk.Label(wrap=True, xalign=0, max_width_chars=24, css_classes=['bom-count'])
        self.feedback = DocumentStatus(app, self.status)
        side.append(self.status)
        self.copy = Gtk.Button(label='Copy all')
        self.copy.connect('clicked', self._copy)
        side.append(self.copy)
        self.save = Gtk.Button(label='Save TXT')
        self.save.connect('clicked', lambda *_: save_text(win, 'RatioLab-rapporto-integrale.txt',
                                                         self.original, self.feedback, self.valid) if self.valid() else None)
        side.append(self.save)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, spacing=10,
                        margin_start=16, margin_end=16, margin_top=14, margin_bottom=10)
        root.append(right)
        bar = Gtk.Box(spacing=5)
        self.search = Gtk.SearchEntry(hexpand=True)
        self.search.set_placeholder_text('Search all chapters and original text…')
        self.search.connect('changed', self._search)
        self.search.connect('activate', lambda *_: self.advance(1))
        bar.append(self.search)
        self.count = Gtk.Label(css_classes=['muted'])
        bar.append(self.count)
        for icon, text, direction in [('go-up-symbolic', 'Previous', -1), ('go-down-symbolic', 'Next', 1)]:
            button = Gtk.Button(icon_name=icon, tooltip_text=text)
            button.connect('clicked', lambda _, step=direction: self.advance(step))
            setattr(self, 'previous' if direction == -1 else 'next', button)
            bar.append(button)
        close = Gtk.Button(icon_name='window-close-symbolic', tooltip_text='Close')
        close.connect('clicked', lambda *_: win.close())
        bar.append(close)
        right.append(bar)
        self.heading = Gtk.Label(xalign=0, css_classes=['heading'])
        self.heading._ratiolab_no_translate = True
        right.append(self.heading)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll._ratiolab_no_translate = True
        right.append(self.scroll)
        keyboard = Gtk.EventControllerKey()
        keyboard.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keyboard.connect('key-pressed', self._key)
        win.add_controller(keyboard)
        self.view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 left_margin=10, right_margin=10, top_margin=10, bottom_margin=10)
        self.buffer = self.view.get_buffer()
        self.buffer.set_text(self.original)
        self.render()
        app.language.refresh()
        win.present()
        self.search.grab_focus()

    def tr(self, text):
        return translate(text, self.language)

    def _localize_pages(self):
        self.language = self.app.language.language
        self.pages = chapters(self.design, self.language, self.original, data=self.chapter_data)
        self.titles = [self.tr(t) for t in CHAPTERS]

    def refresh_language(self):
        """Relabel the open page without navigating, scrolling or touching the English buffer."""
        self._localize_pages()
        self.feedback.refresh()
        for i, button in enumerate(self.index):
            button.get_child().set_text(f'{i+1:02d}   {self.titles[i]}')
        for row, field, text in self._fields(self.chapter):
            label = self.labels.get((row, field))
            if label is not None:
                label.set_attributes(None)
                update_label(label, text)

        # Only navigation establishes an anchor. Keep it through languages where
        # that occurrence is absent, without activating a new or hidden match.
        self.hits = self._matches()
        self._restore_hit()

    def _restore_hit(self):
        self.cursor = -1 if self.hits else 0
        for i, hit in enumerate(self.hits):
            if hit.location == self.anchor:
                topic = self.topics.get(hit.row)
                if hit.field != 'detail' or topic is None or topic.get_expanded():
                    self.cursor = i
                    self._highlight(hit)
                break
        self._update_count()

    def valid(self):
        return self.app.document.token == self.token and self.app.design is self.design and not self.app.pending

    def _closed(self, *_):
        if getattr(self.app, 'reader_window', None) is self.window:
            self.app.reader_window = None

    def _copy(self, *_):
        if self.valid():
            self.window.get_clipboard().set(self.original)
            self.feedback.show('Text copied')

    def _key(self, _controller, key, _code, state):
        from gi.repository import Gdk
        if key == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text('')
            else:
                self.window.close()
        elif key in (Gdk.KEY_f, Gdk.KEY_F) and state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            self.search.select_region(0, -1)
        elif (key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.SHIFT_MASK
              and self.window.get_focus() and self.window.get_focus().is_ancestor(self.search)):
            self.advance(-1)
        else:
            return False
        return True

    def follow(self, key):
        current = self.valid()
        self.window.close()
        if current:
            if key == 'bom':
                self.app.show_bom()
            else:
                self.app.tools.controllers[key].open()

    def _fields(self, chapter):
        yield -1, 'heading', self.titles[chapter]
        for i, row in enumerate(self.pages[chapter]):
            yield i, 'title', row.title
            yield i, 'value', row.value
            yield i, 'detail', row.detail
            if row.link:
                yield i, 'link', self.tr(LINKS[row.link])

    def go(self, chapter):
        self.before = self.chapter = chapter
        if self.search.get_text():
            self.search.set_text('')
        else:
            self.render()

    def _matches(self):
        term = self.search.get_text().strip()
        if not term:
            return []
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        hits = []
        for chapter in range(len(self.pages)):
            for row, field, text in self._fields(chapter):
                line = previous = 0
                by_line = {}
                for match in pattern.finditer(text):
                    # Count each newline once, even in the full English report.
                    line += text.count('\n', previous, match.start())
                    by_line.setdefault(line, []).append(match.span())
                    previous = match.start()
                for line, spans in by_line.items():
                    for occurrence, (start, end) in enumerate(spans):
                        hits.append(Hit(chapter, row, field, start, end, line, occurrence, len(spans)))
        return hits

    def _search(self, *_):
        self.hits = self._matches()
        self.cursor = 0
        self.chapter = self.hits[0].chapter if self.hits else self.before
        self.render()

    def advance(self, step):
        if self.hits:
            if self.cursor < 0 and step < 0:
                self.cursor = 0
            self.cursor = (self.cursor + step) % len(self.hits)
            self.chapter = self.hits[self.cursor].chapter
            self.render()

    def _update_count(self):
        self.count.set_text(f'{self.cursor+1} / {len(self.hits)}' if self.hits else
                            'No results' if self.search.get_text().strip() else '')
        self.previous.set_sensitive(bool(self.hits))
        self.next.set_sensitive(bool(self.hits))

    def render(self):
        from gi.repository import Gtk, Pango
        match = self.hits[self.cursor] if self.hits and self.cursor >= 0 else None
        self.anchor = match.location if match else None
        self.feedback.show('')
        self._update_count()
        for i, button in enumerate(self.index):
            button.set_active(i == self.chapter)
        self.heading.set_text(self.titles[self.chapter])
        self.heading.set_attributes(None)
        self.topics, self.links = {}, {}
        self.scroll.get_vadjustment().set_value(0)
        self.labels = fields = {(-1, 'heading'): self.heading}
        page = None
        if self.chapter == 4:
            if self.scroll.get_child() is not self.view:
                self.scroll.set_child(self.view)
            start = self.buffer.get_iter_at_offset(match.start if match and match.row == 0 else 0)
            end = self.buffer.get_iter_at_offset(match.end if match and match.row == 0 else 0)
            self.buffer.select_range(start, end)
            self.view.scroll_to_mark(self.buffer.get_insert(), .12, True, 0, .35)
        else:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin_end=10)
            for i, row in enumerate(self.pages[self.chapter]):
                block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, css_classes=['report-row'])
                title = Gtk.Label(label=row.title, xalign=0, wrap=True, hexpand=True, width_chars=1,
                                  wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=['report-key'])
                fields[i, 'title'] = title
                if self.chapter == 3 and not row.link:
                    section = Gtk.Expander(label_widget=title, expanded=i == (match.row if match else 0))
                    section.connect('notify::expanded', self._expanded)
                    section.set_child(block)
                    self.topics[i] = section
                    page.append(section)
                else:
                    page.append(block)
                    line = Gtk.Box(spacing=10)
                    line.append(title)
                    if row.value:
                        value = Gtk.Label(label=row.value, selectable=True, xalign=1, css_classes=['report-value'])
                        fields[i, 'value'] = value
                        line.append(value)
                    block.append(line)
                if row.detail:
                    note = Gtk.Label(label=row.detail, wrap=True, selectable=True, xalign=0, width_chars=1,
                                     wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=['report-note'])
                    fields[i, 'detail'] = note
                    block.append(note)
                if row.link:
                    link = Gtk.Button(label=self.tr(LINKS[row.link]), halign=Gtk.Align.START)
                    link.connect('clicked', lambda _, key=row.link: self.follow(key))
                    fields[i, 'link'] = link.get_child()
                    self.links[row.link] = link
                    block.append(link)
            self.scroll.set_child(page)
        self._highlight(match, page)

    def _highlight(self, match, page=None):
        from gi.repository import Pango
        if match and (target := self.labels.get((match.row, match.field))) is not None:
            attrs = Pango.AttrList()
            for attr in [Pango.attr_background_new(65535, 55400, 25600), Pango.attr_foreground_new(0, 0, 0)]:
                attr.start_index = len(target.get_text()[:match.start].encode())
                attr.end_index = len(target.get_text()[:match.end].encode())
                attrs.insert(attr)
            target.set_attributes(attrs)
            if target is not self.heading and page is not None:
                # Scroll after the expanded note and localized labels have been allocated.
                def reveal(widget, clock):
                    if self.cursor < 0 or not self.hits or self.hits[self.cursor] is not match:
                        return False
                    if widget.get_height() <= 0:
                        return True
                    ok, bounds = widget.compute_bounds(page)
                    if ok:
                        line = widget.get_layout().index_to_pos(attr.start_index)
                        self.scroll.get_vadjustment().set_value(
                            bounds.get_y() + line.y / Pango.SCALE - self.scroll.get_height() * .35)
                    return False
                target.add_tick_callback(reveal)

    def _expanded(self, source, *_):
        if source.get_expanded():
            for other in self.topics.values():
                if other is not source:
                    other.set_expanded(False)
            if self.cursor < 0 and self.anchor:
                self._restore_hit()
        elif self.hits and self.cursor >= 0:
            hit = self.hits[self.cursor]
            if hit.field == 'detail' and self.topics.get(hit.row) is source:
                self.labels[hit.row, hit.field].set_attributes(None)
                self.cursor = -1
                self._update_count()


def show(app, notes=False):
    current = getattr(app, 'reader_window', None)
    if current and current.reader.valid():
        current.reader.go(3 if notes else 0)
        current.present()
        return current
    if current:
        current.close()
    if app.busy or not app.refresh():
        return None
    app.reader_window = Reader(app, notes).window
    return app.reader_window
