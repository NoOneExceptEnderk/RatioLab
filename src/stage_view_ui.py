# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""The manager's independent camera and live roll controls."""
from itertools import product
from math import atan2, hypot, radians

from gi.repository import Gdk, GLib, Gtk

from collision_geometry import sub
from gui_workflow import CATALOG
from language_ui import accessible_label
from preview3d import Preview3D
from ratio_display import ratio_parts
from stage_ui import PlacementHandle, button
from view_navigation import orientation, rotate
from workspace_ui import WorkspacePlane, workspace_glyph
import theme_preferences


class ManagerHandle(PlacementHandle):
    """Keep the exact editor and scale in step with the projected grip."""
    def key_pressed(self, controller, key, code, state):
        if self.has_focus() and key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.host.ui.angle.grab_focus()
            return True
        return super().key_pressed(controller, key, code, state)

    def move(self, gesture, dx, dy):
        super().move(gesture, dx, dy)
        if self.angle is not None:
            self.host.readout(self.angle)
        elif self.anchor is not None:
            self.host.reset_readout()

    def cancel(self, *_):
        restore = self.anchor is not None
        super().cancel()
        if restore:
            self.host.reset_readout()


class StageView:
    def __init__(self, ui):
        self.ui, self.win = ui, ui.manager
        self.body = Gtk.Box(vexpand=True)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self.body.append(main)
        self.canvas = c = Preview3D()
        c.set_size_request(320, 220)
        c.workspace_plane = True
        c.phase_marks = 'none'
        c.yaw, c.tilt = -1.24, -1.22
        self.pick_handler = c.connect('component-click', ui.pick)
        ui.watch_neighbours(c)
        self.preview_overlay = overlay = Gtk.Overlay(child=c)
        self.plane = WorkspacePlane(self)
        self.plane.append(overlay)
        self.return_view = None
        self.view_handler = c.connect('view-changed', self.view_changed)
        main.append(self.plane)
        self.handle = ManagerHandle(ui.app, self.commit, host=self)
        self.handle.set_focusable(True)

        modes = Gtk.Box(spacing=4, halign=Gtk.Align.START, valign=Gtk.Align.START,
                        css_classes=['stage-tools'])
        self.show_all = button('All stages', lambda: ui.select(ui.active, overview=True))
        self.isolate = button('Isolate stage', lambda: ui.select(ui.active))
        modes.append(self.show_all)
        modes.append(self.isolate)
        overlay.add_overlay(modes)
        camera = Gtk.Box(spacing=4, halign=Gtk.Align.END, valign=Gtk.Align.START,
                         css_classes=['stage-tools'])
        self.dial = Gtk.ToggleButton(label='Dial', active=True, css_classes=['stage-dial'])
        self.dial.connect('toggled', lambda w: self.handle.set_visible(w.get_active() and bool(self.handle.stage)))
        camera.append(self.dial)
        self.axial = button('On axis', self.on_axis)
        camera.append(self.axial)
        for glyph, label, action in [('fit', 'Fit model in the current orientation', self.fit),
                                     ('home', 'Isometric view and fit', lambda: c.view('iso'))]:
            control = button('', action)
            control.set_child(workspace_glyph(glyph, control))
            control.set_tooltip_text(label)
            accessible_label(ui.app, control, label)
            camera.append(control)
        overlay.add_overlay(camera)
        self.neighbours = Gtk.Box(spacing=10, halign=Gtk.Align.START, valign=Gtk.Align.END,
                                  css_classes=['stage-tools'])
        for check in ui.neighbours.values():
            self.neighbours.append(check)
        overlay.add_overlay(self.neighbours)
        self.rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=['stage-rail'])
        main.append(self.rail)
        self.body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.controls = page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7,
                                       css_classes=['stage-controls'])
        self.body.append(Gtk.ScrolledWindow(child=page, min_content_width=350,
                                             hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.ordinal = Gtk.Label(xalign=0, css_classes=['stage-accent'])
        self.name = Gtk.Label(wrap=True, width_chars=1, xalign=0, css_classes=['settings-page-title'])
        page.append(self.ordinal)
        page.append(self.name)
        self.values = []
        for caption in ('Local ratio', 'Input speed', 'Output speed'):
            row = Gtk.Box(spacing=6)
            row.append(Gtk.Label(label=caption, xalign=0, hexpand=True, css_classes=['muted']))
            value = Gtk.Label(xalign=1)
            row.append(value)
            self.values.append(value)
            page.append(row)
        page.append(Gtk.Separator())
        self.shafts = Gtk.CheckButton(label='Interstage shafts')
        self.shafts.connect('toggled', lambda *_: self.sync_neighbours())
        self.spans = Gtk.Label(xalign=0, css_classes=['muted'])
        self.presets = {}
        self.last_frame = None
        self.show_handler = self.win.connect('show', self.dim)
        self.hide_handler = self.win.connect('hide', self.hide)
        self.keys = keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key_pressed)
        self.win.add_controller(keys)
        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -180., 180., .01)
        self.slider.set_draw_value(False)
        self.slider.set_digits(8)
        self.slider.set_has_origin(False)
        accessible_label(ui.app, self.slider, 'Angle (°)')
        for mark in range(-180, 181, 90):
            self.slider.add_mark(mark, Gtk.PositionType.BOTTOM, f'{mark}°')
        self.updating = self.free = self.cancelled = False
        self.slide = self.pending = None
        self.finish_source = 0
        self.slider_handler = self.slider.connect('value-changed', self.slide_changed)
        # Observe rather than claim GtkScale's own drag; a GestureClick can
        # be cancelled by the scale when the thumb starts moving.
        self.events = events = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        events.connect('event', self.scale_event)
        self.slider.add_controller(events)

    def dispose(self):
        self.handle.close()
        self.win.remove_controller(self.keys)
        self.slider.remove_controller(self.events)
        self.win.disconnect(self.show_handler)
        self.win.disconnect(self.hide_handler)
        self.canvas.disconnect(self.pick_handler)
        self.canvas.disconnect(self.view_handler)
        self.slider.disconnect(self.slider_handler)

    def dim(self, *_):
        plane = self.ui.app.workspace_plane
        self.opacity = plane.get_opacity()
        plane.set_opacity(.45)

    def hide(self, *_):
        self.ui.app.workspace_plane.set_opacity(self.opacity)
        self.finish_slide(bool(self.finish_source))
        self.handle.cancel()
        self.canvas.cancel_camera_transition()
        if self.canvas.design:
            self.ui.manager_view = dict(frame=self.last_frame, camera=self.canvas.camera_state(),
                                        editor=(self.ui.app.document.token, self.ui.active),
                                        angle=self.ui.angle.get_text(),
                                        dial=self.dial.get_active(), shafts=self.shafts.get_active())
        self.leave_axis()
        self.canvas.set_design(None)
        self.last_frame = None

    def key_pressed(self, _, key, *_args):
        if key != Gdk.KEY_Escape:
            return False
        if self.slide is not None:
            self.cancelled = True
            self.reset_readout()
            self.handle.cancel()
        elif self.handle.anchor is not None:
            self.handle.cancel()
        else:
            self.win.close()
        return True

    def view_changed(self, canvas, name):
        if name != 'axial':
            self.leave_axis()
        self.plane.queue_draw()

    def leave_axis(self):
        self.return_view = None
        self.axial.remove_css_class('selected')

    def on_axis(self):
        c = self.canvas
        c.cancel_camera_transition()
        if self.return_view is not None:
            c.yaw, c.tilt, c.roll, c.zoom, c.pan_offset = self.return_view
            c.emit('view-changed', 'custom')
            c.queue_render()
        else:
            self.return_view = (c.yaw, c.tilt, c.roll, c.zoom, c.pan_offset)
            self.axial.add_css_class('selected')
            self.align_axis()

    def align_axis(self):
        # Looking down the input axis, zero points right and positive angles
        # turn counterclockwise, even when the previous stage turns the axis.
        c, grip = self.canvas, self.handle
        c.yaw, c.tilt = orientation(grip.axis)
        x, y, _ = rotate(grip.arm, c.yaw, c.tilt)
        c.roll = radians(grip.start_angle) - atan2(y, x)
        c.pan_offset = sub(grip.origin, c.camera_target)
        # Fit the whole sweep about the shaft, rather than only the current
        # angle about the centre of the model's bounding box.
        extent = max(hypot(*rotate(sub(corner, grip.origin), c.yaw, c.tilt)[:2])
                     for corner in product(*zip(*c.framing_bounds)))
        c.zoom = min(8., .88*c.base_camera_radius/max(extent, hypot(*grip.arm)))
        c.emit('view-changed', 'axial')
        c.queue_render()

    def fit(self):
        c = self.canvas
        c.cancel_camera_transition()
        c.pan_offset = (0., 0., 0.)
        c.zoom = 1.15 if self.ui.overview else 1.
        c.emit('view-changed', 'custom')
        c.queue_render()

    def sync(self, valid):
        ui, c = self.ui, self.canvas
        main = ui.app.canvas
        self.finish_slide(False)
        self.handle.set_stage(None)
        for widget in (self.show_all, self.isolate, self.dial, self.axial, self.slider, self.shafts, c):
            widget.set_sensitive(valid)
        self.neighbours.set_visible(not ui.overview)
        for widget, selected in ((self.show_all, ui.overview), (self.isolate, not ui.overview)):
            if selected:
                widget.add_css_class('selected')
            else:
                widget.remove_css_class('selected')
        self.ordinal.set_text(f'Stage {ui.active+1} of {len(ui.rows)}')
        self.name.set_text(CATALOG[ui.rows[ui.active]['family']][0])
        self.sync_snap()
        if not valid:
            self.leave_axis()
            for label in self.values:
                label.set_text('—')
            self.spans.set_text('')
            c.set_design(None)
            self.last_frame = None
            return
        self.plane.major_grid = ui.app.workspace_plane.major_grid
        c.set_theme(main.theme, main.palette)
        c.palette['selection'] = ui.app.workspace_plane.accent
        colors = theme_preferences.palette(main.theme, ui.app.workspace_preferences.get('theme_customizations'))
        self.handle.dial_color = theme_preferences.rgb(colors['warning'])
        c.finish_matrix = main.finish_matrix
        if c.design is not main.design or c.scene is not main.scene:
            c.set_design(main.design, prepared_scene=main.scene)
        c.set_mouse_navigation(main.mouse_navigation)
        c.rotation_speed, c.zoom_speed, c.invert_zoom = main.rotation_speed, main.zoom_speed, main.invert_zoom
        c.motion_enabled = main.motion_enabled
        # A newly bound project may not have painted its first frame yet.
        # Both views use the same per-axis offsets after a rate reversal.
        c.motion_plan = main.motion_plan
        c.motion_phase = main.rendered_phase if main.motion_playing else main.motion_phase
        c.stage_bounds = main.stage_bounds
        chain = c.design.analysis['stage_chain']
        row = chain['stages'][ui.active]
        c.stage_highlight = set(row['part_indices'])
        self.handle.configure(row, ui.rows[ui.active]['angle'])
        self.handle.set_visible(self.dial.get_active() and bool(self.handle.stage))
        self.reset_readout()
        self.sync_neighbours()
        self.values[0].set_text(''.join(ratio_parts(row['signed_ratio'])))
        self.values[1].set_text(f"{row['input_rpm']:+.6g} rpm")
        self.values[2].set_text(f"{row['output_rpm']:+.6g} rpm")
        self.spans.set_text('\n'.join(
            f"{link['from']+1:02} → {link['to']+1:02}      {link['length_mm']:.3f} mm"
            for link in chain['links'] if ui.active in (link['from'], link['to'])))
        frame = (len(ui.rows), None if ui.overview else ui.active)
        saved = ui.manager_view
        if self.last_frame is None and saved and saved['frame'] == frame:
            if saved['editor'] == (ui.app.document.token, ui.active):
                ui.angle.set_text(saved['angle'])
            self.dial.set_active(saved['dial'])
            self.shafts.set_active(saved['shafts'])
            c.apply_camera_frame(saved['camera'])
            c.cancel_camera_transition()
        elif self.return_view is not None:
            self.align_axis()
        elif frame != self.last_frame:
            self.fit()
        self.last_frame = frame
        self.plane.queue_draw()

    def sync_neighbours(self):
        ui, c = self.ui, self.canvas
        if not c.design or c.design is not ui.app.canvas.design:
            return
        shafts = set()
        for link in c.design.analysis['stage_chain']['links']:
            if ui.active in (link['from'], link['to']):
                side = 'next' if ui.active == link['from'] else 'previous'
                if ui.overview or ui.neighbours[side].get_active():
                    shafts.add(link['part_index'])
        c.selected_indices = tuple(shafts) if self.shafts.get_active() else ()
        c.stage_focus = None if ui.overview else c.stage_highlight | shafts
        c.stage_context = ui.app.canvas.stage_context.copy()
        c.queue_render()

    def sync_snap(self):
        step = self.ui.app.workspace_preferences['stage_increment']
        active = self.ui.snap.get_active()
        for value, widget in self.presets.items():
            if active and value == step:
                widget.add_css_class('selected')
            else:
                widget.remove_css_class('selected')
        self.slider.set_increments(step if active else 1., 90.)
        self.handle.queue_draw()

    def reset_readout(self):
        if self.ui.multiple and self.ui.active < len(self.ui.rows):
            self.readout(self.handle.start_angle, str(self.ui.rows[self.ui.active]['angle']))

    def readout(self, angle, text=None):
        self.updating = True
        try:
            self.ui.angle.set_text(text if text is not None else str(self.handle.graphical_angle(angle)))
            self.slider.set_value(angle if -180 <= angle <= 180 else (angle+180) % 360-180)
        finally:
            self.updating = False

    def commit(self, angle):
        self.ui.set_angle(str(self.handle.graphical_angle(angle)))

    def begin_slide(self):
        if self.finish_source:
            self.finish_slide(True)
        if self.slide is None:
            self.handle.cancel()
            self.slide = (self.canvas.design, self.ui.active)
            self.cancelled = False

    def finish_slide(self, commit):
        if self.finish_source:
            GLib.source_remove(self.finish_source)
            self.finish_source = 0
        if self.slide is None:
            return
        design, index = self.slide
        angle = self.pending
        self.slide = self.pending = None
        self.handle.cancel()
        if (commit and not self.cancelled and angle is not None and
                design is self.ui.app.design and index == self.ui.active):
            self.commit(angle)
        elif self.ui.multiple and design is self.canvas.design and index == self.ui.active:
            self.reset_readout()

    def scale_event(self, controller, event):
        event = event or controller.get_current_event()
        if not event:
            return False
        self.free = bool(event.get_modifier_state() & Gdk.ModifierType.SHIFT_MASK)
        kind = event.get_event_type()
        if kind in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.TOUCH_BEGIN):
            self.begin_slide()
        elif kind in (Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.TOUCH_END):
            # GtkScale can deliver its last changed value during the release.
            if not self.finish_source:
                def release():
                    self.finish_source = 0
                    self.finish_slide(True)
                    return GLib.SOURCE_REMOVE
                self.finish_source = GLib.idle_add(release, priority=GLib.PRIORITY_DEFAULT)
        elif kind in (Gdk.EventType.TOUCH_CANCEL, Gdk.EventType.GRAB_BROKEN):
            self.finish_slide(False)
        return False

    def slide_changed(self, slider):
        if self.updating or not self.canvas.design:
            return
        if self.slide is not None and self.cancelled:
            self.reset_readout()
            return
        grip, ui = self.handle, self.ui
        # Move within the displayed turn without discarding the exact whole
        # turns in a typed angle. The grip snaps on the absolute input grid.
        angle = slider.get_value()
        if grip.start_angle > 180:
            angle += 360
        elif grip.start_angle < -180:
            angle -= 360
        grip.snapping = ui.snap.get_active() and not self.free
        if grip.snapping:
            angle = grip.snap_angle(angle)
        if self.slide is None:
            self.commit(angle)
            return
        if self.pending == angle:
            return
        self.pending = None
        try:
            grip.preview_angle(self.canvas.design, angle)
        except ValueError as error:
            grip.cancel()
            self.reset_readout()
            ui.hint.set_text(str(error))
            return
        grip.angle = self.pending = angle
        self.readout(angle)
        self.canvas.queue_render()
        grip.queue_draw()
