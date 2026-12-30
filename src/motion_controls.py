# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Single viewport transport bar and a speed-adjustment popover."""
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib, Gdk, Graphene, Pango
from math import isfinite, degrees, radians, pi
from gui_workflow import (set_numeric_value, numeric_value,
                          _track_numeric_entry, _normalize_numeric_entry)


SLIDER_MAX_RPM = 1000


def scale_rpm(value):
    """Only the thumb is limited. The signed project RPM stays exact."""
    return min(abs(float(value)), SLIDER_MAX_RPM)


def _opposite_rpm(value):
    from precise_numbers import from_text, source
    text = source(value)
    if isinstance(text, str):
        text = text.strip()
        return from_text(text[1:] if text.startswith('-') else '-' + text.removeprefix('+'))
    return -value


class PhaseScale(Gtk.Scale):
    """Keep stripe position continuous on the display clock, independent of seeking."""
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL,
                         adjustment=Gtk.Adjustment(lower=0, upper=360, step_increment=.1, page_increment=10))
        self.stripe_offset = 0.
        self.stripe_speed = 0.
        self.stripe_playing = False
        self._stripe_time = None
        self._stripe_tick = 0
        self.connect('map', lambda *_: self._watch_stripes())
        self.connect('unmap', lambda *_: self._stop_stripes())

    def _advance_stripes(self, now):
        if self._stripe_time is not None:
            self.stripe_offset = (self.stripe_offset + self.stripe_speed * max(0, now-self._stripe_time)) % 28
        self._stripe_time = max(now, self._stripe_time) if self._stripe_time is not None else now

    def _stop_stripes(self):
        if self._stripe_tick:
            self.remove_tick_callback(self._stripe_tick)
            self._stripe_tick = 0
        self._stripe_time = None

    def _watch_stripes(self):
        # This explicitly requested playback indicator follows Play/RPM,
        # independently of optional desktop transition animations.
        active = self.get_mapped() and self.stripe_playing and self.stripe_speed > 0
        if active and not self._stripe_tick:
            self._stripe_time = GLib.get_monotonic_time()/1000000
            self._stripe_tick = self.add_tick_callback(self._stripe_frame)
        elif not active:
            self._stop_stripes()
        self.queue_draw()

    def _stripe_frame(self, widget, clock):
        self._advance_stripes(clock.get_frame_time()/1000000)
        self.queue_draw()
        return True

    def set_stripes(self, playing, rpm):
        # Integrate the old speed first; changing RPM never resets the pattern.
        if self._stripe_tick:
            self._advance_stripes(GLib.get_monotonic_time()/1000000)
        speed = abs(rpm)
        # Visible at low RPM, the same 35 px/s at 60 RPM, bounded below 70 px/s.
        self.stripe_speed = 7+63*speed/(speed+75) if speed else 0
        self.stripe_playing = playing
        self._watch_stripes()

    def do_snapshot(self, snapshot):
        Gtk.Scale.do_snapshot(self, snapshot)
        if not self.stripe_playing:
            return
        rect = self.get_range_rect()
        x, width = rect.x, rect.width
        y, height = rect.y+(rect.height-8)/2, 8
        if width <= 0:
            return
        bounds = Graphene.Rect()
        bounds.init(x, y, width, height)
        cr = snapshot.append_cairo(bounds)
        cr.arc(x+width-4, y+4, 4, -pi/2, pi/2)
        cr.arc(x+4, y+4, 4, pi/2, 3*pi/2)
        cr.close_path()
        cr.clip()
        _, color = self.get_style_context().lookup_color('rl_accent')
        cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        cr.paint()
        cr.set_source_rgba(color.red*.8, color.green*.8, color.blue*.8, color.alpha)
        for start in range(-28, width+28, 28):
            left = x+start+self.stripe_offset
            cr.move_to(left, y)
            cr.line_to(left+14, y)
            cr.line_to(left+22, y+height)
            cr.line_to(left+8, y+height)
            cr.close_path()
        cr.fill()


def _stable_slot(widget, reserves):
    """Reserve all text states without letting live captions resize the row."""
    parent, previous = widget.get_parent(), widget.get_prev_sibling()
    parent.remove(widget)
    stack = Gtk.Stack(hhomogeneous=True, vhomogeneous=True)
    stack.add_named(widget, 'value')
    for index, reserve in enumerate(reserves):
        stack.add_named(reserve, str(index))
    stack.set_visible_child_name('value')
    parent.insert_child_after(stack, previous)
    return stack


def install(app, container):
    app.motion_bar=container
    container.set_spacing(6)
    transport = Gtk.Box(spacing=7,css_classes=['motion-transport-row'])
    container.append(transport)
    row = Gtk.Box(spacing=7,css_classes=['motion-input-row'])
    container.append(row)
    from field_correction_ui import limit_button
    app.motion_limit_feedback = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=['motion-input-error'])
    container.append(app.motion_limit_feedback)
    app.motion_limit_button = limit_button(app, 'input_rpm')
    container.append(app.motion_limit_button)
    play = Gtk.Button(label='Play',css_classes=['motion-play'])
    app.motion_play = app.quick_play = play
    transport.append(play)
    def toggle(_):
        if not app.canvas.motion_playing and not app.canvas.mixed_stages and app.view_options['exploded'].get_active():
            app.view_options['exploded'].set_active(False)
        app.canvas.set_motion_playing(not app.canvas.motion_playing)
    play.connect('clicked', toggle)
    caption = Gtk.Label(label='Input speed', css_classes=['muted'])
    app.motion_caption = caption
    row.append(caption)
    entry = Gtk.Entry(css_classes=['motion-rate'])
    entry.set_enable_undo(False)
    _track_numeric_entry(entry)
    entry.set_width_chars(7)
    entry.set_max_width_chars(7)
    entry.set_alignment(1)
    entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
    entry.set_tooltip_text('Precise input speed. Press Enter or leave the field to apply; decimals and decimal commas are accepted.')
    rate_display = Gtk.Stack(hhomogeneous=True, vhomogeneous=True)
    rate_display.add_named(entry, 'value')
    rate_preview = Gtk.Label(xalign=1, margin_end=9, width_chars=7)
    rate_display.add_named(rate_preview, 'preview')
    row.append(rate_display)
    app.motion_rate_preview = rate_preview
    app.motion_rate_display = rate_display
    app.motion_speed_text = entry
    unit = Gtk.Label(label='rpm', css_classes=['muted'])
    app.motion_unit = unit
    row.append(unit)
    slider_row = Gtk.Box(spacing=8)
    row.append(slider_row)
    slider_row.set_hexpand(True)
    from workspace_ui import workspace_glyph
    direction = Gtk.ToggleButton(css_classes=['motion-direction'], valign=Gtk.Align.CENTER)
    direction_icon = workspace_glyph('rotation-positive', direction)
    direction_icon.set_size_request(24, 24)
    direction_icon.set_halign(Gtk.Align.CENTER)
    direction_icon.set_valign(Gtk.Align.CENTER)
    direction.set_child(direction_icon)
    direction.connect('notify::tooltip-text', lambda button, *_: button.update_property(
        [Gtk.AccessibleProperty.LABEL], [button.get_tooltip_text()]))
    direction.set_tooltip_text('Reverse input rotation')
    app.motion_direction = direction
    slider_row.append(direction)
    slider_row.append(Gtk.Label(label='0', css_classes=['muted']))
    slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, SLIDER_MAX_RPM, 1)
    slider.set_increments(1, 100)
    slider.set_draw_value(False)
    slider.set_valign(Gtk.Align.CENTER)
    slider.set_hexpand(True)
    app.motion_speed = slider
    slider.add_css_class('motion-scale')
    slider_row.append(slider)
    slider_row.append(Gtk.Label(label=str(SLIDER_MAX_RPM), css_classes=['muted']))
    reset = Gtk.Button(label='Initial pose',css_classes=['flat'])
    app.motion_reset = reset
    transport.insert_child_after(reset,play)
    reset.connect('clicked', lambda _: app.canvas.reset_motion())
    status = Gtk.Label(xalign=1, css_classes=['muted'])
    transport.append(status)
    app.playback_hint = status
    _stable_slot(status, [Gtk.Label(label='Playing', xalign=1, css_classes=['muted'])])
    app.motion_phase_label = Gtk.Label(xalign=0, css_classes=['muted','motion-phase'])
    transport.insert_child_after(app.motion_phase_label,reset)
    phase_reserves = [Gtk.Label(label='Reference phase · 359.9°', xalign=0, css_classes=['muted','motion-phase'])
                      for _ in range(2)]
    digits = Pango.AttrList()
    digits.insert(Pango.attr_font_features_new('tnum'))
    for label in (app.motion_phase_label, *phase_reserves):
        label.set_attributes(digits)
    phase_readout = _stable_slot(app.motion_phase_label, phase_reserves)
    phase_reserve_text = None
    phase_reserve_plan = None
    phase = PhaseScale()
    phase.set_draw_value(False)
    phase.set_hexpand(True)
    phase.set_size_request(120, -1)
    phase.set_tooltip_text('Drag to pause and inspect the preview phase. RPM and project data stay unchanged.')
    phase.add_css_class('motion-phase-scale')
    transport.insert_child_after(phase, phase_readout)
    app.motion_phase = phase
    connections = Gtk.Button(label='I/O', css_classes=['flat','motion-connections'])
    connections.set_tooltip_text('I/O connections')
    app.motion_connections=connections
    connections.connect('clicked', lambda _: __import__('gui_workflow').show_page(app,'motion'))
    transport.append(connections)
    from workspace_ui import decorate_action
    play_wrapper = decorate_action(play,'play',vector=True)
    play_reserves = [Gtk.Button(label=text, css_classes=['motion-play']) for text in ('Play','Pause')]
    for reserve in play_reserves:
        reserve.get_child().set_margin_start(22)
    _stable_slot(play_wrapper, play_reserves)
    decorate_action(reset,'reset',vector=True)
    decorate_action(connections,'io',vector=True)
    def play_icon(*_):
        play.workspace_icon.glyph_name='pause' if play.get_label()=='Pause' else 'play'
        play.workspace_icon.queue_draw()
    play.connect('notify::label',play_icon)
    def adaptive_spacing(*_):
        scale=app.text_size.get_selected()
        for name,active in (('enlarged-transport',scale>0),('compact-transport',scale==2)):
            if active:container.add_css_class(name)
            else:container.remove_css_class(name)
        container.set_spacing(4 if scale==2 else 6)
    app.text_size.connect('notify::selected',adaptive_spacing)
    adaptive_spacing()
    phase_text_time = [0]
    phase_syncing = False
    def show_phase(*_):
        nonlocal phase_reserve_text, phase_reserve_plan
        now = GLib.get_monotonic_time()
        # Text layout need not run at the model's frame rate. Keep the model
        # on every display tick and refresh its readout at most ten times/s.
        if app.canvas.motion_playing and now-phase_text_time[0] < 100000:return True
        phase_text_time[0] = now
        if app.canvas.design and app.canvas.design.family == 'rack':
            from io_controls import update_rack_travel
            position = app.canvas.motion_plan.matrix(1, app.canvas.motion_phase)[12]
            text = f'Rack travel · {position:+.3f} mm'
            update_rack_travel(app, position)
        else:
            text = f'Reference phase · {degrees(app.canvas.motion_phase)%360:.1f}°'
        if app.canvas.motion_plan is not phase_reserve_plan and app.canvas.design and app.canvas.design.family=='rack':
            limit = max(map(abs, app.canvas.design.analysis['rack']['travel_limits_mm']))
            reserves = (f'Rack travel · {limit:+.3f} mm', f'Rack travel · {-limit:+.3f} mm')
        elif app.canvas.motion_plan is not phase_reserve_plan:
            reserves = ('Reference phase · 359.9°',)*2
        else:
            reserves = phase_reserve_text
        if reserves != phase_reserve_text:
            for label, value in zip(phase_reserves, reserves):label.set_text(value)
            phase_reserve_text = reserves
        phase_reserve_plan = app.canvas.motion_plan
        if app.motion_phase_label.get_text()!=text:app.motion_phase_label.set_text(text)
        nonlocal phase_syncing
        if not phase_syncing:
            phase_syncing = True
            try:
                limits = app.canvas.motion_plan.phase_limits if app.canvas.motion_plan else None
                low, high = tuple(map(degrees, limits)) if limits and limits[1] > limits[0] else (0, 360)
                phase.set_range(low, high)
                value = degrees(app.canvas.motion_phase)
                phase.set_value(value if limits or 0 <= value <= 360 else value % 360)
            finally:phase_syncing = False
        return True
    def seek_phase(widget):
        nonlocal phase_syncing
        if phase_syncing:return
        target = radians(widget.get_value())
        phase_syncing = True
        try:app.canvas.seek_motion_phase(target)
        finally:phase_syncing = False
        phase_text_time[0] = 0
        show_phase()
    phase.connect('value-changed', seek_phase)
    def phase_accessibility(label, *_):
        text = label.get_text()
        phase.update_property([Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.VALUE_TEXT],
                              [text.split('·')[0].strip(), text])
    app.motion_phase_label.connect('notify::label', phase_accessibility)
    phase_tick=[0]
    def phase_watch(*_):
        phase_text_time[0] = 0
        if app.canvas.motion_playing and not phase_tick[0]:
            phase_tick[0]=app.motion_phase_label.add_tick_callback(show_phase)
        elif not app.canvas.motion_playing and phase_tick[0]:
            app.motion_phase_label.remove_tick_callback(phase_tick[0]);phase_tick[0]=0
        show_phase()
    app.canvas.connect('motion-state',phase_watch)
    app.motion_phase_label.connect('unrealize',lambda *_: app.motion_phase_label.remove_tick_callback(phase_tick[0]) if phase_tick[0] else None)
    show_phase()
    error = Gtk.Label(xalign=0, wrap=True, css_classes=['motion-input-error'])
    error.set_visible(False)
    app.motion_rate_error = error
    app.motion_rate_editing = False
    app.motion_input_invalid = False
    drag_time = None
    drag_group = None
    drag_source = None
    preview_value = None
    finish_source = 0
    finish_commit = True
    def show_value(value):
        app.motion_syncing = True
        set_numeric_value(entry, value)
        if value:
            direction.set_active(value < 0)
        app.motion_syncing = False
    def apply_rate(value, *, sync_slider=True):
        low, high = getattr(app, 'motion_rate_limits', (0, 100000))
        if not isfinite(value) or not low <= value <= high:
            raise ValueError(f'Enter a value between {low:g} and {high:g} {unit.get_text()}.')
        app.motion_rate_editing = False
        app.motion_input_invalid = False
        entry.remove_css_class('field-error')
        error.set_visible(False)
        if sync_slider:
            app.motion_syncing = True
            slider.set_value(scale_rpm(value))
            app.motion_syncing = False
        show_value(value)
        if not value and getattr(app, 'tabs', None) and app.tabs.active:
            app.tabs.active.view['reverse_at_zero'] = direction.get_active()
        if hasattr(app, 'motion_rpm'):
            app.motion_rpm = value
            app.apply_motion_rate(drag_group or (app.family, 'input_rpm'),now=drag_time)
        else:
            app.canvas.set_motion_speed(value / 12)
    def commit(*args):
        if not app.motion_rate_editing:
            return
        try:
            low, high = getattr(app, 'motion_rate_limits', (0, 100000))
            _normalize_numeric_entry(entry, low=low, high=high)
            try:
                value = numeric_value(entry)
            except ValueError:
                raise ValueError('Enter a valid number, for example 125.5.')
            low, high = getattr(app, 'motion_rate_limits', (0, 100000))
            _normalize_numeric_entry(entry, low=low, high=high)
            apply_rate(value)
        except ValueError as exc:
            app.motion_input_invalid = True
            if (getattr(app, 'stage_ui', None) and app.stage_ui.rows and not app.project_restoring
                    and app.document.current.get('pending_stage') == app.stage_ui.active):
                app.reconcile_project(app.document.token)
            if hasattr(app, 'field_correction'):
                app.field_correction.offer(exc)
            app.error_field = 'input_rpm'
            entry.add_css_class('field-error')
            error.set_text(str(exc))
            app.motion_notice_message = str(exc)
            error.set_visible(True)
            if hasattr(app, 'update_preview_notices'):
                app.update_preview_notices()
                app.status.remove_css_class('error')
                app.status_text('')
            for name in ('export_menu','send_btn','fusion_send_btn'):
                action=getattr(app,name,None)
                if action is not None:action.set_sensitive(False)
    app.commit_motion_rate = commit
    def editing(*args):
        if not getattr(app, 'motion_syncing', False) and not getattr(entry, '_numeric_setting', False):
            app.motion_rate_editing = True
            if not app.building:
                app.project_changed((app.family, 'input_rpm'))
                if hasattr(app, 'field_correction'):
                    app.field_correction.edited('input_rpm')
                    try:
                        rate = numeric_value(entry)
                    except ValueError:
                        return
                    low, high = app.motion_rate_limits
                    if not low <= rate <= high:
                        app.field_correction.offer(ValueError())
    entry.connect('changed', editing)
    entry.connect('activate', commit)
    focus = Gtk.EventControllerFocus()
    focus.connect('leave', commit)
    entry.add_controller(focus)
    def slider_changed(widget):
        if getattr(app, 'motion_syncing', False):return
        nonlocal preview_value, drag_source
        value = round(widget.get_value()) * (-1 if direction.get_active() else 1)
        if drag_group is not None:
            if preview_value is None:
                drag_source = (app.family, app.document.token if hasattr(app, 'document') else None)
            preview_value = value
            rate_preview.set_text(str(value))
            rate_display.set_visible_child_name('preview')
            slider.update_property([Gtk.AccessibleProperty.VALUE_TEXT], [f'{value} rpm'])
            return
        # Keep the pointer's continuous position on the scale.
        # Reapplying the rounded RPM here makes its thumb jump at low speeds.
        if (value != getattr(app, 'motion_rpm', None)
                or app.motion_rate_editing or app.motion_input_invalid):
            apply_rate(value, sync_slider=False)
    slider.connect('value-changed', slider_changed)
    def begin_drag(*args):
        nonlocal drag_time, drag_group
        if finish_source:end_drag(commit=finish_commit)
        if drag_group is not None:return
        if app.motion_rate_editing:commit()
        drag_time = GLib.get_monotonic_time()/1000000
        drag_group = (app.family, 'input_rpm', object())
        if hasattr(app,'document'):app.document.barrier()
    def end_drag(*args, commit=True):
        nonlocal drag_time, drag_group, drag_source, preview_value, finish_source
        if finish_source:
            GLib.source_remove(finish_source);finish_source=0
        active=drag_group is not None
        if not active:return
        source=(app.family,app.document.token if hasattr(app,'document') else None)
        value=preview_value
        accepted=False
        try:
            if (commit and value is not None and source==drag_source
                    and not app.building and not getattr(app,'project_restoring',False)):
                if value!=getattr(app,'motion_rpm',None) or app.motion_rate_editing or app.motion_input_invalid:
                    apply_rate(value,sync_slider=False)
                accepted=True
        finally:
            drag_time=drag_group=drag_source=preview_value=None
            rate_display.set_visible_child_name('value')
            if not accepted:
                app.motion_syncing=True
                try:slider.set_value(scale_rpm(app.motion_rpm if hasattr(app,'motion_rpm') else 12*app.canvas.motion_speed))
                finally:app.motion_syncing=False
            slider.update_property([Gtk.AccessibleProperty.VALUE_TEXT],
                                   [f'{app.motion_rpm if hasattr(app,"motion_rpm") else 12*app.canvas.motion_speed} rpm'])
        if hasattr(app,'document'):app.document.barrier()
        if hasattr(app,'flush_motion_document'):app.flush_motion_document()
    def cancel_drag(*args):end_drag(commit=False)
    def schedule_finish(commit=True):
        nonlocal finish_source, finish_commit
        finish_commit = commit and (finish_commit if finish_source else True)
        if finish_source:return
        def finish():
            nonlocal finish_source
            finish_source=0;end_drag(commit=finish_commit)
            return False
        # Let GtkScale process its final release value before confirming it.
        finish_source=GLib.idle_add(finish,priority=GLib.PRIORITY_DEFAULT)
    # Observe the sequence without competing with the scale's own drag gesture.
    # A GestureClick can be cancelled as soon as that gesture claims the drag.
    events = Gtk.EventControllerLegacy()
    events.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    def slider_event(controller,event):
        event=event or controller.get_current_event()
        if event is None:return False
        kind=event.get_event_type()
        if kind in (Gdk.EventType.BUTTON_PRESS,Gdk.EventType.TOUCH_BEGIN):begin_drag()
        elif kind in (Gdk.EventType.BUTTON_RELEASE,Gdk.EventType.TOUCH_END):schedule_finish()
        elif kind in (Gdk.EventType.TOUCH_CANCEL,Gdk.EventType.GRAB_BROKEN):schedule_finish(False)
        elif kind in (Gdk.EventType.KEY_PRESS,Gdk.EventType.KEY_RELEASE):
            key=event.get_keyval()
            if key in (Gdk.KEY_Left,Gdk.KEY_Right,Gdk.KEY_Up,Gdk.KEY_Down,Gdk.KEY_Home,Gdk.KEY_End,Gdk.KEY_Page_Up,Gdk.KEY_Page_Down):
                if kind==Gdk.EventType.KEY_PRESS:begin_drag()
                else:schedule_finish()
            elif key==Gdk.KEY_Escape and kind==Gdk.EventType.KEY_PRESS:schedule_finish(False)
        return False
    events.connect('event',slider_event)
    slider.add_controller(events)
    slider_focus=Gtk.EventControllerFocus()
    slider_focus.connect('leave',lambda *_:schedule_finish())
    slider.add_controller(slider_focus)
    app.motion_rate_slider_focus=slider_focus
    app.begin_motion_rate_drag = begin_drag
    app.end_motion_rate_drag = end_drag
    app.cancel_motion_rate_drag = cancel_drag
    def dispose(*args):
        cancel_drag()
        if getattr(app,'motion_document_pending',0):
            GLib.source_remove(app.motion_document_pending)
            app.motion_document_pending=0
    container.connect('unrealize',dispose)
    def reverse_input(button):
        reverse = button.get_active()
        direction_icon.glyph_name = 'rotation-negative' if reverse else 'rotation-positive'
        direction_icon.queue_draw()
        if getattr(app, 'motion_syncing', False):
            return
        end_drag()
        commit()
        if app.motion_input_invalid or app.busy:
            app.motion_syncing = True
            button.set_active(not reverse)
            app.motion_syncing = False
            return
        if not app.motion_rpm:
            # At rest direction is a view choice, not a document change.
            if getattr(app, 'tabs', None) and app.tabs.active:
                app.tabs.active.view['reverse_at_zero'] = reverse
            return
        app.document.barrier()
        apply_rate(_opposite_rpm(app.motion_rpm))
        app.document.barrier()
    direction.connect('toggled', reverse_input)

    def step_speed(delta):
        if app.motion_input_invalid:
            return
        magnitude = min(app.motion_rate_limits[1], max(0, abs(app.motion_rpm) + delta))
        apply_rate(-magnitude if direction.get_active() else magnitude)

    for title, delta in [('−1', -1), ('+1', 1)]:
        step = Gtk.Button(label=title,css_classes=["flat","motion-step"])
        step.set_valign(Gtk.Align.CENTER)
        step.set_tooltip_text(f'Change input speed by {delta:+d} rpm')
        step.connect('clicked', lambda _, d=delta: step_speed(d))
        if delta < 0:
            app.motion_minus = step
        else:
            app.motion_plus = step
        row.insert_child_after(step,caption if delta<0 else rate_display)
    def update(*args):
        c = app.canvas
        plan = c.motion_plan
        available = bool(plan and plan.supported and c.motion_valid and not c.failure and not app.busy)
        play.set_sensitive(available)
        reset.set_sensitive(c.design is not None and not app.busy)
        entry.set_sensitive(not app.busy)
        slider.set_sensitive(not app.busy)
        direction.set_sensitive(not app.busy)
        app.motion_minus.set_sensitive(not app.busy)
        app.motion_plus.set_sensitive(not app.busy)
        phase.set_sensitive(available and any(plan.coordinate_rates.values())
                            and (plan.phase_limits is None or plan.phase_limits[1] > plan.phase_limits[0]))
        play.set_label('Pause' if c.motion_playing else 'Play')
        if c.motion_playing:play.add_css_class('playing')
        else:play.remove_css_class('playing')
        if c.motion_playing:phase.add_css_class('playing')
        else:phase.remove_css_class('playing')
        rpm = abs(c.design.values.get('input_rpm', 12*c.motion_speed)) if c.design else 0
        phase.set_stripes(c.motion_playing, rpm)
        status.set_text('Playing' if c.motion_playing else '' if available else 'Animation unavailable')
        if not app.motion_rate_editing:
            show_value(app.motion_rpm if hasattr(app, 'motion_rpm') else 12*c.motion_speed)
    app.canvas.connect('motion-state', update)
    app.update_motion_controls = app.update_playback_bar = update
    update()


def configure(app,values,specs):
 """Bind the single RPM control to the saved input, including loaded configs."""
 if hasattr(app,'cancel_motion_rate_drag'):app.cancel_motion_rate_drag()
 app.motion_syncing=True;app.motion_rate_editing=False;app.motion_input_invalid=False;app.motion_speed_text.remove_css_class('field-error');app.motion_rate_error.set_visible(False)
 rpm_spec=next((s for s in specs if s[0]=='input_rpm'),None)
 speed=app.motion_speed;speed.clear_marks()
 if rpm_spec:
  _,_,default,low,high,_=rpm_spec;app.motion_rate_limits=(low,high);app.motion_unit.set_text('rpm');app.motion_rpm=values.get('input_rpm',default)
  app.motion_speed_text._numeric_typed_text=None
  set_numeric_value(app.motion_speed_text,app.motion_rpm)
  tab = app.tabs.active if getattr(app,'tabs',None) else None
  reverse = app.motion_rpm < 0 if app.motion_rpm else bool(tab and tab.view.get('reverse_at_zero'))
  app.motion_direction.set_active(reverse)
  speed.set_value(scale_rpm(app.motion_rpm))
  speed.update_property([Gtk.AccessibleProperty.VALUE_TEXT],[f'{app.motion_rpm} rpm'])
  classic=app.family=='differential' and values.get('configuration')=='classic'
  app.motion_caption.set_text('Carrier input speed' if classic else 'Input A speed' if app.family=='differential' else 'Input speed · stage 1' if app.family=='planetary' and values.get('variant') in ('two_stage','two_stage_double') else 'Sun input speed' if app.family=='wolfrom' else 'Input speed')
  speed.set_tooltip_text('Signed carrier RPM; prescribe the side-speed difference independently in Motion.' if classic else 'Signed input A RPM; set input B independently in Motion.' if app.family=='differential' else 'Signed sun input RPM · −100,000 to +100,000. Positive is counterclockwise viewed from +Z toward XY; reversing input reverses all moving members. Zero stops every member.' if app.family=='wolfrom' else 'Use the slider from 0 to 1,000 rpm. Type up to 100,000 rpm in the speed field.')
  if getattr(app,'stage_ui',None) and app.stage_ui.rows:
   app.motion_caption.set_text('Global input speed')
   speed.set_tooltip_text('Signed input RPM at the first stage, about its local input axis.')
  elif app.family=='planetary' and values.get('variant')=='mixed':
   app.motion_caption.set_text('Input speed · stage 1')
   speed.set_tooltip_text(f'Signed stage 1 input RPM · {low:+,g} to {high:+,g}. Positive is counterclockwise viewed from +Z.')
 app.motion_syncing=False
