# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Independent plan views and scalar input for GTK mesh analysis tools."""
from decimal import Decimal
from math import atan2, hypot, isfinite, pi, radians
import re

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Pango

from gui_workflow import choice_dropdown, numeric_snapshot_text
from mesh_checks import pair_key
from motion import build_plan


def input_number(widget, *, integer=False):
    """Reject partial decimal edits, including integers rounded by binary64."""
    raw = numeric_snapshot_text(widget).strip().replace(',', '.').replace('−', '-')
    if len(raw) > 512 or not re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?', raw, re.ASCII):
        raise ValueError('Enter a complete finite number.')
    from precise_numbers import canonical, from_text
    value = Decimal(canonical(raw))
    if not isfinite(float(value)) or value and not float(value):
        raise ValueError('Enter a complete finite number.')
    if integer and value != value.to_integral_value():
        raise ValueError('Enter a whole number.')
    if isinstance(widget, Gtk.SpinButton):
        adjustment = widget.get_adjustment()
        low, high = adjustment.get_lower(), adjustment.get_upper()
        if not Decimal(str(low)) <= value <= Decimal(str(high)):
            raise ValueError(f'Enter a value between {low:g} and {high:g}.')
    if integer:
        return int(value)
    return float(value) if isinstance(widget, Gtk.SpinButton) else from_text(raw)


def caption(text='', **kwargs):
    return Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                     max_width_chars=42, **kwargs)


def reveal(first, last=None):
    """Reveal a changed result once, after GTK lays out the new text."""
    scroll = first.get_ancestor(Gtk.ScrolledWindow)
    if not scroll or not scroll.get_mapped():
        return
    old = getattr(scroll, '_mesh_reveal', None)
    if old:
        scroll.remove_tick_callback(old)
    def after_layout(widget, _clock):
        nonlocal pending
        if pending:
            pending = False
            return True
        widget._mesh_reveal = None
        viewport = widget.get_child()
        if not first.get_mapped() or not viewport:
            return False
        top_ok, a = first.compute_bounds(viewport)
        end_ok, b = (last or first).compute_bounds(viewport)
        if top_ok and end_ok:
            adjust = widget.get_vadjustment()
            start = adjust.get_value()+a.get_y()-5
            end = adjust.get_value()+b.get_y()+b.get_height()+5
            adjust.clamp_page(start, min(end, start+adjust.get_page_size()))
        return False
    pending = True
    scroll._mesh_reveal = scroll.add_tick_callback(after_layout)


class Plan(Gtk.Box):
    """Use actual tooth loops for a pair; the native surface renderer elsewhere."""
    def __init__(self, *, backlash=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True,
                         vexpand=True, margin_top=12, margin_bottom=12, margin_start=14, margin_end=14)
        self.backlash = backlash
        self.design = self.original = self.row = self.viewer = self.motion = None
        self.phase = 0.
        self.title = caption(css_classes=['heading'])
        self.append(self.title)
        self.plot = Gtk.DrawingArea(hexpand=True, vexpand=True, height_request=164)
        self.plot.set_draw_func(self.draw)
        self.append(self.plot)
        self.focus_choice = choice_dropdown(['Both parts', 'First part in front', 'Second part in front'])
        self.focus_choice.set_visible(False)
        self.focus_choice.connect('notify::selected', self._focus)
        self.append(self.focus_choice)

    def _focus(self, *_):
        if not self.viewer:
            return
        indices = pair_key(self.row) if self.row else ()
        selected = self.focus_choice.get_selected()
        self.viewer.selected_indices = indices[selected-1:selected] if selected else indices
        self.viewer.context_opacity = .24 if indices else None
        self.viewer.queue_render()

    def present_design(self, design, row=None, *, original=None, mixed=False):
        if self.design is not design:
            self.motion = None
        self.design, self.original, self.row = design, original, row
        self.phase = radians(row['phase_degrees']) if row else 0.
        if self.backlash:
            title = 'Proposed centre distance' if original else 'Current centre distance'
        else:
            title = 'Minimum for this outcome' if mixed else 'Sampled minimum' if row else 'Initial pose'
        self.title.set_text('Top view · ' + title)
        self.set_visible(design is not None)
        pair = (design and design.family == 'parallel' and design.stages is None
                and len(design.analysis.get('meshes', ())) == 1 and len(design.parts) >= 2
                and all(p.outer and not p.frame and not p.axis_x and p.profile_metadata.get('tooth_profile')
                        for p in design.parts[:2])
                and (self.backlash or len(design.parts) <= 4 and all(
                    p.name in ('Shaft_input', 'Shaft_output') and p.role == 'support'
                    for p in design.parts[2:])))
        self.plot.set_visible(bool(pair))
        self.focus_choice.set_visible(bool(design and not pair and row))
        if pair or not design:
            if self.viewer:
                self.viewer.set_visible(False)
                self.viewer.set_design(None)
            if row and not self.motion:
                self.motion = build_plan(design)
            self.plot.queue_draw()
            return
        if not self.viewer:
            from preview3d import Preview3D
            self.viewer = Preview3D()
            self.viewer.set_size_request(-1, 200)
            self.viewer.show_housing = self.viewer.show_support = True
            self.viewer.set_can_target(False)
            self.viewer.set_focusable(False)
            self.insert_child_after(self.viewer, self.plot)
        self.viewer.set_visible(True)
        if self.viewer.design is not design:
            self.viewer.set_design(design, reset_phase=True)
            self.viewer.view('top')
            self.viewer.finish_camera_transition()
        if row:
            self.viewer.show_inspection(self.phase, pair_key(row))
        else:
            self.viewer.clear_inspection()
        self.focus_choice.set_selected(0)
        self._focus()

    def draw(self, area, cr, width, height):
        if not self.design or not area.get_visible() or min(width, height) < 10:
            return
        mesh = self.design.analysis['meshes'][0]
        tip_a, tip_b = (float(mesh[k]['tip_radius']) for k in ('gear1', 'gear2'))
        distance = float(mesh['center_distance_mm'])
        scale = min(.89*width/(tip_a+distance+tip_b),
                    (.70 if self.backlash else .83)*height/(2*max(tip_a, tip_b)))
        x = .5*(width-(distance+tip_b-tip_a)*scale)
        y = (.45 if self.backlash else .52)*height
        cr.set_source_rgb(.052, .105, .135)
        cr.paint()
        cr.set_source_rgba(.4, .58, .63, .075)
        cr.set_line_width(1)
        for i in range(0, width, 24):
            cr.move_to(i, 0)
            cr.line_to(i, height)
        for i in range(0, height, 24):
            cr.move_to(0, i)
            cr.line_to(width, i)
        cr.stroke()
        cr.set_source_rgb(.36, .51, .58)
        cr.set_dash([10, 4, 2, 4])
        cr.move_to(8, y)
        cr.line_to(width-8, y)
        cr.stroke()
        cr.set_dash([])
        points = []
        if self.row and self.row.get('point_a') and self.row.get('point_b'):
            points = [self.row[key][:2] for key in ('point_a', 'point_b')]
        self._profiles(cr, x, y, scale, points)
        if points or self.backlash:
            u, v = (map(lambda a: sum(a)/2, zip(*points)) if points
                    else (float(mesh['gear1']['pitch_radius']), 0.))
            px, py = x+u*scale, y-v*scale
            gap = hypot(points[0][0]-points[1][0], points[0][1]-points[1][1]) if points else 0
            zoom = (max(3., 15/(scale*float(self.design.values['module']))) if self.backlash
                    else min(30., max(1.05, 60/(gap*scale))) if gap else 6.)
            radius = min(width*.145, height*.205, 84.)
            cx, cy = radius+9, radius+8
            if px < 2.5*radius:
                cx = width-cx
            cr.set_source_rgb(.8, .87, .92)
            cr.move_to(px, py)
            cr.line_to(cx, cy)
            cr.stroke()
            cr.set_source_rgb(1., .86, .54)
            cr.arc(px, py, 8, 0, 2*pi)
            cr.set_line_width(1.6)
            cr.stroke()
            cr.save()
            cr.arc(cx, cy, radius, 0, 2*pi)
            cr.clip()
            cr.set_source_rgb(.04, .09, .12)
            cr.paint()
            self._profiles(cr, cx-u*scale*zoom, cy+v*scale*zoom, scale*zoom, points, detail=True)
            cr.restore()
            cr.set_source_rgb(.67, .78, .82)
            cr.arc(cx, cy, radius, 0, 2*pi)
            cr.stroke()
        if self.backlash:
            self._dimension(cr, x, x+distance*scale, y, height-21, f'{distance:.6f} mm')

    @staticmethod
    def _loop(cr, points):
        cr.move_to(*points[0])
        for point in points[1:]:
            cr.line_to(*point)
        cr.close_path()

    def _profiles(self, cr, x, y, scale, points, detail=False):
        mint = ((.11, .39, .39), (.47, .91, .85))
        blue = ((.23, .35, .41), (.69, .81, .87))
        gold = ((.50, .33, .15), (1., .82, .54))
        grey = ((.12, .20, .24), (.38, .47, .53))
        def colors(i):
            if self.row:
                return mint if i == self.row['index_a'] else gold if i == self.row['index_b'] else grey
            return mint if i == 0 else blue if i == 1 else grey
        cr.save()
        cr.translate(x, y)
        cr.scale(scale, -scale)
        cr.set_line_join(1)
        for i, part in enumerate(self.design.parts[:2]):
            u, v = map(float, part.center)
            angle = 0.
            if self.row:
                m = self.motion.matrix(i, self.phase)
                u, v = m[0]*u+m[4]*v+m[12], m[1]*u+m[5]*v+m[13]
                angle = atan2(m[1], m[0])
            cr.save()
            cr.translate(u, v)
            cr.rotate(angle)
            fill, rim = colors(i)
            self._loop(cr, part.outer)
            cr.set_source_rgb(*fill)
            cr.fill_preserve()
            cr.set_line_width(1.2/scale)
            cr.set_source_rgb(*rim)
            cr.stroke()
            pitch = self.design.analysis['meshes'][0][f'gear{i+1}']['pitch_radius']
            cr.arc(0, 0, pitch, 0, 2*pi)
            cr.set_dash([n/scale for n in (8, 3, 2, 3)])
            cr.set_line_width(.75/scale)
            cr.stroke()
            cr.set_dash([])
            shaft = next((j for j, p in enumerate(self.design.parts)
                          if p.role == 'support' and p.center == part.center), None)
            for hole in part.holes:
                self._loop(cr, hole)
                back, edge = colors(shaft) if shaft is not None and not self.backlash else ((.04, .09, .12), rim)
                cr.set_source_rgb(*back)
                cr.fill_preserve()
                cr.set_source_rgb(*edge)
                cr.set_line_width(1.4/scale)
                cr.stroke()
            cr.restore()
            cr.set_source_rgb(.84, .93, .95)
            cr.set_line_width(1/scale)
            for dx, dy in ((11/scale, 0), (0, 11/scale)):
                cr.move_to(u-dx, v-dy)
                cr.line_to(u+dx, v+dy)
            cr.stroke()
        if self.original and detail:
            wheel = self.original.parts[1]
            cr.save()
            cr.translate(*wheel.center)
            self._loop(cr, wheel.outer)
            cr.set_source_rgb(1., .85, .58)
            cr.set_line_width(1.65/scale)
            cr.set_dash([5/scale, 3/scale])
            cr.stroke()
            cr.restore()
        if points:
            cr.set_source_rgb(1., .92, .63)
            cr.set_line_width(2/scale)
            cr.move_to(*points[0])
            cr.line_to(*points[1])
            cr.stroke()
            for point in points:
                cr.arc(*point, 3.2/scale, 0, 2*pi)
                cr.set_source_rgb(1., .9, .56)
                cr.fill_preserve()
                cr.set_source_rgb(.13, .18, .21)
                cr.set_line_width(1/scale)
                cr.stroke()
        cr.restore()

    @staticmethod
    def _dimension(cr, left, right, y, baseline, text):
        cr.set_source_rgb(1., .82, .54)
        cr.set_line_width(1.3)
        for x, direction in ((left, 1), (right, -1)):
            cr.set_dash([5, 4])
            cr.move_to(x, y+14)
            cr.line_to(x, baseline+5)
            cr.stroke()
            cr.set_dash([])
            cr.move_to(x, baseline)
            cr.line_to(x+direction*8, baseline-3)
            cr.line_to(x+direction*8, baseline+3)
            cr.fill()
        cr.move_to(left, baseline)
        cr.line_to(right, baseline)
        cr.stroke()
        cr.set_font_size(14)
        length = cr.text_extents(text).width
        x = .5*(left+right-length)
        cr.set_source_rgb(.05, .10, .13)
        cr.rectangle(x-4, baseline-11, length+8, 22)
        cr.fill()
        cr.set_source_rgb(1., .86, .6)
        cr.move_to(x, baseline+5)
        cr.show_text(text)
