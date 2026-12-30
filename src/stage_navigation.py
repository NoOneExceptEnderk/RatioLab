# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Direct navigation of the ordered transmission in the main preview."""
from gi.repository import Gtk, Pango

from gui_workflow import CATALOG
from model_catalog_ui import catalog_image
from ratio_display import ratio_parts
from stage_chain import MAX_STAGES
from workspace_ui import workspace_glyph


def glyph(name, button):
    icon = workspace_glyph(name, button)
    icon.set_valign(Gtk.Align.CENTER)
    return icon


class StageRow(Gtk.ToggleButton):
    def __init__(self, number):
        super().__init__(css_classes=['stage-choice'])
        body = Gtk.Box(spacing=8)
        body.append(Gtk.Label(label=str(number), width_chars=2))
        frame = Gtk.Overlay(width_request=38, height_request=35, valign=Gtk.Align.CENTER)
        self.picture = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN)
        frame.add_overlay(self.picture)
        body.append(frame)
        self.name = Gtk.Label(xalign=0, hexpand=True, wrap=True, max_width_chars=26,
                              wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.ratio = Gtk.Label(css_classes=['stage-ratio'])
        body.append(self.name)
        body.append(self.ratio)
        check = Gtk.Box(width_request=16)
        self.mark = glyph('check', self)
        check.append(self.mark)
        body.append(check)
        self.set_child(body)

    def show_stage(self, app, family, result, selected):
        self.picture.set_paintable(catalog_image(app, family))
        self.name.set_text(CATALOG[family][0])
        self.ratio.set_text(''.join(ratio_parts(result['signed_ratio'])) if result else '—')
        self.set_sensitive(result is not None)
        self.set_active(selected)
        self.mark.set_visible(selected)


class StageNavigation:
    def __init__(self, controller, manager_button):
        self.controller = controller
        self.bar = Gtk.Box(spacing=5, visible=False, css_classes=['stage-navigation'])
        self.picker = Gtk.MenuButton(direction=Gtk.ArrowType.UP, css_classes=['stage-picker'])
        caption = Gtk.Box(spacing=10)
        self.ordinal = Gtk.Label(xalign=0, hexpand=True)
        caption.append(self.ordinal)
        caption.append(glyph('stage-arrow', self.picker))
        self.picker.set_child(caption)
        menu = Gtk.Popover(has_arrow=False, halign=Gtk.Align.START, css_classes=['stage-menu'])
        menu.set_offset(0, -16)
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.rows = []
        for index in range(MAX_STAGES):
            row = StageRow(index + 1)
            self.connect_action(row, self.choose, index)
            choices.append(row)
            self.rows.append(row)
        menu.set_child(choices)
        self.picker.set_popover(menu)
        self.connect_action(self.picker, self.populate)
        self.bar.append(self.picker)
        self.modes = Gtk.Box(spacing=2, halign=Gtk.Align.CENTER, css_classes=['stage-modes'])
        self.detail = self.view_button('Detail', 'stage-detail', False)
        self.assembly = self.view_button('Full assembly', 'stage-assembly', True)
        self.assembly.set_group(self.detail)
        self.modes.append(self.detail)
        self.modes.append(self.assembly)
        self.bar.append(self.modes)
        self.bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.connect_action(manager_button, controller.present)
        self.bar.append(manager_button)
        app = controller.app
        # Allocate after the other overlays so their bounds reflect this frame.
        app.preview_overlay.add_overlay(self.bar)
        app.preview_overlay.connect('get-child-position', self.position)
        app.canvas.connect('notify::visible', lambda *_: self.sync())

    def connect_action(self, button, callback, *args):
        # GTK delays both clicks and popup opening after a keypress, even
        # if the project is replaced before the pressed animation finishes.
        app = self.controller.app
        activation = None

        def remember(_):
            nonlocal activation
            activation = app.tabs.stamp()

        def invoke(_):
            nonlocal activation
            origin, activation = activation, None
            if (not app.project_alive or not self.controller.multiple
                    or origin is not None and (origin != app.tabs.stamp() or not button.get_mapped())):
                if button is self.picker:
                    button.popdown()
                elif app.project_alive:
                    self.sync()
                return
            callback(*args)

        button.connect('activate', remember)
        if button is self.picker:
            button.get_popover().connect('show', invoke)
        else:
            button.connect('clicked', invoke)

    def view_button(self, text, icon, overview):
        button = Gtk.ToggleButton(css_classes=['stage-mode'])
        body = Gtk.Box(spacing=6)
        body.append(glyph(icon, button))
        body.append(Gtk.Label(label=text))
        button.set_child(body)
        self.connect_action(button, self.change_view, overview)
        return button

    def populate(self):
        ui = self.controller
        results = ui.app.design.analysis['kinematics']['stage_results'] if ui.ready() else None
        for i, row in enumerate(self.rows):
            row.set_visible(i < len(ui.rows))
            if row.get_visible():
                row.show_stage(ui.app, ui.rows[i]['family'], results[i] if results else None,
                               i == ui.active)
        if results:
            self.rows[ui.active].grab_focus()

    def choose(self, index):
        self.picker.popdown()
        ui = self.controller
        if index != ui.active:
            ui.select(index, overview=ui.overview)

    def change_view(self, overview):
        self.picker.popdown()
        ui = self.controller
        if ui.overview != overview:
            ui.select(ui.active, overview=overview)
        # A draft can prevent the requested change after GTK toggled the button.
        self.sync()

    def sync(self):
        ui = self.controller
        visible = ui.multiple and ui.app.canvas.get_visible()
        if visible != self.bar.get_visible():
            self.bar.set_visible(visible)
            # GTK allocates overlays in order. Fit the notice to this frame's
            # panels and bar, then restore its usual stacking in a single model.
            after = self.bar if visible else ui.app.navigation_controls
            ui.app.preview_notice.insert_after(ui.app.preview_overlay, after)
        ui.toggle.set_visible(ui.multiple)
        if ui.multiple:
            ui.app.metric_cards.add_css_class('stage-results')
            self.ordinal.set_text(f'Stage {ui.active+1} of {len(ui.rows)}')
            (self.assembly if ui.overview else self.detail).set_active(True)
        else:
            ui.app.metric_cards.remove_css_class('stage-results')

    def fit_modes(self, available):
        """Move the same two buttons, measuring them even in the closed menu."""
        horizontal = Gtk.Orientation.HORIZONTAL
        inline = self.modes.get_parent() is self.bar
        width = self.bar.measure(horizontal, -1)[1]
        full = width if inline else width + self.bar.get_spacing() + self.modes.measure(horizontal, -1)[1]
        fits = full <= available
        if inline != fits:
            if self.modes.get_focus_child():
                self.picker.grab_focus()
            self.modes.get_parent().remove(self.modes)
            menu = self.picker.get_popover()
            if fits:
                self.bar.insert_child_after(self.modes, self.picker)
                menu.set_halign(Gtk.Align.START)
            else:
                menu.get_child().append(self.modes)
                menu.set_halign(Gtk.Align.END)
            width = self.bar.measure(horizontal, -1)[1]
        return width

    def position(self, overlay, child, allocation):
        app = self.controller.app
        if not self.bar.get_visible() or child not in (self.bar, app.preview_notice):
            return False
        horizontal = Gtk.Orientation.HORIZONTAL
        height = self.bar.measure(Gtk.Orientation.VERTICAL, -1)[1]
        top = overlay.get_height() - height - 12
        right = notice_right = overlay.get_width() - 12
        counters = app.notice_counter.get_parent().measure(horizontal, -1)[1]
        left = counters
        for panel in (app.navigation_controls, app.tools.box, app.view_panel):
            if panel.get_visible():
                valid, rect = panel.compute_bounds(overlay)
                if not valid:
                    continue
                edge = round(rect.get_x()) - 6
                notice_right = min(notice_right, edge)
                if rect.get_y() + rect.get_height() + 6 > top:
                    right = min(right, edge)
                    # In a short preview, leave the model centre clear beside the cube.
                    if panel is app.navigation_controls:
                        left = max(left, overlay.get_width() / 2)
        if child is self.bar:
            width = self.fit_modes(right - left)
            allocation.x, allocation.y = max(0, right - width), max(0, top)
            allocation.width, allocation.height = width, height
        else:
            # A tall error can wrap beside the bar, between it and the counters.
            # The revealer itself has 12 px margins on all sides.
            body = child.get_child()
            minimum, natural = body.measure(horizontal, -1)[:2]
            above = max(minimum, min(natural, notice_right - 12))
            x = round(self.bar.compute_bounds(overlay)[1].get_x())
            beside = (natural and minimum + counters + 6 <= x
                      and body.measure(Gtk.Orientation.VERTICAL, above)[1] + 18 > top)
            allocation.x = counters - 12 if beside else 0
            allocation.y = 0
            allocation.width = x + 6 - allocation.x if beside else notice_right + 12
            allocation.height = overlay.get_height() if beside else top + 6
        return True
