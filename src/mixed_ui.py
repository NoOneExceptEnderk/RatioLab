# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Stage navigation and wheel placement in the existing GTK workspace."""
from math import atan2, cos, degrees, dist, hypot, pi, radians, sin

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, Gtk, Pango

from component_geometry import project, ray
import gui_workflow


BODIES = {
    'planetary': ('standard', 'single_disc', 'cage', 'straight_arms', 'lobed', 'skeleton', 'split_cage'),
    'parallel': ('standard', 'hub', 'double_hub', 'webbed', 'perforated', 'spoked'),
}


def column(spacing=6):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def switch_schema(app, values, variant):
    """Keep the two overlapping planetary forms separate within this document."""
    from geometry import editor_defaults
    # Catalog selection replaces only 'variant', leaving even sun2 and the
    # ordinary RPM in place. Swap the complete draft, including exact sources.
    family = 'planetary'
    cached = getattr(app, 'inactive_planetary', None)
    app.inactive_planetary = dict(family=family, values={family: values},
                                  raw={family: app.raw_edits.get(family, {})},
                                  automatic={family: app.automatic_edits.get(family, [])})
    restored = cached['values'][family] if cached else editor_defaults(family, variant)
    restored['variant'] = variant
    app.values[family] = restored
    app.raw_edits[family] = cached['raw'].get(family, {}) if cached else {}
    app.automatic_edits[family] = cached['automatic'].get(family, []) if cached else []
    return restored


class StageEditor:
    def __init__(self, app, values, choice, selected):
        from mixed_train import options
        self.app = app
        self.count = int(values.get('stage_count', 3))
        self.selected = min(selected, self.count)
        self.buttons, self.speeds, self.panels, self.assembly = {}, {}, {}, {}
        self.choices, self.directions, self.kinds, self.hints = {}, {}, {}, {}
        self.top_buttons = {}
        self.results = []
        app.option_values = {'variant': 'mixed', 'stage_count': self.count}
        app.bushing_selectors, app.shaft_connection_fields, app.differential_selectors = {}, {}, {}
        app.io_selectors, app.io_role_selectors, app.io_mode_buttons = {}, {}, {}
        app.io_results, app.io_policy_note = [], None
        app.eccentric_design_box.set_visible(False)
        for key in ('bearings', 'hardware', 'shaft_connections', 'io'):
            app.sections[key][0].set_visible(False)
        while (child := app.io_box.get_first_child()):
            app.io_box.remove(child)

        geometry = app.sections['geometry'][1]
        assembly = app.sections['housing'][1]
        header = Gtk.Box(spacing=3)
        header.append(Gtk.Label(label='Power path', xalign=0, hexpand=True, css_classes=['field-label']))
        geometry.append(header)
        self.remove = Gtk.Button(label='−', sensitive=self.count > 1, tooltip_text='Remove last stage')
        self.add = Gtk.Button(label='+', sensitive=self.count < 4, tooltip_text='Add stage')
        for button, delta in ((self.remove, -1), (self.add, 1)):
            header.append(button)
            button.connect('clicked', self.resize, delta)
        path = column(2)
        geometry.append(path)
        self.tabs = Gtk.Box(homogeneous=True, css_classes=['linked'])
        assembly.append(self.tabs)
        self.tab_buttons = {}
        schema = options()
        for n in range(1, self.count+1):
            key = f'kind{n}'
            _, options_by_kind, default = schema[key]
            # Use the compact, translatable labels in the narrow sidebar.
            kinds = {name: name.capitalize() for name in options_by_kind}
            kind = self.kinds[n] = values.get(key, default)
            row = Gtk.Box(spacing=4)
            row.append(Gtk.Label(label=f'{n:02}  {kinds[kind]}', xalign=0, hexpand=True,
                                 ellipsize=Pango.EllipsizeMode.END, width_chars=1))
            speed = self.speeds[n] = Gtk.Label(label='—', ellipsize=Pango.EllipsizeMode.END,
                                              max_width_chars=12)
            row.append(speed)
            button = self.buttons[n] = Gtk.ToggleButton(child=row, css_classes=['flat'])
            tab = self.tab_buttons[n] = Gtk.ToggleButton(label=str(n), tooltip_text=f'Stage {n}')
            for control, group, box in ((button, self.buttons, path), (tab, self.tab_buttons, self.tabs)):
                if n > 1:
                    control.set_group(group[1])
                control.connect('clicked', lambda _, index=n: self.select(index))
                box.append(control)
            panel = self.panels[n] = column()
            body = self.assembly[n] = column()
            geometry.append(panel)
            assembly.append(body)
            self.choices[key] = choice(key, f'Stage {n} · type', kinds, default, panel)
            body_key = f'body{n}'
            _, bodies, _ = schema[body_key]
            allowed = {k: bodies[k] for k in BODIES[kind]}
            if values.get(body_key, 'standard') not in allowed:
                values[body_key] = 'standard'
            label = 'Carrier' if kind == 'planetary' else 'Wheel'
            self.choices[body_key] = choice(body_key, f'Stage {n} · {label}', allowed, 'standard', body)
            if n > 1:
                key = f'link{n}'
                _, links, default = schema[key]
                self.choices[key] = choice(key, 'Incoming connection', links, default, body)
        self.handle = WheelHandle(app, self.set_angle)

    def active_specs(self, specs):
        fields = {spec[0]: spec for spec in specs}
        keys = ['input_rpm']
        for n, kind in self.kinds.items():
            members = ('sun', 'planet', 'module', 'planets') if kind == 'planetary' else (
                'pinion', 'wheel', 'module', 'angle')
            keys.extend(f'{name}{n}' for name in members)
            if n > 1:
                keys.append(f'spacing{n}')
        keys.extend(('width', 'bore'))
        keys.extend(key for key in ('input_torque', 'efficiency') if key in fields)
        return [fields[key] for key in keys]

    @staticmethod
    def caption(key, fallback):
        return {'sun': 'Sun teeth', 'planet': 'Planet teeth', 'planets': 'Planets',
                'pinion': 'Pinion teeth', 'wheel': 'Wheel teeth', 'module': 'Module',
                'angle': 'Wheel angle', 'spacing': 'Stage spacing'}.get(key[:-1], fallback)

    def finish(self):
        self.app.motion_help.set_text('Set the first input in the motion bar. Each stage drives the next.')
        self.app.mount_help.set_text('Select a stage to edit its construction and incoming connection.')
        for n, panel in self.panels.items():
            if self.kinds[n] != 'parallel':
                continue
            directions = Gtk.Box(homogeneous=True, css_classes=['linked'])
            panel.insert_child_after(directions, self.app.field_containers[f'angle{n}'])
            top = self.top_buttons[n] = Gtk.Button(label='+Z', tooltip_text='Top view')
            top.connect('clicked', lambda _: self.app.canvas.view('top'))
            directions.append(top)
            for angle, arrow in zip((0, 90, 180, 270), '→↑←↓'):
                button = Gtk.Button(label=arrow, tooltip_text=f'{angle}°')
                self.directions[n, angle] = button
                button.connect('clicked', lambda _, a=angle: self.set_angle(a))
                directions.append(button)
            hint = self.hints[n] = gui_workflow.text('')
            panel.insert_child_after(hint, directions)
        self.select(self.selected)

    def resize(self, _, delta):
        count = self.count + delta
        if 1 <= count <= 4 and not self.app.busy:
            self.selected = count if delta > 0 else min(self.selected, count)
            self.app.rebuild_options({'stage_count': count})

    def select(self, index):
        self.selected = index
        for n in self.panels:
            self.panels[n].set_visible(n == index)
            self.assembly[n].set_visible(n == index)
            # Reuse the theme's colour-only accent without resizing the row.
            for label in self.buttons[n].get_child():
                if n == index:
                    label.add_css_class('bom-count')
                else:
                    label.remove_css_class('bom-count')
        self.buttons[index].set_active(True)
        self.tab_buttons[index].set_active(True)
        self.show_handle()

    def set_angle(self, angle):
        spin = self.app.inputs[f'angle{self.selected}']
        self.app.document.barrier()
        try:
            gui_workflow.set_numeric_value(spin, angle)
            self.app.changed(spin)
        finally:
            self.app.document.barrier()

    def update(self, design):
        self.results = design.analysis['kinematics']['stage_results'] if design else []
        for n, speed in self.speeds.items():
            if n > len(self.results):
                speed.set_text('—')
                self.buttons[n].set_tooltip_text(None)
                if n in self.hints:
                    self.hints[n].set_text('')
                continue
            stage = self.results[n-1]
            speed.set_text(f"{stage['output_rpm']:+.5g} rpm")
            self.buttons[n].set_tooltip_text(
                f"{stage['input_rpm']:+g} → {stage['output_rpm']:+g} rpm · i {stage['signed_ratio']:g}")
            if n in self.hints:
                radius = dist(stage['origin_xy'], stage['output_xy'])
                self.hints[n].set_text(f'{radius:g} mm between centres · Drag in assembled Top view.')
        self.show_handle()

    def show_handle(self):
        stage = self.results[self.selected-1] if self.selected <= len(self.results) else None
        self.handle.set_stage(stage if stage and stage['kind'] == 'parallel' else None)


class WheelHandle(Gtk.DrawingArea):
    """Only the projected grip is a GTK target. All other events reach GLArea."""
    dial_color = None

    def __init__(self, app, commit, *, host=None):
        super().__init__(visible=False, tooltip_text='Drag around the pinion · Esc to cancel')
        self.host = host or app
        self.app, self.view, self.commit = app, self.host.canvas, commit
        self.stage = self.anchor = self.angle = None
        self.set_cursor_from_name('grab')
        self.set_draw_func(self.draw_path)
        self.drag = Gtk.GestureDrag(button=1)
        self.drag.connect('drag-begin', self.begin)
        self.drag.connect('drag-update', self.move)
        self.drag.connect('drag-end', self.end)
        self.drag.connect('cancel', self.cancel)
        self.add_controller(self.drag)
        self.keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        self.keys.connect('key-pressed', self.key_pressed)
        self.host.win.add_controller(self.keys)
        self.handlers = [self.view.connect(signal, self.changed) for signal in
                         ('view-changed', 'display-state', 'inspection-state', 'motion-state')]
        overlay = self.host.preview_overlay
        overlay.add_overlay(self)
        # Keep navigation, tool panels and notices above the model annotation.
        self.insert_after(overlay, overlay.get_child())
        overlay.set_clip_overlay(self, True)

    def close(self):
        self.cancel()
        for handler in self.handlers:
            self.view.disconnect(handler)
        self.host.win.remove_controller(self.keys)
        self.host.preview_overlay.remove_overlay(self)

    def set_stage(self, stage):
        self.cancel()
        self.stage = stage
        self.set_visible(bool(stage))
        self.queue_draw()

    def changed(self, *_):
        self.queue_draw()

    def camera(self):
        v = self.view
        return (v.camera_center, v.camera_radius, v.zoom, v.yaw, v.tilt,
                v.get_width(), v.get_height(), v.roll)

    def available(self):
        v = self.view
        return (self.stage and v.motion_valid and not v.exploded and not v.section and
                not v.tooth_detail and v.inspection_phase is None and v.isolated_indices is None
                and not self.app.search_preview.get_visible() and abs(cos(v.tilt)) > .05)

    def point(self, angle=None, camera=None):
        s = self.stage
        x, y = s['output_xy']
        if angle is not None:
            radius = dist(s['origin_xy'], (x, y))
            x = s['origin_xy'][0] + radius*cos(radians(angle))
            y = s['origin_xy'][1] + radius*sin(radians(angle))
        return project((x, y, s['z_mm']), *(camera or self.camera()))

    def do_contains(self, x, y):
        return bool(self.available() and dist((x, y), self.point()) <= 14)

    def angle_text(self):
        return f'{self.angle:.2f}°'

    def draw_path(self, _, cr, width, height):
        if not self.available():
            return
        color = self.dial_color or self.view.palette['selection']
        camera = self.camera()
        cr.set_source_rgba(*color, .7)
        cr.set_line_width(1.5)
        cr.set_dash([4, 4])
        for a in range(0, 361, 4):
            cr.line_to(*self.point(a, camera))
        cr.stroke()
        cr.set_dash([])
        x, y = self.point(self.angle, camera)
        if self.angle is not None or self.dial_color:
            cr.move_to(*project((*self.stage['origin_xy'], self.stage['z_mm']), *camera))
            cr.line_to(x, y)
            cr.stroke()
            cr.move_to(x+13, y-10)
            cr.text_path(self.angle_text() if self.angle is not None else f'{self.start_angle:g}°')
            cr.set_line_width(3)
            cr.set_source_rgba(0, 0, 0, .8)
            cr.stroke_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.fill()
        cr.arc(x, y, 9, 0, 2*pi)
        cr.set_source_rgb(*color)
        cr.fill_preserve()
        cr.set_line_width(2)
        cr.set_source_rgb(1, 1, 1)
        cr.stroke()
        cr.arc(x, y, 3, 0, 2*pi)
        cr.fill()

    def begin(self, gesture, x, y):
        if self.do_contains(x, y) and not self.app.busy:
            self.anchor = self.point()
            self.set_cursor_from_name('grabbing')

    def move(self, gesture, dx, dy):
        if self.anchor is None or not self.available():
            return
        origin, direction = ray(self.anchor[0]+dx, self.anchor[1]+dy, *self.camera())
        t = (self.stage['z_mm']-origin[2])/direction[2]
        x, y = (origin[i]+t*direction[i]-self.stage['origin_xy'][i] for i in (0, 1))
        self.angle = round(degrees(atan2(y, x)) % 360, 10) if hypot(x, y) > 1e-8 else None
        self.queue_draw()

    def end(self, gesture, dx, dy):
        if self.anchor is not None and self.available() and hypot(dx, dy) > 2:
            self.move(gesture, dx, dy)
            angle = self.angle
            self.cancel()
            if angle is not None:
                self.commit(angle)
        else:
            self.cancel()

    def cancel(self, *_):
        self.anchor = self.angle = None
        self.set_cursor_from_name('grab')
        self.queue_draw()

    def key_pressed(self, _, key, code, state):
        if self.anchor is not None and key == Gdk.KEY_Escape:
            self.cancel()
            return True
        return False
