# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Native BOM window using a separate view of the current model."""
import re
from math import pi

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, GLib, Gtk, Pango

import bom
import tool_documents
from geometry_refresh import LatestOnly
from preview3d import Preview3D, build_scene
from rust_geometry import control_scope
from ui_language import translate


STATUS = {'buy': 'Buy', 'make': 'Make', 'define': 'Select part', 'interface': 'CAD interface'}


def label(text='', *, muted=False, wrap=True):
    result = Gtk.Label(label=text, xalign=0, wrap=wrap, selectable=False)
    if wrap:
        result.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        result.set_max_width_chars(40)
    if muted:
        result.add_css_class('muted')
    return result


def _prepare(request, current):
    class Closed(Exception):
        pass

    def check():
        if not current():
            raise Closed()

    with control_scope(check):
        design, example = request
        if example:
            from geometry import generate
            design = generate('cycloidal', dict(variant='dual', ring_roller_bearing='GSM-0304-05'))
            check()
        view = bom.presentation(design)
        bill = bom.build(design)
        check()
        try:
            scene = build_scene(design, True, True, layout_explosion=False,
                                visible_indices=set(view['context_indices']))
        except (ValueError, RuntimeError, ArithmeticError):
            check()
            scene = None
        check()
        manufacture = sum(r['category'] == 'MANUFACTURE' for r in bill['rows'])
        return design, view, scene, bom.as_text(bill), manufacture


def _marked(document, example, design, rows):
    """Keep transient lot checks with the open document, outside undo and file data."""
    fields = ('status', 'kind', 'group', 'label', 'code', 'dimensions', 'quantity')
    key = design.family, tuple(tuple(r[k] for k in fields) + (tuple(r['indices']),) for r in rows)
    records = vars(document).setdefault('_checked_lots', {})
    if example not in records or records[example][0] != key:
        records[example] = (key, set())
    return records[example][1]


def _eligible(item):
    return (item['status'] in ('buy', 'make') and type(item['quantity']) is int
            and item['quantity'] > 0)


def _title(item):
    return item['group'] if item['label'] == 'Shaft support' else item['label']


def _dimensions(item, language):
    text = translate(item['dimensions'], language)
    if language == 'it':
        text = re.sub(r'(?<=\d)\.(?=\d)', ',', text)
        text = text.replace(' OD · Ø', ' est. · foro Ø').replace(' bore · ', ' · ')
    return text


def _group(parent, labels):
    group = Gtk.Box(css_classes=['linked'])
    buttons = []
    for title in labels:
        button = Gtk.ToggleButton(label=title)
        if buttons:
            button.set_group(buttons[0])
        buttons.append(button)
        group.append(button)
    parent.append(group)
    return buttons


def _button(parent, title, action, icon=None):
    button = Gtk.Button(icon_name=icon, tooltip_text=title) if icon else Gtk.Button(label=title)
    button.connect('clicked', action)
    parent.append(button)
    return button


class BomWindow:
    def __init__(self, app, design):
        self.app = app
        self.source = self.design = design
        self.token = app.document.token
        self.rows = []
        self._by_index = {}
        self.checks = {}
        self.report = None
        self.position = self.full_camera = None
        self._switching = False

        self.window = window = Gtk.Window(title='Bill of materials', transient_for=app.win,
                                         application=app, modal=True, destroy_with_parent=True)
        window.set_default_size(1120, 650)
        window.add_css_class('reducers')
        window.add_css_class('bom-window')
        window.bom = self
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_start=14,
                       margin_end=14, margin_top=14, margin_bottom=12)
        window.set_child(body)
        bar = Gtk.Box(spacing=10)
        self.current_model, self.example = _group(bar, ['Current model', 'Cycloidal example'])
        self.current_model.set_active(True)
        self.heading = label(muted=True)
        self.heading.set_hexpand(True)
        self.heading.set_xalign(1)
        bar.append(self.heading)
        self.retry = _button(bar, 'Retry', lambda *_: self.load())
        body.append(bar)

        self.content = content = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True, wide_handle=True)
        content.set_position(516)
        content.set_shrink_start_child(False)
        content.set_shrink_end_child(False)
        body.append(content)
        viewport = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        viewport.add_css_class('bom-preview-panel')
        content.set_start_child(viewport)
        controls = Gtk.Box(spacing=4)
        self.modes = dict(zip(('all', 'focus', 'isolate'), _group(controls, ['Full assembly view', 'Highlight', 'Isolate'])))
        self.modes['focus'].set_active(True)
        for key, button in self.modes.items():
            button.connect('toggled', self._mode, key)
        controls.append(Gtk.Box(hexpand=True))
        _button(controls, 'Isometric view and fit', self._home, 'go-home-symbolic')
        _button(controls, 'Zoom out', lambda *_: self._zoom(1/1.2), 'zoom-out-symbolic')
        _button(controls, 'Zoom in', lambda *_: self._zoom(1.2), 'zoom-in-symbolic')
        self.controls = controls
        viewport.append(controls)

        self.preview = Preview3D()
        self.preview.context_opacity = .15
        self.preview.set_size_request(260, 145)
        from theme_preferences import palette, rgb, viewport as viewport_palette
        theme = app.canvas.theme
        customization = app.workspace_preferences.get('theme_customizations')
        colors = dict(app.canvas.palette)
        if colors['selection'] == viewport_palette(theme, customization, customized=False)['selection']:
            colors['selection'] = rgb(palette(theme, customization)['accent'])
        self.preview.set_theme(theme, colors)
        self.preview.set_mouse_navigation(app.canvas.mouse_navigation)
        self.preview.zoom_speed = app.canvas.zoom_speed
        self.preview.rotation_speed = app.canvas.rotation_speed
        self.preview.invert_zoom = app.canvas.invert_zoom
        self.preview.connect('component-click', self._picked)
        self.preview.connect('realize', self._realized)
        preview_keyboard = Gtk.EventControllerKey()
        preview_keyboard.connect('key-pressed', self._preview_keyboard)
        self.preview.add_controller(preview_keyboard)
        self.preview.set_options(True, True, 0., False)
        viewport.append(self.preview)
        step = Gtk.Box(spacing=4)
        self.selected_name = label()
        self.selected_name.set_hexpand(True)
        self.selected_name.set_lines(2)
        self.selected_name.set_ellipsize(Pango.EllipsizeMode.END)
        self.selected_name.add_css_class('bom-count')
        step.append(self.selected_name)
        self.single = _button(step, 'Single part', lambda *_: self._step(0))
        self.previous_piece = _button(step, 'Previous part', lambda *_: self._step(-1), 'go-previous-symbolic')
        self.position_text = label(wrap=False)
        step.append(self.position_text)
        self.next_piece = _button(step, 'Next part', lambda *_: self._step(1), 'go-next-symbolic')
        self.group_button = _button(step, 'All parts', lambda *_: self._step(None))
        viewport.append(step)
        self.message = label(muted=True)
        self.feedback = tool_documents.DocumentStatus(app, self.message)
        self.message.set_hexpand(True)

        # Reserve the three columns and the wrapped support warning even
        # when the scroller has not yet been allocated its final height.
        table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, width_request=365)
        table.add_css_class('bom-table')
        content.set_end_child(table)
        self.totals = label()
        self.totals.add_css_class('bom-count')
        table.append(self.totals)
        self.guide = label(muted=True)
        table.append(self.guide)
        title = Gtk.Box(spacing=9, css_classes=['bom-row-content', 'bom-table-heading'])
        name = label('Component', muted=True)
        name.set_hexpand(True)
        title.append(name)
        units = label('Qty', muted=True)
        units.set_xalign(1)
        units.set_size_request(38, -1)
        title.append(units)
        specification = label('Size / reference', muted=True)
        specification.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        specification.set_max_width_chars(16)
        self.specification_width = 155 if app.text_size.get_selected() == 0 else 185
        specification.set_size_request(self.specification_width, -1)
        title.append(specification)
        table.append(title)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=False)
        self.list.connect('row-selected', self._row_selected)
        self.list.connect('row-activated', self._row_selected)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True, min_content_width=320, min_content_height=90,
                                         hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll.set_child(self.list)
        table.append(self.scroll)
        self.empty = label('No extra parts specified for this configuration.', muted=True)
        self.empty.set_visible(False)
        table.append(self.empty)
        self.warning = label(muted=True)
        self.warning.add_css_class('support-warning')
        table.append(self.warning)
        self.configure = _button(table, 'Configure support', self._configure)
        self.configure.set_halign(Gtk.Align.START)

        details = Gtk.Box(spacing=12, css_classes=['bom-details'])
        first = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        second = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True,
                         css_classes=['bom-cad'])
        details.append(first)
        details.append(second)
        self.group = label(muted=True)
        self.part = label()
        self.part.add_css_class('heading')
        self.count = label()
        self.count.add_css_class('bom-count')
        self.description = label()
        first.append(self.group)
        first.append(self.part)
        first.append(self.count)
        first.append(self.description)
        self.cad = label()
        self.cad_title = label(muted=True)
        second.append(self.cad_title)
        second.append(self.cad)
        self.detail_scroll = Gtk.ScrolledWindow(propagate_natural_height=True, max_content_height=154,
                                               hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.detail_scroll.set_child(details)
        body.append(self.detail_scroll)
        self.requirements = Gtk.Expander(label='Assembly requirements', visible=False)
        self.requirement_scroll = Gtk.ScrolledWindow(propagate_natural_height=True, max_content_height=115,
                                                      hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.requirement_text = label()
        self.requirement_text.set_selectable(True)
        self.requirement_scroll.set_child(self.requirement_text)
        self.requirements.set_child(self.requirement_scroll)
        body.append(self.requirements)
        for field in (self.totals, self.guide, self.selected_name, self.part, self.requirement_text):
            field._ratiolab_no_translate = True

        footer = Gtk.Box(spacing=6)
        footer.append(self.message)
        self.full = _button(footer, 'Full report', self.full_report)
        self.save = _button(footer, 'Save TXT', self._save)
        self.download = _button(footer, 'Export…', self._export)
        self.download.add_css_class('primary')
        _button(footer, 'Close', lambda *_: window.close())
        body.append(footer)
        keyboard = Gtk.EventControllerKey()
        keyboard.connect('key-pressed', self._keyboard)
        window.add_controller(keyboard)
        self.worker = LatestOnly(_prepare, GLib.idle_add, self._loaded)
        window.connect('unrealize', self._closed)
        self.example.connect('notify::active', lambda *_: self.load())
        self.load()
        window.present()

    def valid(self):
        return (not self.worker.closed and self.app.document.token == self.token
                and self.app.design is self.source and not self.app.pending)

    @property
    def language(self):
        return self.app.language.language

    def load(self):
        if not self.valid():
            self.window.close()
            return
        self._switching = True
        self.report = None
        self.full_camera = self.position = None
        self.preview.stage_bounds = self.preview.isolated_indices = None
        self.preview.selected_indices = ()
        self.preview.cancel_camera_transition()
        self.preview.set_design(None)
        self.requirement_text.set_text('')
        self.rows.clear()
        self.checks.clear()
        self._by_index.clear()
        while (row := self.list.get_row_at_index(0)) is not None:
            self.list.remove(row)
        for widget in (self.retry, self.detail_scroll, self.requirements, self.content):
            widget.set_visible(False)
        self.heading.set_text('Preparing the bill of materials…')
        self.feedback.show('')
        self.full.set_sensitive(False)
        self.save.set_sensitive(False)
        self.download.set_sensitive(False)
        self.download.set_visible(not self.example.get_active())
        self.modes['focus'].set_active(True)
        self.worker.submit((self.source, self.example.get_active()))

    def _mode(self, button, mode):
        if not self._switching and button.get_active() and self.list.get_selected_row():
            self._display()

    def _step(self, delta):
        row = self.list.get_selected_row()
        if not row:
            return
        count = len(row.bom_item['indices'])
        self.position = None if delta is None else ((self.position or 0) + delta) % count
        if self.modes['all'].get_active():
            self.modes['focus'].set_active(True)
        self._display()
        (self.next_piece if self.position is not None else self.single).grab_focus()

    def _home(self, *_):
        self.preview.view('iso')

    def _zoom(self, factor):
        self.preview.cancel_camera_transition()
        self.preview.zoom = max(.12, min(14., self.preview.zoom * factor))
        self.preview.queue_render()

    def _configure(self, *_):
        if not self.valid() or not self.configure.get_visible() or self.example.get_active():
            return
        from gui_workflow import show_page
        app = self.app
        selector = app.bearing_selector
        if not selector or not selector.is_sensitive():
            return
        self.window.close()
        show_page(app, 'assembly')
        app.sections['bearings'][0].set_expanded(True)
        selector.grab_focus()

    def _save(self, *_):
        if self.report and self.valid():
            name = 'RatioLab-distinta-cicloidale.txt' if self.example.get_active() else 'RatioLab-distinta.txt'
            serial = self.worker.serial
            tool_documents.save_text(self.window, name, self.report, self.feedback,
                                     lambda: self.valid() and self.worker.current(serial))

    def _keyboard(self, _controller, key, _keycode, _state):
        if key != Gdk.KEY_Escape:
            return False
        self.window.close()
        return True

    def _preview_keyboard(self, _controller, key, _keycode, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        p = self.preview
        if key == Gdk.KEY_Home:
            p.view('iso')
            return True
        if key not in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down,
                       Gdk.KEY_plus, Gdk.KEY_minus, Gdk.KEY_equal, Gdk.KEY_KP_Add, Gdk.KEY_KP_Subtract):
            return False
        p.cancel_camera_transition()
        p.yaw += .12 * ((key == Gdk.KEY_Right) - (key == Gdk.KEY_Left))
        p.tilt = max(-pi, min(pi, p.tilt + .12 * ((key == Gdk.KEY_Down) - (key == Gdk.KEY_Up))))
        if key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            p.zoom = min(14., p.zoom * 1.15)
        elif key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            p.zoom = max(.12, p.zoom / 1.15)
        p.queue_render()
        return True

    def _closed(self, *_):
        self.worker.close()
        if getattr(self.app, 'bom_window', None) is self.window:
            self.app.bom_window = None

    def _realized(self, *_):
        if self.preview.failure:
            self.feedback.show('The 3D preview is unavailable. The bill of materials remains usable.')

    def _loaded(self, request, data, error):
        if not self.valid():
            self.window.close()
            return
        if error:
            self.heading.set_label('The bill of materials could not be opened.')
            self.feedback.error(error)
            self.retry.set_visible(True)
            return
        self.design, view, scene, self.report, self.manufacture = data
        self.view = view
        self.shafts = tool_documents.shafts(self.design, view['rows'])
        self.marked = _marked(self.app.document, request[1], self.design, view['rows'])
        self.heading.set_label(' · '.join(part for part in (view['family_label'], view['variant']) if part))
        if request[1]:
            self.heading.set_label('Two discs · 93 bodies · project unchanged')
        self.content.set_visible(True)
        self.full.set_sensitive(True)
        self.save.set_sensitive(True)
        self.download.set_sensitive(not request[1])
        self.preview.set_visible(scene is not None)
        self.controls.set_sensitive(scene is not None and not self.preview.failure)
        if scene is not None and not self.preview.failure:
            self.preview.set_design(self.design, prepared_scene=scene)
            self.preview.view('iso')
            self.preview.finish_camera_transition()
        else:
            self.preview.set_visible(False)
            self.feedback.show('The 3D preview is unavailable. The bill of materials remains usable.')
        for item in view['rows']:
            row = self._append_row(item)
            for index in item['indices']:
                self._by_index[index] = row
        self.preview.pickable_indices = set(self._by_index)
        self.empty.set_visible(not self.rows)
        self.detail_scroll.set_visible(bool(self.rows))
        self.configure.set_visible(False)
        self.warning.set_visible(False)
        self.requirements.set_visible(bool(view['requirements']))
        self._switching = False
        self.refresh_language()
        if self.rows:
            self.list.select_row(self.rows[0])
        else:
            self.modes['all'].set_active(True)
            self._display()
        self.app.language.refresh()

    def refresh_language(self):
        self.feedback.refresh()
        # A pending worker produces language-neutral data. Localize once it arrives.
        if self._switching:
            return
        self.preview.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [translate('Bill of materials preview', self.language),
             translate('Drag to rotate. Use the arrow keys to turn and plus or minus to zoom.', self.language)])
        self._totals()
        for index, row in enumerate(self.rows):
            item = row.bom_item
            size = _dimensions(item, self.language)
            row.dimensions.set_text(size)
            if index in self.checks:
                check = self.checks[index]
                caption = ' · '.join(filter(None, (translate(_title(item), self.language), item['code'], size)))
                accessible = f"{translate('Available', self.language)}: {item['quantity']} {caption}"
                check.set_tooltip_text(accessible)
                check.update_property([Gtk.AccessibleProperty.LABEL], [accessible])
        if self.view['requirements']:
            tool_documents.update_label(self.requirement_text,
                                        tool_documents.mounting(self.design, self.view['rows'], self.language))
        if row := self.list.get_selected_row():
            self._part_name(row)
        self._caption()

    def _totals(self):
        def counter(category, caption, remaining):
            sizes = {i: self.rows[i].bom_item['quantity'] for i in self.checks
                     if self.rows[i].bom_item['status'] == category}
            total = sum(sizes.values())
            done = sum(q for i, q in sizes.items() if i in self.marked)
            return f'{translate(caption, self.language)}  {done} / {total}     {translate(remaining, self.language)}: {total-done}'
        if self.checks:
            self.totals.set_text(counter('buy', 'Purchases available', 'To procure') + '\n' +
                                 counter('make', 'Parts made', 'To make'))
            pending = [translate(_title(r.bom_item), self.language) for r in self.rows
                       if r.bom_item['status'] in ('define', 'interface')]
            self.guide.set_text(translate('Each check covers a complete extra lot in this tab.', self.language)
                                + '\n' + (translate('Still to define', self.language) + ': ' + ', '.join(pending)
                                if pending else translate('Check connections and axial retention before assembly.', self.language)))
        else:
            caption = 'Open assembly decisions' if self.rows else 'Additional components'
            machining = '1 machining entry' if self.manufacture == 1 else f'{self.manufacture} machining entries'
            self.totals.set_text(translate(caption, self.language) + ' · ' + translate(machining, self.language))
            count = sum(r['open'] for r in self.shafts.values())
            if count:
                supports = '1 support to select.' if count == 1 else f'{count} supports to select.'
                separator = '' if self.language == 'zh-CN' else ' '
                self.guide.set_text(translate(supports, self.language) + separator + translate('No extra lots.', self.language))
            else:
                self.guide.set_text(translate('No extra lots. See the full report for all parts.', self.language))

    def _checked(self, box, index):
        if self.checks.get(index) is not box or not self.valid():
            return
        (self.marked.add if box.get_active() else self.marked.discard)(index)
        self._totals()

    def _append_row(self, item):
        row = Gtk.ListBoxRow()
        row.bom_item = item
        box = Gtk.Box(spacing=9, css_classes=['bom-row-content'])
        index = len(self.rows)
        name = _title(item)
        if _eligible(item):
            check = Gtk.CheckButton(active=index in self.marked)
            check._ratiolab_no_translate = True
            self.checks[index] = check
            check.connect('toggled', self._checked, index)
            box.append(check)
        else:
            box.append(Gtk.Image(icon_name='dialog-information-symbolic', width_request=20))
        component = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        component.append(label(name))
        status = 'Support to select' if self.shafts.get(index, {}).get('open') else STATUS[item['status']]
        component.append(label(status, muted=True))
        box.append(component)
        quantity = label(str(item['quantity']) if item['quantity'] is not None else '—', wrap=False)
        quantity.set_xalign(1)
        quantity.set_size_request(38, -1)
        box.append(quantity)
        specification = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        # Catalogue codes are data; dimensions are already localized by refresh_language.
        specification._ratiolab_no_translate = True
        specification.set_size_request(self.specification_width, -1)
        if item['code']:
            code = label(item['code'])
            code.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            code.set_max_width_chars(16)
            specification.append(code)
        row.dimensions = dimensions = label(muted=bool(item['code']))
        dimensions.set_max_width_chars(16)
        dimensions.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        specification.append(dimensions)
        box.append(specification)
        row.set_child(box)
        # Leave the row's accessible name to its child labels so the status,
        # quantity and measure remain exposed as well as the component name.
        self.rows.append(row)
        self.list.append(row)
        return row


    def _row_selected(self, _list, row):
        if row is None or self._switching:
            return
        self.position = None
        if self.modes['all'].get_active():
            self.modes['focus'].set_active(True)
        self._display()
        self.detail_scroll.get_vadjustment().set_value(0)
        item = row.bom_item
        shaft = self.shafts.get(row.get_index())
        self.group.set_label(item['group'])
        self.group.set_visible(item['group'] != _title(item))
        self._part_name(row)
        self.count.set_label(item['count_basis'])
        self.count.set_visible(bool(item['count_basis']))
        self.description.set_label(item['detail'])
        self.cad_title.set_label('Assembly' if shaft else 'To complete in CAD')
        self.cad.set_label(tool_documents.assembly_checks(shaft) if shaft else item['cad'])
        hub = self.design.values.get('construction_preset') in ('hub', 'double_hub')
        selector = self.app.bearing_selector
        both = len(self.shafts) == 2 and all(r['open'] for r in self.shafts.values())
        available = bool(both and not hub and self.design.values.get('bearing_mode') == 'manual'
                         and selector and selector.is_sensitive() and not self.example.get_active())
        self.configure.set_visible(available)
        self.warning.set_text('The hub shifts the seats. Catalogue supports are incompatible.' if hub else
                              'Choosing catalogue supports may set both shafts to the same diameter.')
        self.warning.set_visible(available or bool(hub and shaft and shaft['open']))

    def _part_name(self, row):
        item = row.bom_item
        name = translate(_title(item), self.language)
        if self.shafts.get(row.get_index(), {}).get('open'):
            name += ' · ' + _dimensions(item, self.language)
        self.part.set_label(name)

    def _display(self):
        row = self.list.get_selected_row()
        ids = tuple(row.bom_item['indices']) if row else ()
        count = len(ids)
        if self.position is not None:
            ids = (ids[self.position],)
        for mode in ('focus', 'isolate'):
            self.modes[mode].set_sensitive(bool(ids))
        all_parts = self.modes['all'].get_active() or not ids
        isolate = self.modes['isolate'].get_active() and bool(ids)
        p = self.preview
        p.selected_indices = () if all_parts else ids
        p.context_opacity = None if all_parts or isolate else .15
        p.isolated_indices = ids if isolate else None
        if p.scene and isolate:
            p.cancel_camera_transition()
            if self.full_camera is None:
                self.full_camera = (p.yaw, p.tilt, p.roll, p.zoom, p.pan_offset)
            # Use coordinates from the actual displayed bodies, including transformed shafts.
            parts = [part for part in p.scene.parts if part.source_index in ids]
            def bounds(aggregate):
                return tuple(aggregate(aggregate(p.scene.vertices[start*6+i:(start+n)*6:6])
                                       for start, n in (part.side for part in parts) if n)
                             for i in range(3))
            if any(part.side[1] for part in parts):
                p.stage_bounds = bounds(min), bounds(max)
                p.zoom, p.pan_offset = 1., (0., 0., 0.)
        elif self.full_camera is not None:
            p.cancel_camera_transition()
            p.stage_bounds = None
            p.yaw, p.tilt, p.roll, p.zoom, p.pan_offset = self.full_camera
            self.full_camera = None
        p.queue_render()
        self._caption()
        grouped = count > 1 and self.controls.is_sensitive() and not all_parts
        self.single.set_visible(grouped and self.position is None)
        for widget in (self.previous_piece, self.position_text, self.next_piece, self.group_button):
            widget.set_visible(grouped and self.position is not None)
        if self.position is not None:
            self.position_text.set_text(f'{self.position+1} / {count}')

    def _caption(self):
        row = self.list.get_selected_row()
        count = len(row.bom_item['indices']) if row else 0
        all_parts = self.modes['all'].get_active() or not count
        caption = translate('Assembly' if all_parts else _title(row.bom_item), self.language)
        if all_parts or (count > 1 and self.position is None):
            caption += ' · ' + str(len(self.view['context_indices']) if all_parts else count)
        self.selected_name.set_text(caption)

    def _picked(self, preview, x, y, _multiple):
        if not self.rows:
            return
        index = preview.pick_component(x, y)
        row = self._by_index.get(index)
        if row is None:
            return
        self.list.select_row(row)
        if self.modes['all'].get_active():
            self.modes['focus'].set_active(True)
        if len(row.bom_item['indices']) > 1:
            self.position = row.bom_item['indices'].index(index)
            self._display()
        bounds = row.compute_bounds(self.list)
        if bounds[0]:
            rect, adjust = bounds[1], self.scroll.get_vadjustment()
            adjust.clamp_page(rect.get_y(), rect.get_y() + rect.get_height())

    def full_report(self, *_):
        from gui_workflow import show_report
        if self.report and self.valid():
            return show_report(self.app, 'Bill of materials', self.report, parent=self.window)

    def _export(self, *_):
        if not self.valid() or self.example.get_active():
            return
        self.window.close()
        self.app.export_bom()


def show(app, design):
    current = getattr(app, 'bom_window', None)
    if current is not None:
        current.present()
        return current
    controller = BomWindow(app, design)
    app.bom_window = controller.window
    return controller.window
